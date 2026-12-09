"""Planning, control and parallel review contracts; no remote models/media."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from pathlib import Path
import pytest
from trendflow.studio.segment_planning import EditableSegmentPlan,PlanConflict,apply_plan
from trendflow.studio.segment_queue import SegmentQueue,SegmentCancelled
from trendflow.studio.segment_scope import SegmentScopes,ScopeBusy
from trendflow.collaboration.store import digest
from test_segments_e2 import setup,approve

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


def action(p,operation,**values):return p.mutate(version=p.read()['version'],request_key=uuid4().hex,action=operation,**values)


def test_edit_reorder_split_merge_confirm_never_cuts_real_media(tmp_path):
    app,s=setup(tmp_path)
    try:
        before=s.snapshot('ch001');p=EditableSegmentPlan(app.root,app.config,app.manifest)
        action(p,'reorder',segments=['ch003','ch001','ch002'])
        action(p,'split',segment='ch002',at=4)
        parts=p.read()['segments'];new=next(x['id'] for x in parts if x['id'] not in ('ch001','ch002','ch003'))
        assert p.read()['blocked'] and s.snapshot('ch001')==before
        action(p,'merge',segments=['ch002',new]);r=action(p,'confirm')
        assert r['executable'] and r['confirmed']
        c,m=apply_plan(app.root,app.config,app.manifest)
        assert [ch.id for ch in m.chapters]==['ch003','ch001','ch002']
        assert c.duration==30 and s.snapshot('ch001')==before
    finally:app.close()


def test_confirm_invalid_draft_retains_active_media_plan(tmp_path):
    app,s=setup(tmp_path)
    try:
        p=EditableSegmentPlan(app.root,app.config,app.manifest);action(p,'confirm');active=p.read(active=True)['version']
        action(p,'split',segment='ch002',at=4);r=action(p,'confirm')
        assert r['confirmed'] and not r['executable'] and p.read(active=True)['version']==active
        _,manifest=apply_plan(app.root,app.config,app.manifest);assert len(manifest.chapters)==3
        assert s.snapshot('ch001')['technical_passed']
    finally:app.close()


def test_frozen_history_cannot_be_deleted_or_rewritten(tmp_path):
    app,s=setup(tmp_path)
    try:
        p=EditableSegmentPlan(app.root,app.config,app.manifest);approve(s)
        for op,params in [('delete',{'segment':'ch001'}),('edit',{'segment':'ch001','patch':{'target_duration':5}}),('split',{'segment':'ch001','at':5})]:
            with pytest.raises(ValueError,match='冻结'):action(p,op,**params)
        assert len(p.read()['segments'])==3
    finally:app.close()


def test_plan_cas_idempotency_and_historical_ids(tmp_path):
    app,_=setup(tmp_path)
    try:
        p=EditableSegmentPlan(app.root,app.config,app.manifest)
        request={'version':1,'request_key':uuid4().hex,'action':'add','patch':{'name':'new'}}
        first=p.mutate(**request);assert p.mutate(**request)==first
        sid=first['segments'][-1]['id'];action(p,'delete',segment=sid)
        assert action(p,'add')['segments'][-1]['id']!=sid
        with pytest.raises(PlanConflict):p.mutate(**{**request,'request_key':uuid4().hex})
    finally:app.close()


def test_concurrent_first_open_has_one_plan_head(tmp_path):
    app,_=setup(tmp_path);cfg=app.config;manifest=app.manifest;root=app.root;app.close()
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(lambda _:EditableSegmentPlan(root,cfg,manifest).read(),range(4)))
    assert {r['version'] for r in rows}=={1}


def test_reverse_dependency_lock_conflict_and_unrelated_review(tmp_path):
    app,s=setup(tmp_path);scope=SegmentScopes(app.root)
    try:
        with scope.hold('ch001','review',dependencies=['ch002']):
            with pytest.raises(ScopeBusy):
                with scope.hold('ch002','render'):pass
        with app.store.runner_lease(app.pid),scope.hold('@host-run','host'),scope.hold('ch002','render'):
            row=approve(s,'ch001');assert row['state']=='approved_frozen'
            with pytest.raises(ScopeBusy):approve(s,'ch002')
        assert s.get('ch001')['state']=='approved_frozen'
    finally:app.close()


def test_plan_draft_and_confirm_respect_active_render(tmp_path):
    app,_=setup(tmp_path);p=EditableSegmentPlan(app.root,app.config,app.manifest);scope=SegmentScopes(app.root)
    try:
        with app.store.runner_lease(app.pid),scope.hold('@host-run','host'),scope.hold('ch002','render'):
            action(p,'edit',segment='ch003',patch={'name':'changed label'})
            with pytest.raises(ScopeBusy):action(p,'confirm')
        assert action(p,'confirm')['confirmed']
    finally:app.close()


def test_queue_priority_control_and_safe_cancellation(tmp_path):
    q=SegmentQueue(tmp_path);key=uuid4().hex
    a=q.enqueue(['ch001','ch002'],key,priorities={'ch001':1,'ch002':90})
    assert q.enqueue(['ch001','ch002'],key,priorities={'ch001':1,'ch002':90})==a
    assert q.items()[0]['segment']=='ch002'
    q.control('ch002','pause');assert asyncio.run(q.checkpoint('ch002')) is False
    assert asyncio.run(q.checkpoint('ch001')) is True
    q.control('ch002','resume');q.control('ch002','cancel')
    with pytest.raises(SegmentCancelled):asyncio.run(q.checkpoint('ch002'))
    assert q.state('ch002')=='cancelled'


def test_semantic_changes_do_not_auto_activate_or_consume_budget(tmp_path):
    app,_=setup(tmp_path)
    try:
        p=EditableSegmentPlan(app.root,app.config,app.manifest)
        action(p,'edit',segment='ch002',patch={'target_duration':12,'requirements':['大字叙事'],'priority':90})
        r=action(p,'confirm');assert not r['executable'] and r['paid_calls']==0
        assert p.read(active=True) is None
        assert r['affected'][0]['requires']==['content','voice_timeline','storyboard','review']
    finally:app.close()


def test_legacy_toolchain_update_does_not_invalidate_unchanged_frozen_inputs(tmp_path):
    from trendflow.gateway.config import atomic_json
    from trendflow.collaboration.artifacts import file_hash
    import json
    app,s=setup(tmp_path)
    try:
        ch=app.manifest.chapters[0];row=app.state()['chapters'][ch.id];w=Path(row['workspace']);(w/'src').mkdir()
        data={'chapters':[app.chapter_plan(ch)],'brief':app.manifest.creative_brief.model_dump(),'width':app.config.width,'height':app.config.height,'fps':app.config.fps}
        (w/'src/data.js').write_text('export default '+json.dumps(data)+';',encoding='utf8')
        body=app.body();body['chapter_engine']['chapters'][ch.id]['key']='old-compatible-toolchain'
        body['chapter_engine']['chapters'][ch.id]['files']['src/data.js']=file_hash(w/'src/data.js');app.store.put(app.pid,body)
        approve(s,ch.id)
        assert app.key(ch)=='old-compatible-toolchain' and s.list()[0]['state']=='approved_frozen'
        second=app.manifest.chapters[1];app.revise(second.id,{'reason':'only second','scenes':{'S01':{'params':{'size':124}}}})
        assert app.key(ch)=='old-compatible-toolchain'
    finally:app.close()


def test_subtitle_request_is_local_geometry_not_new_voice_or_text(tmp_path):
    app,s=setup(tmp_path)
    try:
        row=s.review('ch001',revision=0,action='reject',signature=digest(s.snapshot('ch001')),request_key=uuid4().hex,text='字幕太小，请放大',start=1,end=2)
        plan=row['revision_plan']['creative_plan']
        assert not plan['requires_model'] and plan['patches']['ch001']['scenes']['S01']['params']=={'caption_size':56}
        from trendflow.studio.patches import validate_visual_patch
        with pytest.raises(ValueError):validate_visual_patch(app.manifest.chapters[0],{'scenes':{'S01':{'params':{'caption_size':10000}}}})
    finally:app.close()


def test_project_feedback_requires_explicit_scope_and_test_feedback_is_not_user(tmp_path):
    app,s=setup(tmp_path)
    try:
        row=s.review('ch001',revision=0,action='reject',signature=digest(s.snapshot('ch001')),request_key=uuid4().hex,text='本项目使用大字',start=1,end=2,project_scope_confirmed=True,isolated_test=True)
        assert row['project_requirements'][0]['scope']==app.pid and not row['project_requirements'][0]['confirmed']
        assert 'project_requirements' not in s.get('ch002')
    finally:app.close()


def test_new_application_plan_api_is_versioned_and_never_authorizes_models(tmp_path):
    from fastapi.testclient import TestClient
    from trendflow.workbench.api import create_app
    a=create_app(tmp_path,allow_worker=False)
    with TestClient(a) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token']
        pid=c.post('/api/projects',json={'config':{'topic':'offline topic plan'}}).json()['id'];base='/api/projects/'+pid
        first=c.get(base+'/editable-segment-plan').json();assert first['segments']==[]
        body={'version':first['version'],'request_key':uuid4().hex,'action':'add','patch':{'name':'Opening','target_duration':15}}
        saved=c.post(base+'/editable-segment-plan',json=body);assert saved.status_code==200
        assert c.post(base+'/editable-segment-plan',json=body).json()==saved.json()
        assert c.post(base+'/editable-segment-plan',json={**body,'request_key':uuid4().hex}).status_code==409
        assert c.post(base+'/segment-queue',json={'request_key':uuid4().hex,'segments':['ch001']}).status_code==422
        assert c.post(base+'/segment-agent-tasks/not-real/execute',json={'preview':{}}).status_code==409
        assert c.get(base+'/editable-segment-plan',headers={'Origin':'https://evil.example'}).status_code==403
        assert c.get(base+'/segment-queue').json()['items']==[]
