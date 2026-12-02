"""Python MCP SDK transport. Authentication remains entirely inside Codex."""
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import json
import os
from pathlib import Path
import re

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from jsonschema import validate
import anyio

class EventStream:
    """Observe Codex extensions without patching the SDK's standard MCP schemas."""
    def __init__(self,stream,event):
        self.stream,self.event = stream,event
    async def __aenter__(self):
        return self
    async def __aexit__(self,*exc):
        await self.stream.aclose()
    def __aiter__(self):
        return self
    async def __anext__(self):
        try:
            return await self.receive()
        except anyio.EndOfStream:
            raise StopAsyncIteration
    async def receive(self):
        while True:
            value = await self.stream.receive()
            root = getattr(getattr(value,"message",None),"root",None)
            if getattr(root,"method","").startswith("codex/event"):
                self.event(root.model_dump(mode="json",by_alias=True))
                continue
            return value

class MCPUnavailable(RuntimeError):
    pass

def clean_env():
    # Reuse CODEX_HOME/login in place, but never forward model API keys.
    return {k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ("API_KEY", "ACCESS_TOKEN", "SECRET", "PASSWORD"))}

def thread_id(result):
    structured = result.structuredContent or {}
    for key in ("threadId", "conversationId", "sessionId"):
        if structured.get(key):
            return structured[key]
    for block in result.content:
        if getattr(block, "type", None) == "text":
            try:
                data = json.loads(block.text)
                for key in ("threadId", "conversationId", "sessionId"):
                    if isinstance(data, dict) and data.get(key):
                        return data[key]
            except ValueError:
                pass
    return None

class CodexMCPClient:
    def __init__(self, settings, workspace, event=None):
        self.settings, self.workspace = settings, Path(workspace)
        self.event = event or (lambda x: None)
        self.tools = {}
        self.session = None

    @asynccontextmanager
    async def connect(self):
        args = []
        for k,v in self.settings.policy(self.workspace).items():
            # JSON objects are not TOML inline tables. Pass each leaf as a dotted config key.
            def leaves(obj, prefix):
                if isinstance(obj, dict) and obj:
                    for key,value in obj.items():
                        yield from leaves(value, prefix+[key])
                elif obj != {}:
                    yield ".".join(json.dumps(p) for p in prefix), json.dumps(obj)
                else:
                    yield ".".join(json.dumps(p) for p in prefix), "{}"
            for key,value in leaves(v,[k]):
                args += ["-c", f"{key}={value}"]
        args += ["mcp-server"]
        params = StdioServerParameters(command=self.settings.binary(), args=args, cwd=str(self.workspace), env=clean_env())
        async def message(message):
            try:
                value = message.model_dump(mode="json", by_alias=True)
            except AttributeError:
                value = {"transport": str(message)}
            self.event(value)
        with (self.workspace/"logs/mcp-stderr.log").open("a", encoding="utf-8") as err:
            async with stdio_client(params, errlog=err) as (read,write):
                async with ClientSession(EventStream(read,self.event),write, message_handler=message) as session:
                    self.session = session
                    try:
                        async with asyncio.timeout(self.settings.handshake_timeout):
                            info = await session.initialize()
                            cursor = None
                            while True:
                                listing = await session.list_tools(cursor=cursor)
                                self.tools.update({t.name:t for t in listing.tools})
                                cursor = listing.nextCursor
                                if not cursor:
                                    break
                        if not {"codex", "codex-reply"} <= self.tools.keys():
                            raise MCPUnavailable("Official codex/codex-reply tools were not discovered")
                    except Exception as exc:
                        raise MCPUnavailable(f"MCP handshake/discovery failed: {exc}") from exc
                    (self.workspace/"logs/tools.json").write_text(json.dumps({k:v.model_dump(mode="json",by_alias=True) for k,v in self.tools.items()},ensure_ascii=False,indent=2),encoding="utf-8")
                    self.event({"handshake": info.model_dump(mode="json",by_alias=True)})
                    yield self

    async def call(self, name, arguments):
        validate(arguments, self.tools[name].inputSchema)
        async with asyncio.timeout(self.settings.timeout):
            result = await self.session.call_tool(name,arguments,read_timeout_seconds=timedelta(seconds=self.settings.timeout))
        self.event({"tool_result":name,"result":result.model_dump(mode="json",by_alias=True)})
        if result.isError:
            raise RuntimeError("Codex tool error: "+str(result.content))
        return result

    async def create(self,prompt):
        args = {"prompt":prompt,"cwd":str(self.workspace),"approval-policy":"never",
                "config":self.settings.policy(self.workspace)}
        if self.settings.model:
            args["model"] = self.settings.model
        # Do not set legacy sandbox=workspace-write: it would override restricted reads.
        return await self.call("codex",args)

    async def reply(self,session_id,prompt):
        props = self.tools["codex-reply"].inputSchema["properties"]
        key = next((k for k in ("threadId","conversationId","sessionId") if k in props),None)
        if not key:
            raise RuntimeError("Unsupported codex-reply session schema")
        return await self.call("codex-reply",{key:session_id,"prompt":prompt})
