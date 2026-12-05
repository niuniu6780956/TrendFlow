"""Offline chapter/import contracts; media acceptance is separate and real."""
import asyncio
import json
from pathlib import Path
import pytest
from trendflow.studio.config import ProductionConfig
from trendflow.studio.chapters import ChapterProductionApp,ChapterInput
from trendflow.studio.imports import ImportedFile,remaining_stages,review_coverage
from trendflow.studio.patches import validate_visual_patch
from trendflow.collaboration.artifacts import file_hash
from trendflow.collaboration.store import digest
from trendflow.gateway.config import atomic_json

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


def scene():return {'id':'S01','start':0,'end':10,'text':'fixture','component':'dynamic_title','params':{}}
def setup(tmp_path):
    manifest=tmp_path/'imports.json';atomic_json(manifest,{'source':'explicit offline fixture','fixture':True,'chapters':[{'id':'ch001','title':'test','duration':10,'files':{},'scenes':[scene()]}]})
    return ProductionConfig(topic='test',duration=10,entry_stage='voice',import_manifest=str(manifest),output_dir=str(tmp_path/'project'),team='reduced')


def test_new_defaults_keep_legacy_config_hash():
    c=ProductionConfig(topic='old');old=c.model_dump();old.pop('entry_stage');old.pop('import_manifest')
    assert c.signature==digest(old)


def test_real_file_hash_and_provenance_are_required(tmp_path):
    p=tmp_path/'source.txt';p.write_text('real input')
    r=ImportedFile(path=str(p),sha256=file_hash(p),kind='research',version=1,source='offline fixture')
    assert r.verify()==p.resolve()
    p.write_text('changed')
    with pytest.raises(ValueError,match='changed'):r.verify()
    with pytest.raises(ValueError,match='Complete original'):
        ImportedFile(path=str(p),sha256=file_hash(p),kind='research',version=1,source='fixture',registry='missing')


def test_pass_label_alone_cannot_bypass_review(tmp_path):
    p=tmp_path/'report.json';atomic_json(p,{'verdict':'pass','claims':[{'claim_id':'F1','verdict':'source_claim','source_ids':['E1'],'quote':'actual excerpt','reason':'fixture','corrected_statement':''}],'issues':[],'limitations':[]})
    r=ImportedFile(path=str(p),sha256=file_hash(p),kind='content-review.json',version=1,source='user-provided fixture',review_status='pass')
    assert not review_coverage(r,['a'*64])


def test_missing_imports_do_not_dispatch_paid_or_render_tasks(tmp_path,monkeypatch):
    config=setup(tmp_path);app=ChapterProductionApp(config)
    async def forbidden(*args):raise AssertionError('Missing inputs cannot render')
    monkeypatch.setattr(app,'execute_chapter',forbidden)
    result=asyncio.run(app.run())
    assert result['status']=='blocked_missing_inputs' and result['external_calls']==0 and 'voice' in result['remaining']['ch001']
    app.close()


def test_timeline_boundaries_are_not_relaxed(tmp_path):
    c=setup(tmp_path);app=ChapterProductionApp(c);ch=app.manifest.chapters[0]
    ch.scenes[0]['end']=0
    with pytest.raises(ValueError,match='positive'):app.chapter_plan(ch)
    app.close()


@pytest.mark.parametrize('patch',[{'params':{'text':'unreviewed rewrite'}},{'params':{'values':[99]}},{'params':{'position':{'x':float('nan')}}},{'params':{'easing':'eval(anything)'}},{'params':{'colors':['red','#ffffff']}}])
def test_visual_patch_cannot_change_content_or_execute_code(patch):
    ch=ChapterInput(id='ch001',title='fixture',duration=10,files={},scenes=[scene()])
    with pytest.raises(ValueError):validate_visual_patch(ch,{'reason':'test','scenes':{'S01':patch}})


def test_valid_visual_patch_preserves_story_and_voice():
    ch=ChapterInput(id='ch001',title='fixture',duration=10,files={},scenes=[scene()])
    validate_visual_patch(ch,{'reason':'explicit fixture patch','scenes':{'S01':{'params':{'position':{'x':20,'y':-20},'easing':'sine'}}}})
    assert ch.scenes[0]['text']=='fixture' and ch.duration==10


def test_cached_file_tamper_is_not_a_cache_hit(tmp_path):
    app=ChapterProductionApp(setup(tmp_path));ch=app.manifest.chapters[0];p=tmp_path/'cached';p.mkdir();f=p/'out.mp4';f.write_bytes(b'local explicit fixture')
    key=app.key(ch);body=app.body();body['chapter_engine']['chapters']['ch001']={'key':key,'status':'completed','workspace':str(p),'files':{'out.mp4':file_hash(f)}};app.store.put(app.pid,body)
    assert app.cached(ch,key)
    f.write_bytes(b'tampered')
    with pytest.raises(ValueError,match='changed'):app.cached(ch,key)
    app.close()


