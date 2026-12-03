import asyncio
from types import SimpleNamespace
import pytest
from trendflow.config import Settings
from trendflow.app_server import CodexAppServerExecutor,ExecutionError
from trendflow.wsl_runtime import linux_path


def test_wsl_sdk_cwd_policy_and_single_turn_preserve_server_route_failure(tmp_path):
    settings=Settings(execution_environment='wsl',model='gpt-6.1-sol');seen=[]
    class Turn:
        id='offline-turn'
        async def stream(self):
            yield SimpleNamespace(method='turn/completed',payload={'turn':{'status':'failed','error':{'message':'workspace routing discovery timed out'}}})
    class Thread:
        id='offline-thread'
        async def turn(self,prompt,**kwargs):seen.append(('turn',kwargs));return Turn()
    class SDK:
        async def thread_start(self,**kwargs):
            assert kwargs['cwd']==linux_path(tmp_path)
            assert kwargs['model']=='gpt-6.1-sol'
            assert kwargs['config']==settings.policy(tmp_path)
            assert kwargs['config']['permissions']['trendflow']['network']=={'enabled':False}
            seen.append(('start',kwargs));return Thread()
    async def check():
        exe=CodexAppServerExecutor(settings,tmp_path);exe.codex=SDK()
        with pytest.raises(ExecutionError) as exc:await exe.run('Offline minimal file diagnostic')
        assert exc.value.category=='workspace_routing'
        assert exe.active_turn is None
    asyncio.run(check())
    assert [name for name,_ in seen]==['start','turn']


def test_probe_rejects_non_authorization_before_executor_launch(tmp_path,monkeypatch):
    import json
    import tools.run_c4_codex_probe as probe
    monkeypatch.setattr(probe,'ROOT',tmp_path)
    root=tmp_path/'reports/c4';root.mkdir(parents=True)
    (root/'codex-file-preview.json').write_text(json.dumps({'model':'gpt-6.1-sol'}))
    auth=tmp_path/'authorization.json';auth.write_text(json.dumps({'authorized':False}))
    with pytest.raises(SystemExit):asyncio.run(probe.run(auth))
    assert not (root/'file-probe').exists()


def test_file_probe_deadline_interrupts_before_cancelling_active_turn():
    from tools.run_c4_codex_probe import one_turn
    calls=[]
    class Executor:
        active=False
        async def run(self,prompt):
            self.active=True;calls.append('run')
            try:await asyncio.sleep(10)
            finally:self.active=False;calls.append('closed')
        async def interrupt(self):
            assert self.active
            calls.append('interrupt')
    async def check():
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(.01):await one_turn(Executor(),'offline')
    asyncio.run(check())
    assert calls==['run','interrupt','closed']


def test_read_only_wsl_timeout_is_unknown_not_a_proven_invalid_path(monkeypatch):
    import subprocess
    import tools.prepare_c4 as prep
    def timeout(*args,**kwargs):raise subprocess.TimeoutExpired('offline-fixture',20)
    monkeypatch.setattr(prep,'command',timeout)
    result=prep.check_wsl_paths(None,'/offline/path')
    assert result['status']=='timeout' and 'unknown' in result['path_validity']
