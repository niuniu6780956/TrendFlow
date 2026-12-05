"""Offline tests; synthetic feedback is never written to the real user library."""
import json
from pathlib import Path
import pytest
from trendflow.creative_memory import CreativeLibrary
from trendflow.creative_memory.models import Preference
from trendflow.collaboration.artifacts import file_hash

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


@pytest.fixture
def library(tmp_path):
    x=CreativeLibrary(tmp_path/'library');yield x;x.close()


def asset(lib,tmp_path,name='motion',*,kind='animation',tags=(),rights='allowed',lifecycle='active',**extra):
    p=tmp_path/(name+'.txt');p.write_text(name+' real local test file',encoding='utf8')
    return lib.import_file(p,{'kind':kind,'name':name,'description':name,'topic':'测试主题',
        'source':'explicit offline fixture','rights':rights,'license_note':'Original test input','lifecycle':lifecycle,'tags':list(tags),**extra})


def preference(**kwargs):
    return {'key':'palette','text':'偏爱青绿色','tags':['青绿'],'origin':'user_explicit','source':'explicit offline test input','confidence':1,'status':'active',**kwargs}


def test_import_deduplicates_without_promoting_rights(library,tmp_path):
    a=asset(library,tmp_path,rights='unknown',lifecycle='candidate')
    b=asset(library,tmp_path,rights='allowed',lifecycle='active')
    assert a['id']==b['id'] and b['deduplicated']
    assert b['metadata']['rights']=='unknown' and len(library.store.assets())==1


def test_versioned_files_and_rollback_preserve_old_bytes(library,tmp_path):
    a=asset(library,tmp_path);p=tmp_path/'motion.txt';p.write_text('second real input')
    b=library.import_file(p,a['metadata'],asset_id=a['id'])
    assert b['version']==2 and library.file(a['id'],1)[1].read_text()=='motion real local test file'
    back=library.rollback(a['id'],1)
    assert back['version']==3 and back['sha256']==a['sha256']
    assert library.file(a['id'],2)[1].read_text()=='second real input'


@pytest.mark.parametrize('rights,lifecycle',[('unknown','active'),('restricted','active'),('denied','active'),('allowed','candidate'),('allowed','archived')])
def test_rights_and_confirmation_gates(library,tmp_path,rights,lifecycle):
    a=asset(library,tmp_path,rights=rights,lifecycle=lifecycle)
    assert not library.search('motion',mode='keyword')
    with pytest.raises(ValueError):library.materialize(a['id'],tmp_path/'out.txt')


def test_candidate_is_not_model_pass_or_user_approval(library,tmp_path):
    with pytest.raises(ValueError,match='Unconfirmed'):
        asset(library,tmp_path,generated_by_model=True,user_confirmed=False)
    a=asset(library,tmp_path,lifecycle='candidate',generated_by_model=True)
    library.materialize(a['id'],tmp_path/'candidate.txt',production=False)
    assert not library.search('motion',mode='keyword')


def test_reuse_never_overwrites_other_project(library,tmp_path):
    a=asset(library,tmp_path);target=tmp_path/'other.txt';target.write_text('preserve other project')
    with pytest.raises(ValueError,match='Never overwrite'):library.materialize(a['id'],target)
    assert target.read_text()=='preserve other project'
    library.materialize(a['id'],tmp_path/'project/new.txt',project='new',chapter='ch2')
    assert library.stats(a['id'])['usage_count']==1


def test_tamper_is_excluded_from_search(library,tmp_path):
    a=asset(library,tmp_path);_,p=library.file(a['id']);p.write_text('tampered')
    assert not library.search('motion',mode='keyword')
    with pytest.raises(ValueError,match='integrity'):library.materialize(a['id'],tmp_path/'new.txt')


def test_old_allowed_version_cannot_bypass_current_revocation(library,tmp_path):
    a=asset(library,tmp_path);library.update(a['id'],{'rights':'denied'})
    with pytest.raises(ValueError):library.materialize(a['id'],tmp_path/'out.txt',version=1)


def test_preference_priority_and_no_ai_promotion(library):
    p=library.profile
    p.add(preference())
    with pytest.raises(ValueError,match='confirmation'):p.add(preference(origin='ai_inferred'))
    ai=p.add(preference(key='inference',origin='ai_inferred',status='candidate',confidence=.4))
    assert all(r['key']!='inference' for r in p.resolve())
    out=p.resolve(current=[{'key':'palette','text':'本片必须黑白'}],project_confirmed=[{'key':'palette','text':'项目暖色','confirmed_by_user':True}])
    assert out[0]['text']=='本片必须黑白' and out[0]['priority']==3
    p.confirm(ai['id'],source='explicit user confirmation fixture')
    assert any(r['key']=='inference' for r in p.resolve())


