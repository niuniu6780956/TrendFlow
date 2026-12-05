"""Offline application safety, chapter boundaries, paid resume and cache evidence."""
import asyncio
import json
import pytest
from trendflow.studio.config import ProductionConfig,Budgets
from trendflow.studio.app import ProductionApp,ProductionBlocked
from trendflow.gateway.config import atomic_json
from trendflow.collaboration.artifacts import file_hash

# Windows asyncio uses a loopback socketpair for its internal wakeup pipe.
# Permit only loopback in these offline tests; external connections stay blocked.
pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


def cfg(tmp_path,**kwargs):return ProductionConfig(topic='二进制',team='reduced',output_dir=str(tmp_path),**kwargs)


def test_long_chapters_are_contiguous_and_bounded(tmp_path):
    c=cfg(tmp_path,duration=601)
    chapters=c.structure()['chapters']
    assert chapters[0]['start']==0 and chapters[-1]['end']==601
    assert all(a['end']==b['start'] for a,b in zip(chapters,chapters[1:]))
    assert all(0<x['end']-x['start']<=30 for x in chapters)


@pytest.mark.parametrize('values',[{'width':1921},{'aspect':'9:16'},{'max_revisions':3},{'budgets':{'technical':4}},{'topic':'sk-abcdefghijklmnopqrstuvwxyz1234567890'}])
def test_unsafe_or_unsupported_request_rejected(tmp_path,values):
    raw=cfg(tmp_path).model_dump();raw.update(values)
    with pytest.raises(ValueError):ProductionConfig.model_validate(raw)


def test_budget_is_durable_before_call_and_resume_never_replays(tmp_path):
    app=ProductionApp(cfg(tmp_path,budgets=Budgets(content=1)),allow_paid=True)
    app.reserve('research','content',{'input_signature':'first'})
    app.close()
    resumed=ProductionApp(cfg(tmp_path,budgets=Budgets(content=1)),resume=True,allow_paid=True)
    with pytest.raises(ProductionBlocked,match='Existing or uncertain'):resumed.reserve('research','content',{})
    with pytest.raises(ProductionBlocked,match='Budget exhausted'):resumed.reserve('hook','content',{})
    resumed.close()


def test_resume_requires_unchanged_config(tmp_path):
    app=ProductionApp(cfg(tmp_path));app.close()
    with pytest.raises(ValueError,match='configuration changed'):ProductionApp(cfg(tmp_path,duration=10),resume=True)


def test_cached_output_tampering_blocks_without_model(tmp_path):
    app=ProductionApp(cfg(tmp_path));p=tmp_path/'source.txt';p.write_text('original')
    body=app.body();body['studio']['stages']['source']={'status':'completed','files':{'source.txt':file_hash(p)}};app.store.put(app.pid,body)
    assert app.stage_cached('source')
    p.write_text('changed')
    with pytest.raises(ProductionBlocked,match='output changed'):app.stage_cached('source')
    app.close()


def test_full_team_unavailability_stops_before_retrieval(tmp_path):
    app=ProductionApp(ProductionConfig(topic='test',output_dir=str(tmp_path)))
    with pytest.raises(ProductionBlocked,match='Full team unavailable'):asyncio.run(app.sources())
    assert not app.body()['studio']['units'];app.close()


def test_no_permission_never_reserves_paid_unit(tmp_path):
    app=ProductionApp(cfg(tmp_path))
    with pytest.raises(ProductionBlocked):app.reserve('research','content',{})
    assert not app.body()['studio']['units'];app.close()


def test_tts_permission_cannot_be_relabelled_as_an_agent_unit(tmp_path):
    app=ProductionApp(cfg(tmp_path),allow_tts=True)
    with pytest.raises(ProductionBlocked,match='TTS permission is separate'):
        asyncio.run(app.role('research','researcher','no permission',{},group='tts'))
    assert not app.body()['studio']['units'];app.close()


def test_completed_graph_resume_reuses_all_stages(tmp_path,monkeypatch):
    app=ProductionApp(cfg(tmp_path))
    from trendflow.studio.app import STAGES
    body=app.body();body['studio']['stages']={n:{'status':'completed','files':{}} for n in STAGES};app.store.put(app.pid,body)
    async def forbidden():raise AssertionError('Must not dispatch a paid or completed host stage')
    for n in STAGES:monkeypatch.setattr(app,n,forbidden)
    asyncio.run(app.run());assert not app.body()['studio']['units'];app.close()


def test_route_change_does_not_spend_a_unit(tmp_path):
    from agent_helpers import make_registry
    registry=make_registry(tmp_path)
    app=ProductionApp(cfg(tmp_path/'project'),registry=registry,allow_paid=True)
    registry.gateway.models['gemini_writer'].model_id='different-model'
    with pytest.raises(ProductionBlocked,match='Route/contract changed'):
        asyncio.run(app.role('research','researcher','research',{}))
    assert not app.body()['studio']['units'];app.close()


def test_changed_registered_parent_invalidates_cache(tmp_path):
    app=ProductionApp(cfg(tmp_path))
    aid=app.register({'value':'real local input'},'brief','input')
    assert app.register({'value':'real local input'},'brief','input')==aid
    body=app.body();body['studio']['stages']['sources']={'status':'completed','artifact_ids':[aid]};app.store.put(app.pid,body)
    _,file=app.artifacts.verify(app.pid,aid);file.write_text('{}')
    with pytest.raises(ValueError,match='integrity'):app.stage_cached('sources')
    app.close()


