import json
from types import SimpleNamespace
import pytest
from trendflow.render_bridge import RenderBridge
from trendflow.service import save

@pytest.fixture
def bridge(tmp_path,monkeypatch):
    for name in ('out','qa','logs','tools','requirements'):(tmp_path/name).mkdir()
    save(tmp_path/'requirements/runtime.json',{'environment':'wsl'})
    monkeypatch.setattr('trendflow.render_bridge.host_runtime',lambda:{'node':'trusted-node','node_modules':'trusted-modules'})
    return RenderBridge(tmp_path)

def test_host_invocation_is_fixed_and_restores_linux_manifest(bridge,monkeypatch):
    captured=[]
    def run(args,**kw):
        captured.append(args)
        assert json.loads((bridge.root/'requirements/runtime.json').read_text())['node']=='trusted-node'
        assert 'shell' not in kw
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr('trendflow.render_bridge.subprocess.run',run)
    result=bridge.render({'id':'a'*32,'mode':'final'})
    assert result['passed']
    assert captured==[['trusted-node',str(bridge.root/'tools/render.mjs'),'final']]
    assert json.loads((bridge.root/'requirements/runtime.json').read_text())=={'environment':'wsl'}

def test_arbitrary_operations_are_rejected(bridge):
    with pytest.raises(ValueError):bridge.render({'id':'a'*32,'mode':'final; arbitrary-command'})
    with pytest.raises(ValueError):bridge.render({'id':'a'*32,'mode':'final','command':'arbitrary-command'})

def test_engine_failure_does_not_report_success(bridge,monkeypatch):
    monkeypatch.setattr('trendflow.render_bridge.subprocess.run',lambda *a,**kw:SimpleNamespace(returncode=1))
    assert not bridge.render({'id':'b'*32,'mode':'stills'})['passed']
    assert json.loads((bridge.root/'requirements/runtime.json').read_text())=={'environment':'wsl'}

def test_revision_does_not_replay_old_requests(bridge):
    old=bridge.root/'.render-requests'/('c'*32+'.json')
    old.write_text('{"mode":"final"}')
    restarted=RenderBridge(bridge.root)
    assert old.name in restarted.seen


def test_every_successful_render_is_archived_without_changing_engine(bridge,monkeypatch):
    (bridge.root/'src').mkdir();(bridge.root/'src/index.html').write_text('Synthetic archive unit fixture, not a video')
    save(bridge.root/'requirements/request.json',{'unit_fixture':True})
    (bridge.root/'out/final.mp4').write_bytes(b'Not an actual rendered video; archive fixture only')
    monkeypatch.setattr('trendflow.render_bridge.subprocess.run',lambda *a,**kw:SimpleNamespace(returncode=0))
    result=bridge.render({'id':'d'*32,'mode':'final'})
    history=bridge.root/result['render_history']
    assert (history/'final.mp4').read_bytes()==(bridge.root/'out/final.mp4').read_bytes()
    assert (history/'src/index.html').exists()
