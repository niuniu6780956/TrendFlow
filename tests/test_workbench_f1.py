"""Offline local API/security tests. Browser/media acceptance is separate."""
import json
import os
from pathlib import Path
import pytest
pytest.importorskip('fastapi')
from fastapi.testclient import TestClient
from trendflow.workbench.api import create_app
from trendflow.workbench.security import bounded_path
from trendflow.gateway.config import atomic_json

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])

@pytest.fixture
def client(tmp_path):
    (tmp_path/'reports').mkdir();(tmp_path/'examples').mkdir()
    app=create_app(tmp_path,allow_worker=False)
    with TestClient(app) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token'];yield c,tmp_path,app

def body(**values):return {'config':{'topic':'offline fixture',**values}}

def test_local_session_does_not_expose_credentials(client):
    c,root,app=client;v=c.get('/api/session').json()
    assert v['paid_execution'] is False and not v['media_upload_to_models'] and len(v['token'])>20
    public=json.dumps(c.get('/api/agents').json()).lower()
    assert all(field not in public for field in ('"api_key":','"password":','"credential_ref":'))
    assert len(c.get('/api/agents').json())==24

@pytest.mark.parametrize('headers',[{'Origin':'https://evil.example'},{'Host':'evil.example'},{'Sec-Fetch-Site':'cross-site'}])
def test_rebinding_and_cross_site_requests_rejected(client,headers):
    c,_,_=client;assert c.get('/api/projects',headers=headers).status_code==403

def test_mutation_requires_current_session_token(client):
    c,_,_=client;c.headers.pop('X-Studio-Token')
    assert c.post('/api/projects',json=body()).status_code==403

def test_preview_is_offline_and_no_project_is_created(client):
    c,_,_=client;r=c.post('/api/preview',json=body());assert r.status_code==200
    assert not r.json()['executable'] and r.json()['execution_agent_limit']==0
    assert c.get('/api/projects').json()==[]

def test_project_saved_but_paid_start_refused(client):
    c,_,_=client;r=c.post('/api/projects',json=body()).json()
    assert c.get('/api/projects/'+r['id']).json()['status']=='planned'
    assert c.post('/api/projects/'+r['id']+'/execute',json={'preview_signature':r['preview']['signature'],'idempotency_key':'offline-unique-request'}).status_code==409

def test_external_file_and_symlink_denied(tmp_path):
    inside=tmp_path/'approved';inside.mkdir();outside=tmp_path/'outside.txt';outside.write_text('not a real credential')
    with pytest.raises(ValueError):bounded_path(outside,[inside])
    if os.name=='nt':
        import subprocess
        # A junction into another fixture directory; no privilege changes.
        target=tmp_path/'external';target.mkdir();(target/'file.txt').write_text('fixture')
        subprocess.run(['cmd','/c','mklink','/J',str(inside/'escape'),str(target)],capture_output=True,check=True)
    else:
        target=tmp_path/'external';target.mkdir();(target/'file.txt').write_text('fixture');(inside/'escape').symlink_to(target,target_is_directory=True)
    with pytest.raises(ValueError,match='Reparse'):bounded_path(inside/'escape/file.txt',[inside])

def test_unknown_file_handle_and_traversal_denied(client):
    c,_,_=client;assert c.get('/api/files/nonexistent').status_code==404
    assert c.get('/api/files/..%2F..%2Fconfig').status_code in (404,422)

def test_range_response_and_text_not_executed(client):
    c,root,app=client;p=root/'reports/video.mp4';p.write_bytes(bytes(range(256))*8)
    import sqlite3
    from trendflow.workbench.catalog import Catalog
    con=sqlite3.connect(app.state.data_root/'studio.sqlite3');url=Catalog(root,con).file_handle(p);con.close()
    r=c.get(url,headers={'Range':'bytes=10-19'});assert r.status_code==206 and r.content==bytes(range(10,20))
    assert r.headers['content-range']=='bytes 10-19/2048'
    assert c.get(url,headers={'Range':'bytes=99999-'}).status_code==416
    assert c.get(url,headers={'Range':'bytes=1-2,4-5'}).status_code==416
    assert c.head(url).content==b''

def test_untrusted_manifest_outside_storage_cannot_be_previewed(client):
    c,root,app=client;p=root/'examples/manifest.json'
    atomic_json(p,{'source':'fixture','fixture':True,'entry_stage':'voice','chapters':[{'id':'ch001','title':'test','duration':10,'files':{'voice':{'path':str(root/'config/no.key'),'sha256':'0'*64,'version':1,'kind':'audio','source':'offline fixture'}}}]})
    assert c.post('/api/preview',json=body(duration=10,entry_stage='voice',import_manifest=str(p))).status_code==422

