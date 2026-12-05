"""Official Python Codex SDK adapter, using the installed App Server runtime."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict,is_dataclass
from pathlib import Path
from openai_codex import AsyncCodex,CodexConfig,ApprovalMode
from .mcp_client import clean_env
from .diagnostics import classify
import os

def sdk_env(*, wsl=False):
    # SDK env merges into os.environ rather than replacing it. Explicitly clear
    # credential-bearing entries so provider keys cannot leak into Codex tools.
    env=clean_env()
    for key in os.environ:
        if any(part in key.upper() for part in ('KEY','TOKEN','SECRET','PASSWORD')):
            env[key]=''
        if wsl and key.upper() in {'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'NO_PROXY'}:
            env[key]=''
    return env

def serial(value):
    if hasattr(value,'model_dump'):
        return value.model_dump(mode='json',by_alias=True)
    if is_dataclass(value):
        return {k:serial(v) for k,v in asdict(value).items()}
    if isinstance(value,dict): return {k:serial(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)): return [serial(v) for v in value]
    return value

class ExecutionError(RuntimeError):
    def __init__(self,message,category=None):
        super().__init__(message)
        self.category=category or classify(message)

class CodexAppServerExecutor:
    def __init__(self,settings,workspace,event=None):
        self.settings,self.workspace=settings,Path(workspace)
        self.event=event or (lambda event:None)
        self.codex=None
        self.active_turn=None
        self.thread=None
        self.last_usage=None

    @asynccontextmanager
    async def connect(self):
        extra={}
        if self.settings.execution_environment=='wsl':
            from .wsl_runtime import sdk_args
            extra['launch_args_override']=sdk_args(self.settings,self.workspace)
        # With launch_args_override the SDK starts wsl.exe directly. Resolving
        # an unrelated Windows CLI here can prevent a valid Linux launch.
        cfg=CodexConfig(codex_bin=None if extra else self.settings.binary(),cwd=str(self.workspace),
                        config_overrides=self.settings.config_overrides(self.workspace),env=sdk_env(wsl=bool(extra)),
                        client_name='trendflow',client_title='TrendFlow',client_version='0.5.0',**extra)
        self.codex=AsyncCodex(cfg)
        try:
            async with asyncio.timeout(self.settings.handshake_timeout):
                await self.codex.__aenter__()
            self.event({'app_server_handshake':serial(self.codex.metadata)})
            yield self
        finally:
            await self.codex.close()
            self.codex=None

    async def start(self,session_id=None):
        cwd=str(self.workspace)
        if self.settings.execution_environment=='wsl':
            from .wsl_runtime import linux_path
            cwd=linux_path(self.workspace)
        params={'cwd':cwd,'approval_mode':ApprovalMode.deny_all,
                'config':self.settings.policy(self.workspace)}
        if self.settings.model: params['model']=self.settings.model
        try:
            async with asyncio.timeout(self.settings.handshake_timeout):
                self.thread=await (self.codex.thread_resume(session_id,**params) if session_id else self.codex.thread_start(**params))
        except Exception as exc:
            raise ExecutionError(str(exc)) from exc
        self.event({'session_id':self.thread.id,'resumed':bool(session_id)})
        return self.thread.id

    async def run(self,prompt,session_id=None,*,image_paths=None):
        if self.thread is None or (session_id and self.thread.id!=session_id):
            await self.start(session_id)
        messages=[];final_messages=[]
        self.last_usage=None
        completed=None
        stream=None
        try:
            async with asyncio.timeout(self.settings.timeout):
                supplied=prompt
                if image_paths:
                    from openai_codex import TextInput,LocalImageInput
                    inputs=[TextInput(prompt)]
                    for path in image_paths:
                        resolved=Path(path).resolve()
                        if not resolved.is_relative_to(self.workspace.resolve()) or not resolved.is_file():
                            raise ValueError('Review image must be an existing workspace file')
                        if self.settings.execution_environment=='wsl':
                            from .wsl_runtime import linux_path
                            inputs.append(LocalImageInput(linux_path(resolved)))
                        else:inputs.append(LocalImageInput(str(resolved)))
                    supplied=inputs
                self.active_turn=await self.thread.turn(supplied,approval_mode=ApprovalMode.deny_all)
                self.event({'active_turn_id':self.active_turn.id,'session_id':self.thread.id})
                stream=self.active_turn.stream()
                async for event in stream:
                    payload=serial(event.payload)
                    self.event({'method':event.method,'params':payload})
                    if event.method=='item/completed':
                        item=payload.get('item',{})
                        if item.get('type')=='agentMessage':
                            if item.get('phase')=='final_answer':final_messages.append(item.get('text',''))
                            elif item.get('phase') not in ('commentary','analysis'):messages.append(item.get('text',''))
                    if event.method=='thread/tokenUsage/updated': self.last_usage=payload.get('tokenUsage')
                    if event.method=='turn/completed': completed=payload.get('turn')
            if not completed or completed.get('status')!='completed':
                raise ExecutionError(str((completed or {}).get('error') or completed or 'Missing completion event'))
            return {'session_id':self.thread.id,'text':'\n'.join(final_messages or messages),'usage':self.last_usage,'turn_id':self.active_turn.id}
        except TimeoutError as exc:
            await self.interrupt()
            raise ExecutionError('App Server turn exceeded timeout; inspect recorded events for model, network or tool activity','timeout') from exc
        finally:
            if stream is not None: await stream.aclose()
            self.active_turn=None

    async def interrupt(self):
        if self.active_turn:
            try:
                async with asyncio.timeout(5): await self.active_turn.interrupt()
                self.event({'interrupt_requested':True})
            except Exception as exc:
                self.event({'interrupt_error':str(exc)})
