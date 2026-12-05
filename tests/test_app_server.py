import asyncio
from types import SimpleNamespace
import tomllib
from trendflow.app_server import CodexAppServerExecutor,ExecutionError
from trendflow.config import Settings
from trendflow.diagnostics import classify

def test_overrides_are_valid_toml_and_preserve_literal_paths(tmp_path):
    settings=Settings(execution_environment='windows')
    overrides=settings.config_overrides(tmp_path)
    data=tomllib.loads('\n'.join(overrides))
    assert data['default_permissions']=='trendflow'
    assert data['permissions']['trendflow']['filesystem'][str(tmp_path)]=='write'
    assert data['permissions']['trendflow']['filesystem'][':root']=='deny'
    assert not any(value.startswith('"') for value in overrides)

def test_primary_binary_is_system_not_historical_mcp():
    assert '.tools' not in Settings().binary()

def test_error_categories():
    assert classify('JSON RPC: windows sandbox requires root read')=='sandbox'
    assert classify('HTTP 401 Unauthorized')=='authentication'
    assert classify('connection timed out')=='network'
    assert classify('unsupported model')=='model'

def test_sdk_merge_cannot_forward_voice_or_api_keys(monkeypatch):
    from trendflow.app_server import sdk_env
    monkeypatch.setenv('ELEVENLABS_API_KEY','unit-test-only')
    monkeypatch.setenv('OPENAI_API_KEY','unit-test-only')
    assert sdk_env()['ELEVENLABS_API_KEY']==''
    assert sdk_env()['OPENAI_API_KEY']==''


def test_commentary_is_kept_in_events_not_final_json(tmp_path):
    class Payload:
        def __init__(self,value):self.value=value
        def model_dump(self,**kwargs):return self.value
    class Turn:
        id='one-turn'
        async def stream(self):
            for value in ({'item':{'type':'agentMessage','phase':'commentary','text':'Working'}},
                          {'item':{'type':'agentMessage','phase':'final_answer','text':'{"ok":true}'}}):
                yield SimpleNamespace(method='item/completed',payload=Payload(value))
            yield SimpleNamespace(method='turn/completed',payload=Payload({'turn':{'status':'completed'}}))
    class Thread:
        id='one-thread'
        async def turn(self,*args,**kwargs):return Turn()
    async def check():
        events=[];executor=CodexAppServerExecutor(Settings(),tmp_path,events.append);executor.thread=Thread()
        result=await executor.run('JSON task')
        assert result['text']=='{"ok":true}'
        assert any(e.get('params',{}).get('item',{}).get('text')=='Working' for e in events)
    asyncio.run(check())

def test_sdk_events_and_resume_use_same_thread(tmp_path):
    class Payload:
        def __init__(self,value): self.value=value
        def model_dump(self,**kwargs): return self.value
    class Turn:
        id='turn-1'
        async def stream(self):
            for method,value in [('item/completed',{'item':{'type':'agentMessage','text':'actual reply'}}),('thread/tokenUsage/updated',{'tokenUsage':{'last':{'inputTokens':5}}}),('turn/completed',{'turn':{'status':'completed'}})]:
                yield SimpleNamespace(method=method,payload=Payload(value))
    class Thread:
        id='same-thread'
        async def turn(self,prompt,**kwargs): return Turn()
    class FakeSDK:
        def __init__(self): self.resumed=None
        async def thread_resume(self,sid,**kwargs):
            self.resumed=sid
            assert 'sandbox' not in kwargs # no legacy override that broadens reads
            return Thread()
    async def check():
        events=[]
        exe=CodexAppServerExecutor(Settings(),tmp_path,events.append)
        exe.codex=FakeSDK()
        result=await exe.run('hello','same-thread')
        assert exe.codex.resumed=='same-thread'
        assert result['text']=='actual reply'
        assert result['usage']['last']['inputTokens']==5
        assert any(e.get('method')=='turn/completed' for e in events)
    asyncio.run(check())


def test_multimodal_input_uses_sdk_local_image_and_rejects_workspace_escape(tmp_path):
    import pytest
    from openai_codex import TextInput,LocalImageInput
    calls=[]
    class Turn:
        id='image-review'
        async def stream(self):
            yield SimpleNamespace(method='item/completed',payload={'item':{'type':'agentMessage','text':'image reviewed'}})
            yield SimpleNamespace(method='turn/completed',payload={'turn':{'status':'completed'}})
    class Thread:
        id='image-thread'
        async def turn(self,prompt,**kwargs):calls.append(prompt);return Turn()
    async def check():
        image=tmp_path/'actual.png';image.write_bytes(b'unit fixture only')
        exe=CodexAppServerExecutor(Settings(execution_environment='windows'),tmp_path);exe.thread=Thread()
        result=await exe.run('Review these supplied pixels',image_paths=[image])
        assert result['text']=='image reviewed' and isinstance(calls[0][0],TextInput) and isinstance(calls[0][1],LocalImageInput)
        with pytest.raises(ValueError):await exe.run('escape',image_paths=[tmp_path.parent/'outside.png'])
        assert len(calls)==1
    asyncio.run(check())