def test_preferences_confirmation_edit_disable_rollback(client):
    c,_,_=client;r=c.post('/api/preferences',json={'text':'synthetic test preference','confirmed':False}).json()
    assert r['status']=='candidate' and r['origin']=='ai_inferred'
    confirmed=c.post('/api/preferences/'+r['id'],json={'action':'confirm'}).json();assert confirmed['status']=='active'
    assert c.post('/api/preferences/'+r['id'],json={'action':'disable'}).json()['status']=='disabled'
    assert c.post('/api/preferences/'+r['id'],json={'action':'rollback','version':1}).json()['status']=='candidate'
    assert c.post('/api/preferences/'+r['id'],json={'action':'delete'}).status_code==200
    assert c.get('/api/preferences').json()==[]

def test_import_unknown_asset_cannot_be_approved(client):
    c,_,_=client;r=c.post('/api/import-asset',files={'file':('fixture.txt',b'Local synthetic test data','text/plain')},data={'metadata':json.dumps({'kind':'visual','name':'fixture','source':'unit test','rights':'unknown'})})
    assert r.status_code==200;aid=r.json()['id']
    assert c.post('/api/assets/'+aid,json={'action':'approve','patch':{'confirmed':True}}).status_code==409
    assert c.get('/api/assets').json()[0]['metadata']['lifecycle']=='candidate'

@pytest.mark.parametrize('filename',['malware.exe','credentials.key','script.bat'])
def test_executable_uploads_denied(client,filename):
    c,_,_=client;r=c.post('/api/import-asset',files={'file':(filename,b'test')},data={'metadata':'{}'});assert r.status_code==422

def test_settings_cannot_change_model_or_raise_budget(client):
    c,_,_=client;assert c.post('/api/settings',json={'model':'other'}).status_code==422
    assert c.post('/api/settings',json={'default_budget':1}).status_code==409
    assert c.post('/api/settings',json={'default_budget':0,'max_concurrency':1,'output_directory':'reports/studio'}).status_code==200

def test_duplicate_start_is_durable_and_changed_scope_is_refused(client,monkeypatch):
    c,root,app=client;manifest=root/'examples/manifest.json'
    atomic_json(manifest,{'source':'offline fixture, no media claims','fixture':True,'entry_stage':'voice','chapters':[{'id':'ch001','title':'fixture','duration':10,'files':{}}]})
    # Enable only a fake process boundary. The worker is NEVER executed here.
    app=create_app(root,allow_worker=True)
    import trendflow.workbench.api as module
    calls=[]
    class Process:pid=os.getpid()
    monkeypatch.setattr(module.subprocess,'Popen',lambda *a,**k:(calls.append(a) or Process()))
    # Lifecycle isolation only. F.2 separately verifies real incomplete-input rejection.
    monkeypatch.setattr('trendflow.workbench.preflight.check',lambda *a,**k:{'executable':True,'issues':[],'signature':'isolated-lifecycle-only','assets':[]})
    monkeypatch.setattr('trendflow.workbench.jobs.alive',lambda job:True)
    with TestClient(app) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token']
        project=c.post('/api/projects',json=body(duration=10,entry_stage='voice',import_manifest=str(manifest))).json();pid=project['id']
        req={'preview_signature':project['preview']['signature'],'idempotency_key':'same-offline-test-request'}
        a=c.post('/api/projects/'+pid+'/execute',json=req);assert a.status_code==200
        b=c.post('/api/projects/'+pid+'/execute',json=req);assert b.json()['deduplicated'] and len(calls)==1
        assert c.post('/api/projects/'+pid+'/execute',json={**req,'operation':'resume'}).status_code==409
        assert c.post('/api/projects/'+pid+'/execute',json={**req,'idempotency_key':'different-offline-key'}).status_code==409
        manifest.write_text('{}')
        assert c.post('/api/projects/'+pid+'/execute',json={**req,'idempotency_key':'new-request-after-input-drift'}).status_code==422