def test_visual_repair_retains_content_and_limits_rounds():
    from trendflow.studio.revisions import visual_revision_plan
    r={'verdict':'revise','observations':[{'at_seconds':4,'issue':'minor 转场突兀','fix':'平滑位移'}]}
    p=visual_revision_plan(r,video_sha256='a'*64,report_sha256='b'*64,duration=30,round_number=1,max_rounds=2)
    assert {'script','narration','tts'}<=set(p['preserve'])
    assert p['dependency_invalidation']==['render','host_qa','film_review']
    assert p['max_source_calls']==p['max_review_calls']==1
    with pytest.raises(ValueError,match='round limit'):
        visual_revision_plan(r,video_sha256='a',report_sha256='b',duration=30,round_number=3,max_rounds=2)


@pytest.mark.parametrize('issue,at',[('事实错误需改稿',4),('配音重录',4),('minor 显示错误',31)])
def test_repair_rejects_unapproved_content_and_wrong_clock(issue,at):
    from trendflow.studio.revisions import visual_revision_plan
    with pytest.raises(ValueError):
        visual_revision_plan({'verdict':'revise','observations':[{'at_seconds':at,'issue':issue,'fix':'fix'}]},
            video_sha256='a',report_sha256='b',duration=30,round_number=1,max_rounds=2)


def test_multi_chapter_execution_is_explicitly_blocked_without_spending(tmp_path):
    app=ProductionApp(cfg(tmp_path,duration=600))
    with pytest.raises(ProductionBlocked,match='Multi-chapter contract'):
        asyncio.run(app.sources())
    assert not app.body()['studio']['units'];app.close()


def test_technical_limit_keeps_old_default_and_caps_studio_chapters(tmp_path):
    from trendflow.agents import AgentRegistry
    from trendflow.agents.runtime import AgentRuntime
    r=AgentRegistry()
    assert AgentRuntime(r).technical_duration_limit==20
    assert AgentRuntime(r,technical_duration_limit=60).technical_duration_limit==60
    with pytest.raises(ValueError):AgentRuntime(r,technical_duration_limit=61)


def test_failed_content_never_reaches_voice_and_resume_never_resends(tmp_path,monkeypatch):
    from trendflow.studio.app import STAGES
    app=ProductionApp(cfg(tmp_path),allow_paid=True,allow_tts=True)
    observed={'network_calls':0,'voice_calls':0}
    async def local_sources():pass
    async def failing_content():
        app.reserve('research','content',{'fixture':'explicit offline failure'})
        observed['network_calls']+=1  # simulated boundary, no actual HTTP/model
        raise ProductionBlocked('explicit offline timeout fixture')
    async def forbidden_voice():observed['voice_calls']+=1
    monkeypatch.setattr(app,'sources',local_sources)
    monkeypatch.setattr(app,'content',failing_content)
    monkeypatch.setattr(app,'voice',forbidden_voice)
    first=asyncio.run(app.run());second=asyncio.run(app.run())
    assert first['status']==second['status']=='blocked'
    assert observed=={'network_calls':1,'voice_calls':0}
    assert not (tmp_path/'studio.running').exists()
    app.close()


def test_offline_suite_still_blocks_external_connections():
    guard=pytest.importorskip('pytest_socket')
    import socket
    with socket.socket() as s:
        with pytest.raises(guard.SocketConnectBlockedError):s.connect(('192.0.2.1',443))


def test_host_handoff_retains_actual_source_lineage(tmp_path):
    app=ProductionApp(cfg(tmp_path));(app.workspace/'src').mkdir(parents=True)
    path=app.workspace/'src/index.html';path.write_text('<canvas></canvas>')
    origin=app.artifacts.register(app.pid,path,'technical_file',slot='original/source',creator_role='animation_engineer',validated=True)
    brief=app.register({'topic':'local offline fixture'},'brief','brief')
    body=app.body();body['studio']['inputs']={'brief':brief};app.store.put(app.pid,body)
    manifest=app.technical_manifest('composition_engineer')
    a,_=app.artifacts.verify(app.pid,manifest['src/index.html'])
    assert {origin['artifact_id'],brief}<=set(a['parent_artifact_ids'])
    app.close()


def test_failed_render_does_not_accept_old_video(tmp_path,monkeypatch):
    from types import SimpleNamespace
    app=ProductionApp(cfg(tmp_path));(app.workspace/'out').mkdir(parents=True)
    (app.workspace/'tools').mkdir();(app.workspace/'tools/render.mjs').write_text('// offline fixture')
    (app.workspace/'out/final.mp4').write_bytes(b'explicit old offline fixture, not an actual video')
    monkeypatch.setattr('trendflow.render_bridge.RenderBridge',lambda root:SimpleNamespace(render=lambda request:{'passed':False}))
    with pytest.raises(ProductionBlocked,match='validated MP4'):asyncio.run(app.render())
    assert app.body()['studio']['video_version']==0
    assert (app.workspace/'out/final.mp4').read_bytes().startswith(b'explicit old')
    app.close()
