"""Existing WSL App Server, unchanged sandbox, one turn and no host retries."""
import asyncio
from contextlib import asynccontextmanager
from ..config import Settings
from ..app_server import CodexAppServerExecutor
from ..agents.technical import stage_existing_skill
from ..render_bridge import RenderBridge
from ..gateway.config import atomic_json


@asynccontextmanager
async def codex_factory(workspace,event,role):
    from ..config import ROOT
    import json
    if json.loads((ROOT/'config/production.json').read_text(encoding='utf8'))['model']!='gpt-6.1-sol':
        raise ValueError('Existing production model changed; no silent replacement')
    settings=Settings(model='gpt-6.1-sol',timeout=1200,voice_provider='none')
    if settings.execution_environment!='wsl':raise ValueError('Existing WSL sandbox required')
    stage_existing_skill(settings,workspace,role)
    def observe(payload):
        method=payload.get('method');params=payload.get('params') or {}
        detail={'method':method}
        if method=='thread/tokenUsage/updated':
            atomic_json(workspace/'observed-usage.local.json',params.get('tokenUsage') or {})
        if method=='error':
            detail['will_retry']=params.get('willRetry')
            if params.get('willRetry') is True:
                atomic_json(workspace/'retry-stop.local.json',{'reason':'Backend announced retry; interrupt this turn, no replacement turn','backend_retry_count':'unknown'})
                asyncio.create_task(executor.interrupt())
        event('codex_metadata',detail)
    async with CodexAppServerExecutor(settings,workspace,observe).connect() as executor:
        await executor.start()
        watcher=asyncio.create_task(RenderBridge(workspace).watch()) if 'render_existing_scene' in role.allowed_tools else None
        try:yield executor
        finally:
            if watcher:
                watcher.cancel()
                try:await watcher
                except asyncio.CancelledError:pass