def test_manifest_changes_block_resume(tmp_path):
    config=setup(tmp_path);app=ChapterProductionApp(config);app.close()
    data=json.loads(Path(config.import_manifest).read_text());data['source']='new source';atomic_json(config.import_manifest,data)
    with pytest.raises(ValueError,match='manifest changed'):ChapterProductionApp(config,resume=True)


def test_component_catalog_is_candidate_not_user_approval():
    from trendflow.studio.components import catalog,COMPONENTS
    c=catalog();assert len(COMPONENTS)>=13 and all(x['status']=='candidate' for x in c['components'])


def test_empty_asset_match_creates_zero_budget_gap():
    from trendflow.studio.matching import match_shots
    class Library:
        def search(self,*args,**kwargs):return []
    result=match_shots(Library(),{'id':'ch001','title':'x','scenes':[scene()]},project_id='test')
    assert result['gaps'][0]['external_budget']==0 and result['gaps'][0]['external_requests']==0
    assert result['matches'][0]['selected'] is None


def test_import_unknown_schema_version_is_rejected(tmp_path):
    from trendflow.studio.chapters import ImportManifest
    with pytest.raises(ValueError):ImportManifest(version=100,source='fixture',chapters=[{'id':'ch001','title':'x','duration':10,'files':{}}])


def test_revision_is_bounded_and_noop_does_not_consume_round(tmp_path):
    app=ChapterProductionApp(setup(tmp_path))
    caps=tmp_path/'captions.json';atomic_json(caps,{'captions':[]})
    app.manifest.chapters[0].files['captions']=ImportedFile(path=str(caps),sha256=file_hash(caps),kind='captions',version=1,source='offline fixture')
    def patch(x):return {'reason':'offline engineering fixture','scenes':{'S01':{'params':{'position':{'x':x}}}}}
    app.revise('ch001',patch(1));app.revise('ch001',patch(1))
    assert len(app.state()['revision_history'])==1
    app.revise('ch001',patch(2))
    with pytest.raises(ValueError,match='limit'):app.revise('ch001',patch(3))
    assert len(app.state()['revision_history'])==2
    app.close()


def test_invalid_patch_never_persists(tmp_path):
    app=ChapterProductionApp(setup(tmp_path))
    with pytest.raises(ValueError):app.revise('ch001',{'reason':'bad','scenes':{'S01':{'params':{'text':'rewrite'}}}})
    assert app.state()['revisions']=={}
    app.close()


def test_unknown_entry_and_manifest_disagreement_block(tmp_path):
    from trendflow.studio.chapters import ImportManifest
    with pytest.raises(ValueError):ImportManifest(source='fixture',entry_stage='ignore_review',chapters=[{'id':'ch001','title':'x','duration':10,'files':{}}])
    app=ChapterProductionApp(setup(tmp_path));app.manifest.entry_stage='script'
    with pytest.raises(ValueError,match='disagree'):app.verify_inputs()
    app.close()


def test_source_bundle_cannot_escape_allowed_directories(tmp_path):
    app=ChapterProductionApp(setup(tmp_path));p=tmp_path/'file.html';p.write_text('fixture')
    app.manifest.chapters[0].source_files={'../secret.html':ImportedFile(path=str(p),sha256=file_hash(p),kind='source',version=1,source='fixture')}
    with pytest.raises(ValueError,match='path denied'):app.verify_inputs()
    app.close()


def test_component_approval_must_bind_source_and_safety_report(tmp_path):
    app=ChapterProductionApp(setup(tmp_path));target=__import__('trendflow.studio.components',fromlist=['catalog']).catalog()['source_sha256']
    proof=tmp_path/'safety.json';atomic_json(proof,{'passed':True,'source_sha256':target})
    approval=tmp_path/'approval.json';atomic_json(approval,{'confirmed_by_user':True,'source':'EXPLICIT SYNTHETIC TEST ONLY','target_hash':target,
        'safety_report':{'path':str(proof),'sha256':file_hash(proof),'kind':'safety','version':1,'source':'offline fixture'}})
    app.manifest.component_approval=ImportedFile(path=str(approval),sha256=file_hash(approval),kind='approval',version=1,source='offline synthetic fixture')
    assert app.component_approval_valid(app.manifest.chapters[0])
    proof.write_text('{}')
    with pytest.raises(ValueError,match='changed'):app.component_approval_valid(app.manifest.chapters[0])
    app.close()


def test_feedback_scope_is_checked_before_any_write():
    from trendflow.creative_memory.feedback_text import submit_text
    class Library:
        def file(self,*args):raise AssertionError('Invalid scope must not reach storage')
    with pytest.raises(ValueError,match='actual project'):submit_text(Library(),'id','字体太小',source='synthetic fixture',scope='project')


