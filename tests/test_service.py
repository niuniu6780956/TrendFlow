import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from trendflow import VideoService
from trendflow.config import Settings
from trendflow.service import save
from trendflow.mcp_client import EventStream,thread_id,CodexMCPClient

@pytest.fixture
def service(tmp_path,monkeypatch):
    skill = tmp_path/"installed-skill"
    skill.mkdir()
    (skill/"SKILL.md").write_text("production rules")
    baseline = tmp_path/"trendflow-v02/out/AI-Agent-1080p.mp4"
    baseline.parent.mkdir(parents=True)
    baseline.write_bytes(b"baseline")
    s = VideoService(Settings(root=tmp_path,skill=skill))
    monkeypatch.setattr(s.settings,"verify_auth",lambda: "Logged in using ChatGPT")
    monkeypatch.setattr(s,"_launch",lambda *args:None)
    return s

def test_workspace_and_persistence(service):
    tid = service.create_video("light")
    assert service.get_task_status(tid)["state"]=="queued"
    p = service.workspace(tid)
    assert (p/"skill/motion-showreel/SKILL.md").read_text()=="production rules"
    assert (p/"reference/AI-Agent-1080p.mp4").read_bytes()==b"baseline"
    assert VideoService(service.settings).get_task_status(tid)["id"]==tid
    assert json.loads((p/"requirements/request.json").read_text())["paid_apis_allowed"] is False

def test_prepared_video_waits_for_synthesis_authorization(service,monkeypatch):
    launched=[]
    monkeypatch.setattr(service,'_launch',lambda *args:launched.append(args))
    tid=service.create_video('GPU training',duration=39,prepare_only=True)
    assert service.get_task_status(tid)['state']=='awaiting_voice_authorization'
    assert not launched
    service.start_prepared_video(tid)
    assert len(launched)==1

@pytest.mark.parametrize("value",["../secret","a"*31,"g"*32,"/"*32])
def test_traversal(service,value):
    with pytest.raises(ValueError):
        service.workspace(value)

@pytest.mark.parametrize("kwargs",[{"duration":0},{"duration":1201},{"width":1919},{"fps":0}])
def test_invalid_spec(service,kwargs):
    with pytest.raises(ValueError):
        service.create_video("topic",**kwargs)

def test_artifacts_confined(service):
    tid = service.create_video("light")
    p = service.workspace(tid)
    (p/"out/test.mp4").write_bytes(b"video")
    assert any(x["relative_path"]=="out/test.mp4" for x in service.get_artifacts(tid))
    assert all(Path(x["path"]).is_relative_to(p) for x in service.get_artifacts(tid))

def test_revision_requires_session(service):
    tid = service.create_video("light")
    p = service.workspace(tid)
    data = service.get_task_status(tid)
    data['state'] = 'failed'
    save(p/"task.json",data)
    with pytest.raises(RuntimeError,match="No resumable"):
        service.revise_video(tid,"brighter")

def test_schema_and_thread_id():
    result = SimpleNamespace(structuredContent={"threadId":"actual-session"},content=[])
    assert thread_id(result)=="actual-session"

def test_custom_events_preserved():
    import anyio
    async def check():
        send,read = anyio.create_memory_object_stream(3)
        class Root:
            method="codex/event"
            def model_dump(self,**kw):
                return {"method":self.method,"params":{"threadId":"abc"}}
        custom = SimpleNamespace(message=SimpleNamespace(root=Root()))
        ordinary = SimpleNamespace(message=SimpleNamespace(root=SimpleNamespace()))
        await send.send(custom)
        await send.send(ordinary)
        events=[]
        stream = EventStream(read,events.append)
        assert await stream.receive() is ordinary
        assert events[0]["params"]["threadId"]=="abc"
        await send.aclose();await read.aclose()
    asyncio.run(check())

def test_permissions_are_task_specific(service):
    policy = service.settings.policy(service.base/"abc")
    fs = policy["permissions"]["trendflow"]["filesystem"]
    assert fs[":root"]=="deny"
    assert policy["approval_policy"]=="never"
    assert policy["permissions"]["trendflow"]["network"]["enabled"] is False
    assert not service.settings.allow_cli_fallback
    assert all(v['enabled'] is False for v in policy['mcp_servers'].values())

def test_create_passes_policy_at_tool_level(service):
    client = CodexMCPClient(service.settings,service.base)
    captured = {}
    async def fake(name,args):
        captured.update(args)
    client.call = fake
    asyncio.run(client.create("test"))
    assert captured['config']['default_permissions']=='trendflow'
    assert 'sandbox' not in captured
