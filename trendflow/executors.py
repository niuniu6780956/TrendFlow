"""Swappable harness adapters; only handshake failure may trigger an opted-in fallback."""
from typing import Protocol
import asyncio
import json
import os
from .mcp_client import clean_env
from .app_server import CodexAppServerExecutor
from contextlib import asynccontextmanager

class Executor(Protocol):
    async def run(self,prompt: str,session_id: str | None = None): ...

class CodexCLIExecutor:
    def __init__(self,settings,workspace,event):
        self.settings,self.workspace,self.event = settings,workspace,event

    async def run(self,prompt,session_id=None):
        if not self.settings.allow_cli_fallback and self.settings.executor!='cli':
            raise PermissionError("CLI fallback requires explicit allow_cli_fallback=True")
        from .mcp_client import CodexMCPClient
        # Reuse exactly the same permission profile as MCP. Never bypass the sandbox.
        args = []
        def flatten(value,prefix):
            if isinstance(value,dict) and value:
                for k,v in value.items():
                    flatten(v,prefix+[k])
            else:
                args.extend(["-c",".".join(json.dumps(k) for k in prefix)+"="+("{}" if value=={} else json.dumps(value))])
        for override in self.settings.config_overrides(self.workspace):
            args.extend(['-c',override])
        args += ["exec"]
        if session_id:
            args += ["resume",session_id]
        args += ["--json","--skip-git-repo-check",prompt]
        proc = await asyncio.create_subprocess_exec(self.settings.binary(),*args,cwd=self.workspace,env=clean_env(),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
        self.proc=proc
        try:
            stdout,stderr = await asyncio.wait_for(proc.communicate(),self.settings.timeout)
        finally:
            if proc.returncode is None:
                if os.name=='nt':
                    killer = await asyncio.create_subprocess_exec('taskkill','/PID',str(proc.pid),'/T','/F',stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
                    await killer.wait()
                else:
                    proc.kill()
                await proc.wait()
        if proc.returncode:
            raise RuntimeError(stderr.decode("utf-8",errors="replace"))
        sid = session_id
        self.last_text=''
        self.last_usage=None
        for line in stdout.splitlines():
            event = json.loads(line)
            self.event(event)
            if event.get("type")=="thread.started":
                sid = event["thread_id"]
            if event.get('type')=='item.completed' and event.get('item',{}).get('type')=='agent_message':
                self.last_text+=event['item'].get('text','')+'\n'
            if event.get('type')=='turn.completed': self.last_usage=event.get('usage')
        if not sid:
            raise RuntimeError("CLI returned no session id")
        return sid

class CodexCLIHarness:
    """Explicit optional CLI selection, with the same SDK-shaped business adapter."""
    def __init__(self,settings,workspace,event):
        self.cli=CodexCLIExecutor(settings,workspace,event)
        self.event=event;self.sid=None
    @asynccontextmanager
    async def connect(self):
        yield self
    async def start(self,session_id=None):
        self.sid=session_id
        return session_id
    async def run(self,prompt,session_id=None):
        self.sid=await self.cli.run(prompt,session_id or self.sid)
        self.event({'session_id':self.sid})
        return {'session_id':self.sid,'text':self.cli.last_text,'usage':self.cli.last_usage}
    async def interrupt(self):
        proc=getattr(self.cli,'proc',None)
        if proc and proc.returncode is None:
            if os.name=='nt':
                killer=await asyncio.create_subprocess_exec('taskkill','/PID',str(proc.pid),'/T','/F',stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
                await killer.wait()
            else: proc.kill()

class ClaudeCodeExecutor:
    async def run(self,prompt,session_id=None):
        raise NotImplementedError("Reserved adapter: Claude Code is not enabled")

class ModelAPIExecutor:
    async def run(self,prompt,session_id=None):
        raise NotImplementedError("Reserved adapter: paid model APIs are not enabled")