def test_feedback_maps_exact_global_video_to_chapter_and_source(tmp_path):
    from trendflow.studio.review_mapping import locate
    video=tmp_path/'actual-bytes.mp4';video.write_bytes(b'Offline mapping bytes, not a media validation')
    workspace=tmp_path/'ch';(workspace/'src').mkdir(parents=True)
    data=workspace/'src/data.js';data.write_text('export default '+json.dumps({'chapters':[{'id':'ch001','scenes':[scene()]}]})+';')
    atomic_json(tmp_path/'status.local.json',{'delivery':{'video_sha256':file_hash(video),'video_path':str(video),'duration':10},
        'chapters':{'ch001':{'offset':0,'duration':10,'version':2,'workspace':str(workspace),'files':{'src\\data.js':file_hash(data),'out/final.mp4':file_hash(video)}}}})
    result=locate(tmp_path,file_hash(video),1,2)
    assert result[0]['shots']==['S01'] and result[0]['chapter_version']==2 and result[0]['source_hashes']
    with pytest.raises(ValueError):locate(tmp_path,'0'*64,1,2)


def test_natural_feedback_requires_confirmation_for_long_term(tmp_path,monkeypatch):
    from trendflow.creative_memory import CreativeLibrary
    from trendflow.creative_memory.feedback_text import submit_text
    monkeypatch.setattr('trendflow.agents.context_builder.inspect_media',lambda *a,**k:{'duration':10})
    library=CreativeLibrary(tmp_path/'library');p=tmp_path/'synthetic.mp4';p.write_bytes(b'unit fixture; never real media evidence')
    a=library.import_file(p,{'kind':'visual','name':'synthetic video','source':'offline fixture','rights':'allowed','license_note':'synthetic test','lifecycle':'candidate'})
    inferred=submit_text(library,a['id'],'我喜欢这种配色',source='synthetic test, not actual user feedback',scope='global')
    assert inferred['memory']['status']=='candidate' and inferred['memory']['origin']=='ai_inferred'
    explicit=submit_text(library,a['id'],'这个转场以后不要再用',source='synthetic test confirmation',scope='global',confirmed=True)
    assert explicit['memory']['status']=='active' and explicit['memory']['polarity']=='dislike'
    current=submit_text(library,a['id'],'字体太小',source='synthetic current-only fixture')
    assert current['memory'] is None and current['feedback']['rating'] is None
    library.close()


def test_unlicensed_asset_cannot_be_selected_even_in_fixture():
    from trendflow.studio.matching import match_shots
    class Library:
        def search(self,*args,**kwargs):return [{'id':'x','metadata':{'rights':'unknown','lifecycle':'active'}}]
    result=match_shots(Library(),{'id':'ch001','title':'test','scenes':[scene()]},project_id='test',fixture=True)
    assert result['matches'][0]['selected'] is None and result['gaps']


def test_scoped_source_revision_is_hash_bound_and_changes_only_local_key(tmp_path):
    from trendflow.studio.source_revision import source_files
    app=ChapterProductionApp(setup(tmp_path));ch=app.manifest.chapters[0]
    f=tmp_path/'motion.js';f.write_text('window.render=t=>t;')
    ref={'path':str(f),'sha256':file_hash(f),'kind':'source','version':1,'source':'offline original source fixture'}
    key=app.key(ch);body=app.body();body['chapter_engine']['revisions'][ch.id]={'source_files':{'src/motion.js':ref}};app.store.put(app.pid,body)
    assert source_files(app,ch)['src/motion.js'].sha256==ref['sha256'] and app.key(ch)!=key
    with pytest.raises(ValueError,match='escapes'):source_files(app,ch,{'source_files':{'../tools/evil.js':ref}})
    f.write_text('changed')
    with pytest.raises(ValueError,match='changed'):source_files(app,ch)
    app.close()


def test_vendor_runner_preserves_previous_receipt_and_propagates_child_failure(tmp_path,monkeypatch):
    from tools import run_vendor_tests as runner
    old=tmp_path/'process.json';old.write_text('{"historical":true}')
    old_hash=file_hash(old);(tmp_path/'suite.log').write_text('historical evidence')
    monkeypatch.setattr('sys.argv',['runner','--output',str(tmp_path)])
    monkeypatch.setattr(runner,'environment',lambda:({'node':'offline-fake'},{}))
    class Process:
        def wait(self,**kwargs):return 1
    monkeypatch.setattr(runner.subprocess,'Popen',lambda *a,**k:Process())
    with pytest.raises(SystemExit) as error:runner.main()
    assert error.value.code==1 and (tmp_path/'history'/old_hash/'process.json').read_text()=='{"historical":true}'