def test_project_scope_does_not_become_global(library):
    p=library.profile
    with pytest.raises(ValueError):p.add(preference(origin='user_project'))
    p.add(preference(origin='user_project',scope='project-A'))
    assert not p.resolve(project_id='project-B') and p.resolve(project_id='project-A')
    assert not p.resolve(scope='project-A',project_id='other-project')
    with pytest.raises(ValueError):p.add(preference(origin='user_project',scope=''))
    with pytest.raises(ValueError):p.add(preference(origin='user_project',scope=' '))


def test_edit_disable_delete_rollback_and_purge(library):
    p=library.profile;a=p.add(preference())
    p.edit(a['id'],{'text':'改为暖色'})
    assert p.resolve()[0]['text']=='改为暖色'
    p.disable(a['id']);assert not p.resolve()
    p.rollback(a['id'],1);assert p.resolve()[0]['text']=='偏爱青绿色'
    p.delete(a['id']);assert not p.list()
    p.purge(a['id'])
    with pytest.raises(ValueError):p.get(a['id'],1)


def test_preference_edit_changes_ranking_immediately(library,tmp_path):
    green=asset(library,tmp_path,'colorA',tags=['青绿']);warm=asset(library,tmp_path,'colorB',tags=['暖色'])
    pref=library.profile.add(preference())
    assert library.search('测试主题',mode='keyword',diversity=0)[0]['id']==green['id']
    library.profile.edit(pref['id'],{'tags':['暖色'],'text':'偏爱暖色'})
    assert library.search('测试主题',mode='keyword',diversity=0)[0]['id']==warm['id']


def test_usage_and_model_review_never_equal_liking(library,tmp_path):
    a=asset(library,tmp_path)
    before=library.search('motion',mode='keyword')[0]['score']
    for i in range(3):library.materialize(a['id'],tmp_path/f'{i}.txt',project='test')
    assert library.search('motion',mode='keyword')[0]['score']==before
    library.rate(a['id'],1,note='explicit negative fixture')
    assert library.search('motion',mode='keyword')[0]['score']<before


def test_different_roles_receive_bounded_different_assets(library,tmp_path):
    audio=asset(library,tmp_path,'background',kind='audio');animation=asset(library,tmp_path,'transition')
    music=library.role_context('music_director','测试主题');motion=library.role_context('animation_engineer','测试主题')
    assert [r['id'] for r in music['assets']]==[audio['id']]
    assert [r['id'] for r in motion['assets']]==[animation['id']]
    assert len(json.dumps(music).encode())<4000
    assert not library.role_context('music_director','x',limit=0)['assets']


def test_snapshot_rejects_authorization_and_preference_drift(library,tmp_path):
    a=asset(library,tmp_path);ctx=library.role_context('animation_engineer','测试主题');library.validate_context(ctx)
    library.update(a['id'],{'rights':'denied'})
    with pytest.raises(ValueError,match='authorization changed'):library.validate_context(ctx)
    ctx=library.role_context('animation_engineer','测试主题')
    library.profile.add(preference())
    with pytest.raises(ValueError,match='preferences changed'):library.validate_context(ctx)


def test_semantic_cache_reuses_existing_vector_store(library,tmp_path):
    import numpy as np
    class Backend:
        model_key='offline-explicit-fixture';identity={'evidence':'mock vectors'}
        def __init__(self):self.calls=0
        def encode_batch(self,texts):
            self.calls+=1;return np.array([[1.,0.,0.] for _ in texts],dtype=np.float32)
    library.backend=Backend();library._owned_backend=False
    asset(library,tmp_path)
    library.search('query',mode='semantic');n=library.backend.calls
    library.search('query',mode='semantic');assert library.backend.calls==n
    assert library.store.db.execute('SELECT COUNT(*) FROM creative_vectors').fetchone()[0]==1


def test_image_analysis_is_local_and_not_semantic_success(library,tmp_path):
    from PIL import Image
    path=tmp_path/'real.png';Image.new('RGB',(20,20),'red').save(path)
    a=library.import_file(path,{'kind':'visual','name':'red','source':'offline original image'})
    r=library.analyze(a['id'])['analysis']
    assert r['palette'][0]['rgb']==[255,0,0] and r['remote_requests']==0


def test_shared_artifact_limit_default_unchanged(tmp_path):
    from trendflow.collaboration import CollaborationStore
    from trendflow.collaboration.artifacts import ArtifactStore
    store=CollaborationStore(tmp_path/'artifacts')
    assert ArtifactStore(store).max_file_bytes==20_000_000
    with pytest.raises(ValueError):ArtifactStore(store,max_file_bytes=1024**3)
    store.close()


