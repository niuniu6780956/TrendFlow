"""F.4 evidence, provenance and one-use adapters. No real remote requests."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from trendflow.creative_memory.service import CreativeLibrary
from trendflow.creative_intelligence import CreativeIntelligence
from trendflow.creative_intelligence import remote
from trendflow.creative_intelligence.strategy import choose,sequence,check_design

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


@pytest.fixture
def env(tmp_path):
    lib=CreativeLibrary(tmp_path/'creative');b=CreativeIntelligence(lib)
    p=tmp_path/'image.png';Image.new('RGB',(160,90),'navy').save(p)
    asset=lib.import_file(p,{'kind':'visual','name':'编程参考','source':'local original fixture','rights':'unknown','description':'代码讲解配色'})
    ref=b.reference({'asset_id':asset['id'],'name':'编程参考','source':'original fixture','author':'test fixture','learning_permission':'local_analysis','likes':['大字配色'],'dislikes':[]})
    yield lib,b,asset,ref
    lib.close()


def technique(b,ref,name='代码逐步揭示'):
    return b.technique({'reference_id':ref['id'],'name':name,'description':'逐步解释代码，使用大字建立焦点','scenarios':['编程 Python 代码'],'avoid':['无代码画面'],'components':['code_demo'],'start':0,'end':0,'origin':'ai_inferred'})


def test_learning_never_promotes_copy_rights(env,tmp_path):
    lib,b,a,r=env;local=b.analyze(r['id'])
    assert local['analysis']['measurements']['width']==160
    assert all(d['status']=='unknown' for d in local['analysis']['dimensions'].values())
    b.confirm(r['id'],local['version'],confirmed=True,source='isolated explicit fixture')
    assert lib.detail(a['id'])['metadata']['rights']=='unknown'
    with pytest.raises(ValueError):lib.materialize(a['id'],tmp_path/'copy.png',production=True)


def test_reference_url_no_download_and_no_credential_url(env):
    _,b,_,_=env
    r=b.reference({'url':'https://example.org/reference','name':'link','source':'author link','learning_permission':'none'})
    assert r['downloaded'] is False
    with pytest.raises(ValueError):b.analyze(r['id'])
    with pytest.raises(ValueError):b.reference({'url':'https://example.org/ref?secret=value','source':'link','learning_permission':'none'})


def test_candidate_confirm_retrieval_and_versions(env):
    lib,b,a,r=env;t=technique(b,r)
    assert not b.techniques('Python代码')
    with pytest.raises(ValueError):b.confirm(t['id'],t['version'],confirmed=False,source='not confirmed')
    yes=b.confirm(t['id'],t['version'],confirmed=True,source='isolated user confirmation')
    assert b.techniques('Python代码')[0]['id']==t['id']
    assert b.get(t['id'],1)['status']=='candidate'
    with pytest.raises(ValueError):b.confirm(t['id'],1,confirmed=True,source='stale')
    b.confirm(t['id'],yes['version'],confirmed=True,source='explicit disable',status='disabled')
    assert not b.techniques('Python代码')


def test_rights_revocation_and_source_archive_remove_recommendation(env):
    lib,b,a,r=env;t=technique(b,r);b.confirm(t['id'],1,confirmed=True,source='fixture')
    lib.update(a['id'],{'lifecycle':'archived'})
    assert not b.techniques('代码')


def test_topic_specific_retrieval_and_no_fake_growth(env):
    _,b,_,r=env;t=technique(b,r);b.confirm(t['id'],1,confirmed=True,source='fixture')
    assert b.techniques('代码编程') and not b.techniques('古代王朝战争')
    g=b.growth();assert g['quality_score'] is None and g['user_aesthetic_evidence']=='missing'
    # List pagination must not become a false lifetime statistic.
    import json
    with b.db:
        b.db.executemany('INSERT INTO intelligence_records VALUES(?,?,?,?)',[(f'count-{i}',1,'reference',json.dumps({**r,'id':f'count-{i}'})) for i in range(205)])
    assert len(b.list('reference'))==200 and b.growth()['counts']['references']==206


def test_priority_brief_not_confirmed_and_resolution_rules(env):
    lib,b,_,_=env
    lib.profile.add({'key':'font','text':'重要信息大字','source':'test','origin':'user_explicit','status':'active','polarity':'requirement'})
    p=b.context({'request':'这次大字强调核心','width':1280,'height':720,'brief':{'font':'大字'}})
    assert not any(x.get('origin')=='confirmed_project' for x in p['preferences'])
    rules=[r for r in p['rules'] if r['check']=='title_hierarchy'];assert sum(r['applied'] for r in rules)==1
    assert next(r for r in rules if r['applied'])['parameters']['recommended_title_min_px']==54


def test_component_combination_not_approved_and_strategy_differs(env):
    _,b,_,_=env
    a=b.plan({'request':'解释代码执行','topic':'Python编程知识','duration':30})
    z=b.plan({'request':'解释数据增长','topic':'数据可视化','duration':30})
    assert a['context']['strategy']['id']!=z['context']['strategy']['id']
    seq=a['context']['components'];assert seq['status']=='candidate' and seq['formal_production_requires_approval']
    shots=seq['shots'];assert shots[0]['start']==0 and shots[-1]['end']==30
    assert all(a['end']==b['start'] for a,b in zip(shots,shots[1:]))


def test_geometry_reports_unknown_motion_and_real_overlap():
    r=check_design({'source':'actual sampled geometry','elements':[{'id':'title','role':'title','box':[0,0,300,200],'font_size':30},{'id':'image','role':'image','box':[100,100,300,300]}]},1920,1080)
    assert {x['type'] for x in r['issues']}=={'overlap','title_hierarchy'}
    assert r['full_motion_validation']=='unknown'
    assert check_design({'elements':[]},1920,1080)['static_status']=='unknown'


@pytest.fixture
def routed(monkeypatch):
    monkeypatch.setattr(remote,'route',lambda k:({'model':'original','provider':'original','protocol':'gemini' if k=='reference_video' else 'chat'},{'status':'ready'}))


def test_remote_preview_zero_calls_and_changed_profile_rejected(env,routed,monkeypatch):
    lib,b,_,_=env;p=b.plan({'request':'大字解释代码','topic':'代码'})
    plan=remote.preview(b,'planning',p['id']);assert plan['max_calls']==1 and plan['media_uploads']==0
    lib.profile.add({'key':'new','text':'不要小字','source':'fixture'})
    with pytest.raises(ValueError):remote.preview(b,'planning',p['id'])


def test_remote_adapter_once_and_failure_receipt(env,routed,monkeypatch):
    _,b,_,_=env;p=b.plan({'request':'代码示例','topic':'Python'})
    plan=remote.preview(b,'planning',p['id']);calls=[]
    async def fake(*args):calls.append(1);return SimpleNamespace(text='{}',structured={},usage={'output_tokens':4})
    monkeypatch.setattr(remote,'gateway_call',fake)
    grant={'confirmed':True,'signature':plan['signature'],'max_calls':1,'media_uploads':0,'key':'x'*16}
    result=asyncio.run(remote.execute_once(b,plan,grant));assert result['status']=='failed' and result['candidate']=={} and result['usage']['output_tokens']==4
    assert asyncio.run(remote.execute_once(b,plan,grant))['id']==result['id'] and calls==[1]


def test_remote_adapter_success_is_only_candidate(env,routed,monkeypatch):
    _,b,_,_=env;p=b.plan({'request':'代码示例','topic':'Python'});plan=remote.preview(b,'planning',p['id'])
    async def fake(*args):return SimpleNamespace(text='candidate',structured={'summary':'proposal','choices':[],'preserve':['facts'],'required_authorizations':[]},usage={})
    monkeypatch.setattr(remote,'gateway_call',fake)
    result=asyncio.run(remote.execute_once(b,plan,{'confirmed':True,'signature':plan['signature'],'max_calls':1,'media_uploads':0,'key':'y'*16}))
    assert result['status']=='completed' and result['executed_changes']==0 and result['result_status']=='candidate_not_user_approved'


def test_web_contract_real_sqlite_and_no_remote_execution(tmp_path):
    from trendflow.workbench.api import create_app
    app=create_app(tmp_path,allow_worker=False)
    with TestClient(app) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token']
        assert c.get('/api/intelligence').json()['remote_execution_enabled'] is False
        r=c.post('/api/intelligence/references',json={'url':'https://example.org/work','source':'reference link','name':'link','learning_permission':'none'});assert r.status_code==200
        assert c.post('/api/intelligence/references/'+r.json()['id']+'/analyze',json={}).status_code==422
        assert c.post('/api/intelligence/execute',json={}).status_code==404


def test_technique_role_context_invalidation_and_rollback(env):
    lib,b,_,r=env;t=technique(b,r);yes=b.confirm(t['id'],1,confirmed=True,source='isolated confirmation')
    ctx=lib.role_context('animation_engineer','代码',limit=0)
    assert ctx['techniques'][0]['id']==t['id'];lib.validate_context(ctx)
    back=b.rollback(t['id'],1,yes['version']);assert back['status']=='candidate'
    with pytest.raises(ValueError):lib.validate_context(ctx)


def test_memory_comparison_is_real_selection_not_quality_claim(env):
    _,b,_,r=env;t=technique(b,r);b.confirm(t['id'],1,confirmed=True,source='fixture')
    before=b.plan({'request':'编程代码大字','topic':'Python代码','memory_enabled':False})
    after=b.plan({'request':'编程代码大字','topic':'Python代码','memory_enabled':True})
    c=b.compare(before['id'],after['id'])
    assert c['before']['techniques']==[] and c['after']['techniques']==[t['id']]
    assert c['quality_improvement']=='not_inferred'


def test_issue_requires_actual_version_and_fact_revision_cannot_be_visual(env):
    _,b,_,_=env
    snap={'project_id':'p','video_sha256':'a'*64,'version':1,'duration':5,'files':{},'documents':{'src/data.js':{'chapters':[{'id':'ch001','duration':5,'scenes':[{'id':'s1','component':'dynamic_title','start':0,'end':5,'params':{'text':'fact'}}]}]}}}
    issue=b.issue({'category':'fact','description':'unverified claim','start':1,'end':2,'evidence':{'source':'actual text'}},snap)
    p=b.revision(issue['id'],'大字',snap);assert p['proposal']['requires_model'] and p['proposal']['patches']=={}
    with pytest.raises(ValueError):b.revision(issue['id'],'大字',{**snap,'project_id':'other'})
    with pytest.raises(ValueError):b.issue({'category':'technical','description':'bad','start':1,'end':9,'evidence':'test'},snap)


def test_remote_video_preview_full_media_and_no_upload(env,routed,monkeypatch):
    lib,b,a,r=env
    # Isolated contract fixture; real MP4 inspection is covered by the opt-in browser acceptance.
    path=lib.store.root/'contract-only.mp4';path.write_bytes(b'not-real-media-not-uploaded')
    from trendflow.collaboration.artifacts import file_hash
    ref={**r,'analysis':{'measurements':{'duration':4}}}
    ref=b.save('reference',ref,rid=r['id'],expected=r['version'])
    original=b.source
    monkeypatch.setattr(b,'source',lambda record:({**a,'bytes':path.stat().st_size,'sha256':file_hash(path)},path))
    p=remote.preview(b,'reference_video',ref['id']);assert p['media']['mode']=='complete_video_not_frames' and p['media_uploads']==1
    async def fake(plan,path):
        return SimpleNamespace(text='{}',structured={'dimensions':{k:{'observation':'candidate','evidence':[{'start':0,'end':6,'description':'invalid interval'}]} for k in remote.DIMENSIONS}},usage={})
    monkeypatch.setattr(remote,'gateway_call',fake)
    result=asyncio.run(remote.execute_once(b,p,{'confirmed':True,'signature':p['signature'],'max_calls':1,'media_uploads':1,'key':'z'*16}))
    assert result['status']=='failed' and 'candidate' in result


def test_edit_cannot_change_bound_asset_or_rights_and_requires_reconfirm(env):
    _,b,_,r=env;t=technique(b,r);confirmed=b.confirm(t['id'],1,confirmed=True,source='fixture')
    with pytest.raises(ValueError):b.edit(r['id'],r['version'],{'rights':'allowed'})
    edited=b.edit(t['id'],confirmed['version'],{'description':'新的代码技巧观察'})
    assert edited['status']=='candidate' and not b.techniques('代码')
    assert b.get(t['id'],confirmed['version'])['status']=='confirmed'


def test_user_dislike_not_automatically_a_prohibition_and_link_ids_allowed(env):
    _,b,_,_=env
    from trendflow.creative_intelligence.strategy import rules
    r=rules([{'text':'不喜欢普通PPT画面','polarity':'dislike','origin':'user_explicit','status':'active'}])[0]
    assert r['category']=='general_preference' and r['enforcement']=='advisory'
    ref=b.reference({'url':'https://www.youtube.com/watch?v=publicVideo','source':'public metadata only','learning_permission':'none'})
    assert not ref['downloaded']


def test_model_plan_source_drift_stops_before_call(env,routed,tmp_path):
    _,b,_,_=env
    from trendflow.collaboration.artifacts import file_hash
    f=tmp_path/'source.js';f.write_text('original',encoding='utf8')
    p=b.plan({'request':'清晰解释代码'},snapshot={'files':{'src/source.js':{'path':str(f),'sha256':file_hash(f)}}})
    remote.preview(b,'planning',p['id'])
    f.write_text('changed',encoding='utf8')
    with pytest.raises(ValueError):remote.preview(b,'planning',p['id'])


def test_frozen_quality_report_import_is_separate_from_aesthetic_success(env):
    _,b,_,_=env
    snap={'project_id':'p','video_sha256':'a'*64,'version':1,'duration':5,'files':{'qa/global-qa/technical-review.json':{'sha256':'b'*64}},'documents':{'qa/global-qa/technical-review.json':{'passed':False,'checks':{'caption_bounds':False}}}}
    result=b.inspect_quality(snap);assert result['technical_status']=='failed' and len(result['issues'])==1
    assert result['aesthetic_status']=='not_inferred_from_technical_QA'
    assert b.inspect_quality(snap)['issues'][0]['id']==result['issues'][0]['id']
