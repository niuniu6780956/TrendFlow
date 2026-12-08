"""Isolated offline ledger tests; synthetic bytes are not video acceptance."""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
import pytest
from trendflow.studio.chapters import ChapterProductionApp
from trendflow.studio.config import ProductionConfig
from trendflow.studio.segments import SegmentStudio, ReviewConflict
from trendflow.collaboration.store import digest
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


def setup(tmp_path):
    manifest=tmp_path/'imports.json'
    captions=tmp_path/'captions.json';atomic_json(captions,{'captions':[]})
    caption_ref={'path':str(captions),'sha256':file_hash(captions),'kind':'captions','version':1,'source':'offline synthetic contract'}
    atomic_json(manifest,{'source':'isolated offline synthetic contract','fixture':True,'chapters':[
        {'id':f'ch{i:03d}','title':str(i),'duration':10,'files':{'captions':caption_ref},'scenes':[{'id':'S01','start':0,'end':10,'text':'offline','component':'dynamic_title','params':{}}]} for i in range(1,4)]})
    cfg=ProductionConfig(topic='offline',duration=30,entry_stage='voice',import_manifest=str(manifest),output_dir=str(tmp_path/'project'),production_mode='manual_segments')
    app=ChapterProductionApp(cfg)
    body=app.body()
    for ch in app.manifest.chapters:
        w=app.root/'chapters'/ch.id/'v1-offline';(w/'out').mkdir(parents=True)
        (w/'out/final.mp4').write_bytes(b'OFFLINE TEST, NOT VIDEO '+ch.id.encode())
        body['chapter_engine']['chapters'][ch.id]={'key':app.key(ch),'status':'completed','version':1,
            'workspace':str(w),'files':{'out/final.mp4':file_hash(w/'out/final.mp4')},'qa':{'passed':True},'professional_review':'pending'}
    app.store.put(app.pid,body)
    return app,SegmentStudio(app)


def approve(studio,sid='ch001',**overrides):
    return studio.review(sid,revision=studio.get(sid)['revision'],action='approve',signature=digest(studio.snapshot(sid)),request_key=uuid4().hex,**overrides)


def test_legacy_hash_and_new_default():
    c=ProductionConfig(topic='old')
    assert 'production_mode' not in c.model_dump()
    from trendflow.workbench.api import ProjectRequest
    assert ProjectRequest(config={'topic':'new'}).config['production_mode']=='manual_segments'
    assert ProjectRequest(config={'topic':'old','production_mode':'automatic'}).config['production_mode']=='automatic'


def test_idempotent_approval_freezes_exact_inputs(tmp_path):
    app,s=setup(tmp_path)
    try:
        args=dict(revision=0,action='approve',signature=digest(s.snapshot('ch001')),request_key=uuid4().hex)
        a=s.review('ch001',**args);assert s.review('ch001',**args)==a
        assert a['state']=='approved_frozen' and a['approval']['snapshot']['project']==app.pid
        with pytest.raises(ValueError,match='冻结'):app.revise('ch001',{'reason':'change','scenes':{'S01':{'params':{'size':90}}}})
        with pytest.raises(ReviewConflict):s.review('ch001',**{**args,'text':'changed'})
    finally:app.close()


def test_stale_content_cannot_be_approved_or_composed(tmp_path):
    app,s=setup(tmp_path)
    try:
        approve(s)
        p=Path(app.state()['chapters']['ch001']['workspace'])/'out/final.mp4';p.write_bytes(b'changed')
        assert s.list()[0]['state']=='approval_stale'
        assert not s.gate(engineering=True)['allowed']
        with pytest.raises(ValueError,match='门禁'):asyncio.run(app.compose())
    finally:app.close()


def test_reject_interval_bound_to_version_and_project(tmp_path):
    app,s=setup(tmp_path)
    try:
        snap=s.snapshot('ch002')
        row=s.review('ch002',revision=0,action='reject',signature=digest(snap),request_key=uuid4().hex,text='标题太小',start=1,end=3)
        plan=row['revision_plan']
        assert plan['video_sha256']==snap['video_sha256'] and plan['affected_chapters']==['ch002']
        assert 'voice' in plan['preserve'] and plan['model_calls']==0
        assert s.get('ch001')['state']=='planned'
        with pytest.raises(ValueError,match='区间'):s.review('ch003',revision=0,action='reject',signature=digest(s.snapshot('ch003')),request_key=uuid4().hex,text='x',start=3,end=2)
    finally:app.close()