def test_feedback_boundaries_and_model_reviews_are_not_user_liking(library,tmp_path,monkeypatch):
    monkeypatch.setattr('trendflow.agents.context_builder.inspect_media',lambda *a:{'duration':10})
    p=tmp_path/'fixture.mp4';p.write_bytes(b'explicit mock video; no real media assertion')
    a=library.import_file(p,{'kind':'visual','name':'test','source':'explicit offline fixture','rights':'allowed','license_note':'test','lifecycle':'active','projects':[{'project_id':'project-A'}]})
    initial=library.quality(a)
    base={'video_asset':a['id'],'video_version':1,'source':'explicit offline feedback fixture','rating':5,'origin':'model_review'}
    library.feedback(base);assert library.quality(a)==initial
    with pytest.raises(ValueError,match='outside actual video'):
        library.feedback({**base,'intervals':[{'start':8,'end':11,'text':'invalid'}]})
    with pytest.raises(ValueError,match='project'):
        library.feedback({**base,'project_id':'invented-other-project'})
    user=library.feedback({**base,'origin':'user_explicit','rating':1,'dislikes':['遮挡']})
    assert library.quality(a)<initial and user['video_sha256']==a['sha256']
    candidate=library.feedback_experience(user['id']);assert candidate['metadata']['lifecycle']=='candidate'
    assert not library.search('遮挡',kind='experience',mode='keyword')


def test_artifact_streaming_supports_creative_files_without_changing_production_limit(tmp_path):
    from trendflow.collaboration import CollaborationStore
    from trendflow.collaboration.artifacts import ArtifactStore
    store=CollaborationStore(tmp_path/'objects');pid=store.create('offline file limit')
    p=tmp_path/'large.bin'
    with p.open('wb') as f:f.truncate(20_000_001)
    with pytest.raises(ValueError,match='bounded'):ArtifactStore(store).register(pid,p,'creative_file',slot='production',validated=True)
    a=ArtifactStore(store,max_file_bytes=32_000_000).register(pid,p,'creative_file',slot='library',validated=True)
    assert a['content_hash']==file_hash(p);store.close()


def test_runtime_validates_memory_snapshot_before_mock_model_call(library,tmp_path):
    import asyncio
    from uuid import uuid4
    from agent_helpers import make_registry,FakeProvider
    from trendflow.agents.fixtures import fixture
    from trendflow.agents.runtime import AgentRuntime
    from trendflow.gateway import AgentRouter
    from trendflow.creative_memory.integration import bind_brief
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role)
    pref=library.profile.add(preference())
    brief=next(x for x in task.input_artifacts if x.artifact_type=='brief')
    brief.data,ctx=bind_brief(library,'head_writer',brief.data,project_id='fixture')
    provider=FakeProvider(out);runtime=AgentRuntime(r,router=AgentRouter(r.gateway,bindings={role.model_alias:provider}),evidence_source='mock',creative_memory=library)
    result=asyncio.run(runtime.run(task,tmp_path/'first',allow_paid=True));assert result.status=='completed',result.error
    library.profile.edit(pref['id'],{'text':'changed by fixture'})
    again=task.model_copy(update={'task_id':uuid4().hex})
    result=asyncio.run(runtime.run(again,tmp_path/'second',allow_paid=True))
    assert result.status=='failed' and len(provider.calls)==1


def test_json_order_and_near_identical_search_dedup(library,tmp_path):
    p=tmp_path/'one.json';p.write_text('{"a":1,"b":2}')
    metadata={'kind':'experience','name':'Same reusable experience','description':'Natural motion','source':'test','lifecycle':'active'}
    a=library.import_file(p,metadata);p.write_text('{"b":2,"a":1}')
    b=library.import_file(p,metadata)
    assert a['id']==b['id'] and b['deduplicated']
    # Distinct files with identical descriptions still do not fill a context with copies.
    x=asset(library,tmp_path,'first',tags=['转场'])
    y=asset(library,tmp_path,'second',tags=['转场'])
    library.update(y['id'],{'name':x['metadata']['name'],'description':x['metadata']['description']})
    assert len(library.search('转场',kind='animation',production=True,mode='keyword'))==1


