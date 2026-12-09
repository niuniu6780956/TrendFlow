"""Isolated mocked contracts only; no providers, renderer, TTS or uploads."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
import json
import pytest
from agent_helpers import make_registry
from trendflow.agents.fixtures import fixture
from trendflow.collaboration.store import CollaborationStore,digest
from trendflow.collaboration.artifacts import ArtifactStore,file_hash
from trendflow.collaboration.mock import MockRuntime
from trendflow.gateway.config import atomic_json
from trendflow.studio.config import ProductionConfig
from trendflow.studio.creative_brief import CreativeBrief
from trendflow.studio.imports import ImportedFile
from trendflow.studio.segment_tasks import SegmentTaskAdapter,classify_rework,topic_preview

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


@pytest.fixture
def isolated(tmp_path,monkeypatch):
    # Explicit synthetic media inspection, never a real-media acceptance claim.
    monkeypatch.setattr('trendflow.collaboration.artifacts.inspect_media',lambda *a:{'decoded':True,'has_audio':True,'has_video':True})
    registry=make_registry(tmp_path)
    root=tmp_path/'project';root.mkdir()
    store=CollaborationStore(root/'registry');pid=store.create('MOCK segment adapter','mock',10)
    artifacts=ArtifactStore(store,max_file_bytes=512*1024**2)
    workspace=root/'chapters/ch001/v1';(workspace/'out').mkdir(parents=True);(workspace/'qa/chapter-qa').mkdir(parents=True)
    video=workspace/'out/final.mp4';video.write_bytes(b'EXPLICIT MOCK MEDIA BYTES, NOT REAL VIDEO')
    picture=workspace/'qa/chapter-qa/contact-1.jpg';picture.write_bytes(b'EXPLICIT MOCK IMAGE, NOT A REAL FRAME')
    script=fixture(registry.get('head_writer'))[2]['deliverables']['script.json']
    board=fixture(registry.get('storyboard_director'))[2]['deliverables']['storyboard.json']
    refs={}
    for name,kind,value in [('script','script.json',script),('board','storyboard.json',board)]:
        path=root/(name+'.json');atomic_json(path,value)
        refs[name]=ImportedFile(path=str(path),sha256=file_hash(path),kind=kind,version=1,source='explicit synthetic offline fixture')
    chapter=SimpleNamespace(id='ch001',title='MOCK chapter',duration=10,files=refs,source_files={},scenes=[])
    va=artifacts.register(pid,video,'video',slot='ch001/video',validated=True,evidence_source='mock')
    item={'status':'completed','key':'mock-key','version':1,'workspace':str(workspace),
          'files':{'out/final.mp4':file_hash(video)},'video_artifact':va['artifact_id'],'qa':{'passed':True},'professional_review':'pending'}
    body=store.body(pid);body['chapter_engine']={'chapters':{'ch001':item},'revisions':{}};store.put(pid,body)
    app=SimpleNamespace(root=root,store=store,pid=pid,artifacts=artifacts,memory=None,
        config=ProductionConfig(topic='MOCK only',duration=10,width=640,height=360,production_mode='manual_segments'),
        manifest=SimpleNamespace(chapters=[chapter],creative_brief=CreativeBrief(),fixture=True))
    app.body=lambda:store.body(pid);app.state=lambda:app.body()['chapter_engine'];app.key=lambda ch:'mock-key'
    def cached(ch,key,**kwargs):
        assert key=='mock-key'
        if file_hash(video)!=app.state()['chapters']['ch001']['files']['out/final.mp4']:raise ValueError('Mock video changed')
        return True
    app.cached=cached
    runtime=MockRuntime(registry);adapter=SegmentTaskAdapter(app,registry=registry,runtime=runtime)
    yield app,adapter,runtime,registry
    store.close()


def test_professional_preview_reuses_original_contracts_and_creates_no_grants(isolated):
    app,adapter,runtime,_=isolated
    value=adapter.prepare('ch001')
    assert len(value['units'])==3 and not value['grant_created'] and value['model_calls']==0
    assert not runtime.calls and not app.store.db.execute('SELECT 1 FROM grants').fetchone()
    av=next(u for u in value['units'] if u['role_id']=='audiovisual_reviewer')
    visual=next(u for u in value['units'] if u['role_id']=='visual_reviewer')
    audience=next(u for u in value['units'] if u['role_id']=='audience_reviewer')
    assert av['media_scope']=='complete_audible_mp4' and len(av['media_ids'])==1
    assert visual['media_scope']=='actual_decoded_image_samples_not_full_video'
    assert audience['media_ids']==[] and 'not_media_understanding' in audience['media_scope']
    assert all(u['evidence_source']=='mock' and u['preview']['scheduler_preview']['evidence_source']=='mock' for u in value['units'])
    assert all(a['evidence_source']=='mock' for a in app.store.artifacts(app.pid))


def test_prepare_is_idempotent_and_immutable(isolated):
    app,adapter,runtime,_=isolated
    first=adapter.prepare('ch001');ids=[u['task_id'] for u in first['units']]
    second=adapter.prepare('ch001')
    assert ids==[u['task_id'] for u in second['units']]
    assert len(app.store.tasks(app.pid))==3 and not runtime.calls


def test_missing_inputs_are_blocked_not_forged_task_deliveries(isolated):
    app,adapter,runtime,_=isolated
    result=adapter.prepare('ch001',purpose='production')
    assert all(u['blocked'] for u in result['units'])
    assert not app.store.tasks(app.pid) and not runtime.calls
    assert all(a['creator_role'] not in ('art_director','motion_designer') for a in app.store.artifacts(app.pid))


def test_no_existing_grant_means_no_dispatch(isolated):
    _,adapter,runtime,_=isolated
    unit=adapter.prepare('ch001')['units'][-1]
    with pytest.raises(ValueError,match='许可'):asyncio.run(adapter.run_one(unit['task_id'],unit['preview']))
    assert not runtime.calls


def test_isolated_exact_grant_dispatches_once_through_original_scheduler(isolated):
    app,adapter,runtime,_=isolated
    unit=adapter.prepare('ch001')['units'][-1];preview=unit['preview']
    # Explicit mock grant made by this test, never by adapter.prepare/run_one.
    adapter.scheduler.authorize(app.pid,unit['task_id'],preview['scheduler_preview'],paid=True)
    asyncio.run(adapter.run_one(unit['task_id'],preview))
    assert len(runtime.calls)==1
    receipt=next(r for r in adapter.receipts('ch001') if r['task_id']==unit['task_id'])
    assert receipt['status']=='completed' and receipt['attempts'][0]['evidence_source']=='mock'
    handoff=adapter.handoff(unit['task_id'])
    assert handoff['evidence_source']=='mock' and handoff['registered_outputs']
    assert handoff['automatic_apply'] is False and handoff['model_calls']==0
    pending=next(u for u in adapter.prepare('ch001')['units'] if u['role_id']=='visual_reviewer')
    with pytest.raises(ValueError,match='未正式完成'):adapter.handoff(pending['task_id'])
    with pytest.raises(ValueError,match='已有尝试'):asyncio.run(adapter.run_one(unit['task_id'],adapter.preview(unit['task_id'])))
    assert len(runtime.calls)==1


def test_exact_media_grant_and_current_sha_are_required(isolated):
    app,adapter,runtime,_=isolated
    unit=next(u for u in adapter.prepare('ch001')['units'] if u['role_id']=='audiovisual_reviewer')
    adapter.scheduler.authorize(app.pid,unit['task_id'],unit['preview']['scheduler_preview'],paid=True)
    with pytest.raises(ValueError,match='媒体'):asyncio.run(adapter.run_one(unit['task_id'],unit['preview']))
    assert not runtime.calls
    p=Path(app.state()['chapters']['ch001']['workspace'])/'out/final.mp4';p.write_bytes(b'tampered mock bytes')
    with pytest.raises(ValueError):asyncio.run(adapter.run_one(unit['task_id'],unit['preview']))
    assert not runtime.calls


def test_route_change_invalidates_the_reviewed_preview(isolated):
    app,adapter,runtime,registry=isolated
    unit=adapter.prepare('ch001')['units'][-1]
    alias=registry.get('audience_reviewer').model_alias
    registry.gateway.models[alias].model_id='changed-only-in-isolated-registry'
    with pytest.raises(ValueError,match='路由'):asyncio.run(adapter.run_one(unit['task_id'],unit['preview']))
    assert not runtime.calls


@pytest.mark.parametrize('text,kind,role',[
    ('画面太普通，需要重新设计','visual','art_director'),('转场生硬','transition','editing_director'),
    ('旁白不好听','voice','voice_director'),('文稿表达不清楚','content','head_writer'),
    ('事实错误','facts','fact_checker'),('音乐太吵','audio','sound_designer')])
def test_rework_roles_are_explicit_and_no_automatic_execution(text,kind,role):
    plan=classify_rework(text)
    assert plan['kind']==kind and role in plan['roles']
    assert not plan['automatic_execute'] and not plan['automatic_retry']
    if kind in ('visual','transition'):assert 'real_voice' in plan['preserve']


def test_local_patch_does_not_expand_to_paid_agent_calls():
    plan=classify_rework('字幕太小',{'kind':'visual','requires_model':False,'patches':{'ch001':{'reason':'explicit'}}})
    assert plan['local_patch_available'] and plan['model_calls']==0 and plan['roles']==[]


def test_topic_preview_lists_original_unavailable_routes_without_a_probe(isolated,monkeypatch):
    _,_,_,registry=isolated
    calls=[]
    def availability(self,role,*a,**kw):
        calls.append(role.role_id)
        return {'status':'unavailable' if role.role_id=='head_writer' else 'ready','code':'HISTORICAL_ONLY'}
    monkeypatch.setattr('trendflow.studio.segment_tasks.AgentRuntime.availability',availability)
    cfg=ProductionConfig(topic='offline new topic',duration=30)
    result=topic_preview(cfg,registry=registry)
    assert 'head_writer: unavailable' in result['blocked'] and result['model_calls']==result['tts_calls']==result['media_uploads']==0
    assert not result['authorization']['grant_created'] and not result['authorization']['old_E1_permits_reusable']
    assert result['planning_model_interface']['future_hashes']=='not_generated'
    assert calls and all(r['model']['actual_model_id']=='explicit-offline-model' for r in result['roles'] if r['role_id'] not in ('animation_engineer','composition_engineer','qa_engineer'))


def test_global_roles_register_real_producer_edges_without_future_hashes(isolated):
    app,adapter,runtime,registry=isolated
    _,inputs,_=fixture(registry.get('researcher'))
    aid=adapter._json(inputs['evidence'],'evidence','offline/global-evidence')
    value=adapter.prepare_topic(inputs={'evidence':aid})
    assert not runtime.calls and not value['grant_created']
    units={u['role_id']:u for u in value['units']}
    assert units['researcher']['preview']['scheduler_preview']['max_calls']==1
    assert units['head_writer']['dependencies'] and units['head_writer']['preview'] is None
    assert not units['chief_director']['registered'] and any('formal_script' in b for b in units['chief_director']['blocked'])
    assert app.store.db.execute('SELECT COUNT(*) FROM grants').fetchone()[0]==0


def test_global_confirmed_input_path_preserves_host_origin_not_fake_writer(isolated):
    app,adapter,runtime,registry=isolated
    _,inputs,_=fixture(registry.get('hook_director'))
    facts=adapter._json(inputs['facts'],'facts','offline/facts')
    evidence=adapter._json(inputs['evidence'],'evidence','offline/evidence')
    ref=app.manifest.chapters[0].files['script']
    script=adapter._register(ref.path,ref.kind,'offline/supplied-script')
    value=adapter.prepare_topic(inputs={'facts':facts,'evidence':evidence,'script':script})
    assert not any(u['role_id'] in ('head_writer','researcher') for u in value['units'])
    director=next(u for u in value['units'] if u['role_id']=='chief_director')
    assert director['registered'] and director['preview'] is None # real story producer still needed
    assert not any(a['creator_role']=='head_writer' for a in app.store.artifacts(app.pid))
    assert not runtime.calls


def test_explicit_project_context_is_bounded_and_invalidates_old_execution(isolated):
    app,adapter,runtime,_=isolated
    context={'requirements':['只修改本项目字体'],'priority':1,'plan_version':2,
             'feedback':[{'id':'test-fixture-feedback','origin':'test_fixture','text':'隔离评价，不是真实用户认可'}]}
    unit=adapter.prepare('ch001',context=context)['units'][-1]
    adapter.scheduler.authorize(app.pid,unit['task_id'],unit['preview']['scheduler_preview'],paid=True)
    with pytest.raises(ValueError,match='项目要求'):asyncio.run(adapter.run_one(unit['task_id'],unit['preview']))
    with pytest.raises(ValueError,match='项目要求'):asyncio.run(adapter.run_one(unit['task_id'],unit['preview'],current_context={**context,'plan_version':3}))
    assert not runtime.calls
    with pytest.raises(ValueError):adapter.prepare('ch001',context={'global_preferences':['unconfirmed']})
    with pytest.raises(ValueError):adapter.prepare('ch001',context={'feedback':[{}]*6})


@pytest.mark.parametrize('existing',[False,True])
def test_live_project_lease_forces_dry_preview_without_body_updates(isolated,existing):
    app,adapter,runtime,_=isolated
    if existing:adapter.prepare('ch001')
    with app.store.runner_lease(app.pid):
        before=app.body();tasks=app.store.tasks(app.pid)
        value=adapter.prepare('ch001')
        assert value['registration_blocked'] and app.body()==before
        assert app.store.tasks(app.pid)==tasks
        local=adapter.prepare('ch001',purpose='rework',text='字太小',creative_plan={'kind':'visual','requires_model':False,'patches':{'ch001':{}}})
        assert local['registration_blocked'] and app.body()==before and local['units']==[]
        global_preview=adapter.prepare_topic()
        assert global_preview['registration_blocked'] and app.body()==before
    assert not runtime.calls


def test_forecast_exceeding_original_budget_is_blocked_and_does_not_mutate_config(isolated,monkeypatch):
    _,_,_,registry=isolated
    monkeypatch.setattr('trendflow.studio.segment_tasks.AgentRuntime.availability',lambda *a,**kw:{'status':'ready'})
    config=ProductionConfig(topic='isolated budget forecast',duration=30);before=config.model_dump()
    result=topic_preview(config,registry=registry)
    assert not result['authorization']['fits_original_budget']
    assert result['authorization']['budget_required']['technical']>config.budgets.technical
    assert any('超过原配置' in reason for reason in result['blocked'])
    assert config.model_dump()==before and not result['authorization']['grant_created']