def test_source_files_are_served_as_text_not_active_html(client):
    c,root,app=client;p=root/'reports/untrusted.html';p.write_text('<script>alert(1)</script>')
    import sqlite3
    from trendflow.workbench.catalog import Catalog
    con=sqlite3.connect(app.state.data_root/'studio.sqlite3');url=Catalog(root,con).file_handle(p);con.close()
    r=c.get(url);assert r.headers['content-type'].startswith('text/plain') and r.headers['x-content-type-options']=='nosniff'
    assert "frame-ancestors 'none'" in r.headers['content-security-policy']

def test_validation_errors_do_not_echo_submitted_private_values(client):
    c,_,_=client;r=c.post('/api/projects',json={'config':{},'private_unknown_field':'synthetic-value-not-a-real-secret'})
    assert r.status_code==422 and 'synthetic-value' not in r.text

def test_project_shortlist_rechecks_license_and_preference_scope(client):
    c,root,app=client;p=c.post('/api/projects',json=body()).json()['id']
    assert c.post('/api/preferences',json={'text':'project only','scope':'missing-project','confirmed':True}).status_code==422
    pref=c.post('/api/preferences',json={'text':'project only','scope':p,'confirmed':True}).json();assert pref['origin']=='user_project' and pref['scope']==p
    r=c.post('/api/import-asset',files={'file':('fixture.txt',b'isolated fixture only')},data={'metadata':json.dumps({'kind':'visual','name':'fixture','source':'test','rights':'allowed','license_note':'original synthetic fixture'})}).json()
    assert c.post('/api/projects/'+p+'/assets',json={'asset_id':r['id'],'version':1}).status_code==409
    assert c.post('/api/assets/'+r['id'],json={'action':'approve','patch':{'confirmed':True}}).status_code==200
    version=c.get('/api/assets/'+r['id']).json()['version']
    assert c.post('/api/projects/'+p+'/assets',json={'asset_id':r['id'],'version':version}).json()['item']['status']=='shortlisted_not_applied'

def test_engine_and_web_project_ids_resolve_same_scoped_preferences(tmp_path):
    from trendflow.workbench.worker import ProjectCreativeLibrary
    lib=ProjectCreativeLibrary(tmp_path/'creative');p=tmp_path/'fixture.txt';p.write_text('synthetic palette asset')
    a=lib.import_file(p,{'kind':'style','name':'palette','source':'test','rights':'allowed','license_note':'synthetic fixture','lifecycle':'active','tags':['blue']})
    lib.profile.add({'key':'palette','text':'blue project preference','tags':['blue'],'scope':'web-project','origin':'user_project','source':'explicit synthetic fixture','confidence':1,'status':'active'})
    lib.engine_pid='engine-project';lib.web_pid='web-project'
    assert lib.search('palette',mode='keyword',project_id='engine-project')[0]['preference_score']==.08
    assert lib.search('palette',mode='keyword',project_id='another-project')[0]['preference_score']==0
    lib.close()

def test_explicit_natural_preference_changes_next_retrieval_immediately(client):
    c,root,app=client
    from trendflow.creative_memory import CreativeLibrary
    lib=CreativeLibrary(root/'data/creative')
    for tag in ('blue','orange'):
        f=root/'reports'/(tag+'.txt');f.write_text('synthetic '+tag)
        lib.import_file(f,{'kind':'style','name':'palette','source':'offline fixture','rights':'allowed','license_note':'synthetic fixture','lifecycle':'active','tags':[tag]})
    lib.close()
    r=c.post('/api/preferences',json={'text':'prefer blue','confirmed':True,'polarity':'like'}).json();assert r['tags']==['blue']
    rows=c.get('/api/assets?q=palette&kind=style').json();assert rows[0]['metadata']['tags']==['blue']
    c.post('/api/preferences/'+r['id'],json={'action':'edit','patch':{'text':'prefer orange'}})
    rows=c.get('/api/assets?q=palette&kind=style').json();assert rows[0]['metadata']['tags']==['orange']

def test_catalog_never_reads_outside_chapter_metadata(client):
    c,root,app=client;project=root/'reports/production/forged';project.mkdir(parents=True)
    outside=root/'private';(outside/'narration').mkdir(parents=True)
    atomic_json(outside/'narration/captions.json',{'captions':[{'text':'synthetic private data, never return'}]})
    atomic_json(project/'status.local.json',{'status':'completed','delivery':{'workspace':str(outside)}})
    rows=c.get('/api/projects').json();pid=next(r['id'] for r in rows if r['title']=='forged')
    result=c.get('/api/projects/'+pid);assert result.status_code==422 and 'synthetic private data' not in result.text