def test_all_approvals_do_not_forge_professional_review(tmp_path):
    app,s=setup(tmp_path)
    try:
        for sid in ('ch001','ch002','ch003'):approve(s,sid,isolated_test=True)
        assert s.gate(engineering=True)['allowed']
        assert not s.gate()['allowed']
        assert any('专业' in x for x in s.gate()['blockers'])
        with pytest.raises(ValueError,match='门禁'):asyncio.run(app.compose())
    finally:app.close()


def test_concurrent_cas_approvals_only_one_wins(tmp_path):
    app,s=setup(tmp_path);cfg=app.config;sig=digest(s.snapshot('ch001'));app.close()
    def work(_):
        engine=ChapterProductionApp(cfg,resume=True)
        try:
            try:
                SegmentStudio(engine).review('ch001',revision=0,action='approve',signature=sig,request_key=uuid4().hex)
                return True
            except ValueError:return False
        finally:engine.close()
    with ThreadPoolExecutor(max_workers=2) as pool:assert sum(pool.map(work,range(2)))==1
    engine=ChapterProductionApp(cfg,resume=True)
    try:assert SegmentStudio(engine).get('ch001')['revision']==1
    finally:engine.close()


def test_freeze_other_segment_survives_scoped_revision(tmp_path):
    app,s=setup(tmp_path)
    try:
        row=approve(s);before=s.snapshot('ch001')
        app.revise('ch002',{'reason':'isolated local change','scenes':{'S01':{'params':{'size':90}}}})
        assert s.snapshot('ch001')==before
        assert s.get('ch001')['approval']==row['approval']
        assert not s.gate(engineering=True)['allowed']
    finally:app.close()


def test_unfreeze_explicit_and_old_signature_refused(tmp_path):
    app,s=setup(tmp_path)
    try:
        approve(s);snap=s.snapshot('ch001')
        row=s.review('ch001',revision=1,action='unfreeze',signature=digest(snap),request_key=uuid4().hex)
        assert row['approval'] is None
        with pytest.raises(ReviewConflict):s.review('ch001',revision=2,action='approve',signature='0'*64,request_key=uuid4().hex)
    finally:app.close()


def test_rights_revocation_stales_only_referencing_segment(tmp_path):
    app,s=setup(tmp_path)
    class Memory:
        rights='allowed'
        def file(self,aid):
            return {'id':aid,'version':1,'sha256':'a'*64,'metadata':{'rights':self.rights,'lifecycle':'active'}},Path('unused')
    memory=Memory();app.memory=memory
    body=app.body();body['chapter_engine']['chapters']['ch002']['matching']={'matches':[{'selected':{'id':'asset'},'applied':True}]};app.store.put(app.pid,body)
    try:
        approve(s,'ch001');approve(s,'ch002')
        memory.rights='unknown';rows=s.list()
        assert rows[0]['state']=='approved_frozen'
        assert rows[1]['state']=='approval_stale'
        memory.rights='allowed'
        assert s.list()[1]['state']=='approval_stale' # no silent resurrection
    finally:app.close()


def test_source_dependency_changes_cannot_restore_historical_approval(tmp_path):
    app,s=setup(tmp_path)
    try:
        approve(s)
        ref=app.manifest.chapters[0].files['captions'];Path(ref.path).write_text('{"captions":[1]}')
        assert s.list()[0]['state']=='approval_stale'
        assert not s.gate(engineering=True)['allowed']
    finally:app.close()


def test_live_runner_excludes_human_review_mutations(tmp_path):
    app,s=setup(tmp_path)
    try:
        with app.store.runner_lease(app.pid):
            with pytest.raises(ValueError,match='already active'):approve(s)
        assert s.get('ch001')['revision']==0
    finally:app.close()


def test_semantic_plan_keeps_existing_boundaries(tmp_path):
    app,s=setup(tmp_path)
    try:
        from trendflow.studio.segment_contracts import plan_imports,SegmentPlan
        plans=plan_imports(app.manifest)
        assert [p.id for p in plans]==['ch001','ch002','ch003']
        assert plans[0].review_priority=='high'
        assert s.brief()['subtitle_rules']['timing']=='actual provider boundaries'
        with pytest.raises(ValueError):SegmentPlan(id='ch001',name='bad',order=0,duration=61,purpose='x',chapter='ch001')
    finally:app.close()