def test_artifact_collision_never_deletes_old_object(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from trendflow.collaboration import CollaborationStore
    from trendflow.collaboration.artifacts import ArtifactStore
    monkeypatch.setattr('trendflow.collaboration.artifacts.uuid4',lambda:SimpleNamespace(hex='a'*32))
    s=CollaborationStore(tmp_path/'artifacts');pid=s.create('immutable collision fixture')
    path=tmp_path/'file.txt';path.write_text('first bytes')
    a=ArtifactStore(s).register(pid,path,'text',slot='first',validated=True)
    path.write_text('new bytes')
    with pytest.raises(FileExistsError):ArtifactStore(s).register(pid,path,'text',slot='second',validated=True)
    assert ArtifactStore(s).verify(pid,a['artifact_id'])[1].read_text()=='first bytes';s.close()


def test_ai_and_project_provenance_cannot_be_relabelled_silently(library,tmp_path):
    p=library.profile.add(preference(origin='ai_inferred',status='candidate'))
    with pytest.raises(ValueError,match='explicit confirm'):
        library.profile.edit(p['id'],{'origin':'user_explicit','status':'active'})
    a=asset(library,tmp_path,lifecycle='candidate',generated_by_model=True)
    with pytest.raises(ValueError,match='erase model provenance'):
        library.update(a['id'],{'generated_by_model':False,'lifecycle':'active'})


def test_profile_seed_does_not_undo_user_edits(library):
    first=library.profile.seed([preference()])[0]
    library.profile.edit(first['id'],{'text':'已修改的偏好'})
    assert library.profile.seed([preference()])==[]
    assert library.profile.get(first['id'])['text']=='已修改的偏好'


def test_project_chapter_bridge_is_artifact_bound(library,tmp_path):
    from trendflow.studio.app import ProductionApp
    from trendflow.studio.config import ProductionConfig
    from trendflow.creative_memory.integration import bind_brief
    from agent_helpers import make_registry
    r=make_registry(tmp_path)
    app=ProductionApp(ProductionConfig(topic='章节检索测试',team='reduced',output_dir=str(tmp_path/'production')),registry=r,creative_memory=library)
    scoped=library.profile.add(preference(scope='explainer'))
    brief={'topic':'章节检索测试','audience':'test','duration_seconds':30,'genre':'explainer','preferences':[]}
    bound,snapshot=bind_brief(library,'head_writer',brief,project_id=app.pid,chapter_id='ch003')
    assert any(p.get('id')==scoped['id'] for p in snapshot['preferences'])
    aid=app.register(snapshot,'creative_snapshot','chapter/ch003/snapshot')
    bid=app.register(bound,'brief','chapter/ch003/brief',[aid])
    assert 'CREATIVE_MEMORY_SNAPSHOT:' in app.load(bid)['preferences'][0]
    assert app.artifacts.verify(app.pid,bid)[0]['parent_artifact_ids']==[aid]
    assert app.runtime.creative_memory is library
    app.close()


def test_production_settlement_keeps_candidates_and_exact_source_refs(library,tmp_path):
    from trendflow.collaboration import CollaborationStore
    from trendflow.collaboration.artifacts import ArtifactStore
    s=CollaborationStore(tmp_path/'production');pid=s.create('explicit offline registry fixture')
    path=tmp_path/'actual.js';path.write_text('export const render = t => t;')
    original=ArtifactStore(s).register(pid,path,'technical_file',slot='src/actual.js',creator_role='animation_engineer',validated=True)
    a=library.deposit_artifacts(s,pid,[original['artifact_id']],chapter_id='ch002')[0]
    assert a['metadata']['generated_by_model'] and a['metadata']['lifecycle']=='candidate'
    assert a['metadata']['rights']=='unknown'
    assert a['metadata']['projects'][0]['artifact_sha256']==original['content_hash']
    assert not library.search('render',mode='keyword')
    assert library.deposit_artifacts(s,pid,[original['artifact_id']])[0]['id']==a['id']
    assert len(library.detail(a['id'])['metadata']['projects'])==2
    s.close()


def test_import_rejects_credential_json(library,tmp_path):
    p=tmp_path/'ordinary.json';p.write_text('{"password":"explicit-fixture-only"}')
    with pytest.raises(ValueError,match='Secret-bearing'):library.import_file(p,{'kind':'style','name':'test','source':'test'})


def test_duplicate_archive_is_reversible_and_retains_file_history(library,tmp_path):
    a=asset(library,tmp_path,'test')
    # Reconstruct an old duplicate as a migration fixture; normal imports dedup it.
    clone={**a,'id':'f'*32};library.store.save_asset(clone)
    plan=library.deduplicate();assert len(plan)==1
    library.deduplicate(apply=True)
    archived=plan[0]['archive'];assert library.detail(archived)['metadata']['lifecycle']=='archived'
    assert library.file(archived,1)[1].is_file()
    assert library.rollback(archived,1)['metadata']['lifecycle']=='active'