def test_unfreeze_after_missing_dependency_is_explicit_and_possible(tmp_path):
    app,s=setup(tmp_path)
    try:
        row=approve(s);signature=row['approval']['signature']
        Path(app.manifest.chapters[0].files['captions'].path).unlink()
        row=s.list()[0];assert row['state']=='approval_stale'
        row=s.review('ch001',revision=row['revision'],action='unfreeze',signature=signature,request_key=uuid4().hex)
        assert row['approval'] is None and row['state']=='awaiting_user_review'
    finally:app.close()


def test_original_dialogue_planner_routes_content_and_visual_separately(tmp_path):
    app,s=setup(tmp_path)
    try:
        def reject(sid,text):return s.review(sid,revision=s.get(sid)['revision'],action='reject',signature=digest(s.snapshot(sid)),request_key=uuid4().hex,text=text,start=1,end=3)['revision_plan']['creative_plan']
        visual=reject('ch001','字太小，请文字放大')
        content=reject('ch002','事实需要修改')
        assert visual['kind']=='visual' and not visual['requires_model']
        assert 'ch001' in visual['patches']
        assert content['kind']=='content' and content['requires_model'] and not content['patches']
    finally:app.close()


def test_professional_pass_label_is_never_original_evidence(tmp_path):
    from trendflow.studio.segment_evidence import professional
    path=tmp_path/'review.json';atomic_json(path,{'verdict':'pass'})
    ref={'path':str(path),'sha256':file_hash(path),'kind':'audiovisual-review.json','version':1,'source':'offline pass label'}
    with pytest.raises(ValueError,match='ArtifactStore'):professional(ref,'a'*64,'audiovisual_reviewer')


def test_formal_gate_requires_exact_original_proofs_and_continuity(tmp_path,monkeypatch):
    """Synthetic receipt adapter only, not a real model or media acceptance."""
    from trendflow.studio.segment_evidence import PROFESSIONAL
    app,s=setup(tmp_path)
    monkeypatch.setattr('trendflow.studio.segment_evidence.professional',lambda ref,sha,role:{'verdict':'pass'})
    monkeypatch.setattr('trendflow.studio.imports.review_coverage',lambda *a:True)
    try:
        for sid in ('ch001','ch002','ch003'):
            contract=s.continuity(sid)
            neighbours={other:s.snapshot(other)['video_sha256'] for other in (contract['previous'],contract['next']) if other}
            s.evidence(sid,0,digest(s.snapshot(sid)),reports={role:{'offline_synthetic':True} for role in PROFESSIONAL},continuity_signature=digest({'contract':contract,'neighbours':neighbours}))
            approve(s,sid)
        assert s.gate()['allowed']
        s.evidence('ch002',s.get('ch002')['revision'],digest(s.snapshot('ch002')),reports={role:{'offline_synthetic':True,'new':True} for role in PROFESSIONAL})
        assert s.get('ch002')['state']=='approval_stale'
        assert not s.gate()['allowed']
    finally:app.close()


def test_read_side_stale_detection_cannot_overwrite_newer_approval(tmp_path):
    app,s=setup(tmp_path)
    try:
        approve(s);r=s.get('ch001')
        s.stale('ch001','obsolete observation',expected_revision=r['revision']-1)
        assert s.get('ch001')['state']=='approved_frozen'
    finally:app.close()


def test_segment_api_defaults_conversion_preview_and_host_boundaries(tmp_path):
    from fastapi.testclient import TestClient
    from trendflow.workbench.api import create_app
    app=create_app(tmp_path,allow_worker=False)
    with TestClient(app) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token']
        original=c.post('/api/projects',json={'config':{'topic':'historical automatic','production_mode':'automatic'}}).json()['id']
        manual=c.post('/api/projects',json={'config':{'topic':'manual by default'}}).json()['id']
        assert c.get('/api/projects/'+original+'/segments').json()['mode']=='automatic'
        assert c.get('/api/projects/'+manual+'/segments').json()['mode']=='manual_segments'
        preview=c.get('/api/projects/'+original+'/segment-conversion-preview').json()
        assert not preview['mutated'] and preview['copy_required'] and preview['paid_calls']==0
        assert c.get('/api/projects/'+original+'/segments').json()['mode']=='automatic'
        assert c.get('/api/projects/'+manual+'/segments',headers={'Origin':'https://evil.example'}).status_code==403
        r=c.post('/api/projects/'+manual+'/segments/ch001/review',json={'revision':0,'action':'approve','signature':'a'*64,'request_key':'offline-test-key','isolated_test':True})
        assert r.status_code==422
