"""Isolated failure/concurrency regression. No paid/model/media-upload calls."""
import concurrent.futures
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import pytest
pytest.importorskip('fastapi')
from fastapi.testclient import TestClient
from trendflow.workbench.api import create_app
from trendflow.workbench.catalog import Catalog
from trendflow.workbench.jobs import connect,transition,load,alive,recover,identity
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])

@pytest.fixture
def env(tmp_path):
    app=create_app(tmp_path,allow_worker=False)
    with TestClient(app) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token'];yield tmp_path,app,c


def reserve(path,jid='job'):
    db=connect(path);db.execute('CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,project TEXT,request_key TEXT UNIQUE,body TEXT)')
    job={'id':jid,'status':'reserved','reserved_at':time.time(),'request_path':str(Path(path).parent/'jobs'/jid/'request.local.json')}
    db.execute('INSERT INTO jobs VALUES(?,?,?,?)',(jid,'fixture',jid,json.dumps(job)));db.commit();db.close();return job


@pytest.mark.parametrize('terminal',['completed','failed','blocked','interrupted'])
def test_terminal_cannot_be_overwritten_by_stale_launcher(tmp_path,terminal):
    p=tmp_path/'jobs.sqlite3';reserve(p);db=connect(p)
    assert transition(db,'job',terminal,reason='first receipt')['status']==terminal
    assert transition(db,'job','running',pid=99999)['status']==terminal
    assert transition(db,'job','failed',reason='stale error')['reason']=='first receipt';db.close()


def test_real_sqlite_concurrent_cas_preserves_one_terminal(tmp_path):
    p=tmp_path/'jobs.sqlite3';reserve(p)
    def write(i):
        db=connect(p)
        try:return transition(db,'job','completed' if i%3==0 else 'running',writer=i)['status']
        finally:db.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:list(pool.map(write,range(64)))
    db=connect(p);assert load(db,'job')['status']=='completed';db.close()


@pytest.mark.parametrize('damage',['bad_json','bad_config','missing_config'])
def test_real_worker_initialization_failure_leaves_terminal_receipt(tmp_path,damage):
    data=tmp_path/'data';data.mkdir();jid='worker-'+damage;p=data/'studio.sqlite3';reserve(p,jid)
    folder=data/'jobs'/jid;folder.mkdir(parents=True);request=folder/'request.local.json'
    cfg=folder/'config.local.json'
    if damage=='bad_json':request.write_text('{')
    else:
        atomic_json(request,{'config':str(cfg),'creative':None})
        if damage=='bad_config':atomic_json(cfg,{'not_a_valid_production_config':True})
    result=subprocess.run([sys.executable,'-m','trendflow.workbench.worker',str(request)],capture_output=True,timeout=30)
    db=connect(p);job=load(db,jid);assert job['status']=='failed' and job['error_code'] and job['reason'];assert job['model_calls']==0
    assert transition(db,jid,'running')['status']=='failed';db.close()


def test_pid_reuse_or_wrong_task_never_counts_as_worker(tmp_path):
    p=tmp_path/'jobs.sqlite3';job=reserve(p);job.update(identity(os.getpid(),tmp_path/'request.local.json'),status='running')
    assert not alive(job)  # pytest is alive but is not this worker command/task.
    db=connect(p);db.execute('UPDATE jobs SET body=?',(json.dumps(job),));db.commit()
    assert recover(db,job)['status']=='interrupted';db.close()


def test_empty_manifest_is_not_executable_and_has_precise_missing(env):
    root,app,c=env;m=root/'reports/inputs.json';m.parent.mkdir(exist_ok=True)
    atomic_json(m,{'fixture':True,'source':'offline incomplete fixture','entry_stage':'voice','chapters':[{'id':'ch001','title':'fixture','duration':10,'files':{}}]})
    r=c.post('/api/preview',json={'config':{'topic':'test','duration':10,'entry_stage':'voice','import_manifest':str(m)},'use_memory':False})
    assert r.status_code==200 and not r.json()['executable'] and 'voice' in ' '.join(r.json()['missing'])
    assert not (root/'reports/studio/preview').exists()


def test_old_capability_rejects_replaced_content(env):
    root,app,c=env;p=root/'reports/video.mp4';p.parent.mkdir(exist_ok=True);p.write_bytes(b'original unit bytes')
    db=connect(app.state.data_root/'studio.sqlite3');url=Catalog(root,db).file_handle(p);db.close()
    p.write_bytes(b'replaced unit bytes');r=c.get(url);assert r.status_code==410 and b'replaced unit bytes' not in r.content


def test_open_file_handle_prevents_windows_write_race_or_posix_snapshot(tmp_path):
    from trendflow.workbench.security import verified_stream
    p=tmp_path/'file.txt';p.write_bytes(b'locked')
    with verified_stream(p,[tmp_path],file_hash(p)) as (stream,_,_):
        if os.name=='nt':
            with pytest.raises(OSError):p.write_bytes(b'changed')
        else:p.write_bytes(b'changed')
        assert stream.read()==b'locked'


def test_same_stat_replacement_still_rejected_when_served(env):
    root,app,c=env;p=root/'reports/a.txt';p.parent.mkdir(exist_ok=True);p.write_bytes(b'AAAA')
    db=connect(app.state.data_root/'studio.sqlite3');url=Catalog(root,db).file_handle(p);db.close();st=p.stat()
    p.write_bytes(b'BBBB');os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns))
    assert c.get(url).status_code==410


def test_corrupt_json_and_sqlite_are_isolated_and_paginated(env):
    root,app,c=env
    for i in range(12):
        p=root/f'reports/production/p{i}';p.mkdir(parents=True);atomic_json(p/'status.local.json',{'status':'planned','topic':str(i)})
    (root/'reports/production/p0/status.local.json').write_text('{')
    bad=root/'reports/production/p1/registry';bad.mkdir();(bad/'collaboration.sqlite3').write_bytes(b'not a database')
    response=c.get('/api/projects?limit=5&refresh=true');assert response.status_code==200 and len(response.json())==5 and int(response.headers['x-total-count'])==12
    rows=c.get('/api/projects?limit=20').json();assert sum(r['status']=='corrupt' for r in rows)==2
    db=connect(app.state.data_root/'studio.sqlite3');pid=next(r['id'] for r in rows if r['status']!='corrupt');Catalog(root,db).get(pid);db.close()


def test_known_project_updates_without_recursive_scan(env,monkeypatch):
    root,app,c=env;p=root/'reports/production/p';p.mkdir(parents=True);atomic_json(p/'status.local.json',{'status':'planned'})
    pid=c.get('/api/projects?refresh=true').json()[0]['id']
    def forbidden(*a,**k):raise AssertionError('No full discovery on project poll')
    monkeypatch.setattr('trendflow.workbench.project_index.os.walk',forbidden)
    atomic_json(p/'status.local.json',{'status':'blocked'})
    assert c.get('/api/projects/'+pid).json()['status']=='blocked'


def test_duplicate_upload_staging_is_removed_and_asset_deduplicated(env):
    root,app,c=env
    def upload(i):
        return c.post('/api/import-asset',files={'file':(f'fixture{i}.txt',b'same isolated source')},data={'metadata':json.dumps({'kind':'visual','name':'fixture','source':'offline','rights':'unknown'})})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rs=list(pool.map(upload,range(8)))
    assert all(r.status_code==200 for r in rs),[r.text for r in rs if r.status_code!=200]
    assert len({r.json()['id'] for r in rs})==1 and not list((app.state.data_root/'staging').glob('*'))
    assert len(c.get('/api/assets').json())==1


@pytest.mark.parametrize('name,content',[('fake.png',b'MZ executable'),('fake.mp4',b'not video'),('fake.json',b'password=example-unsafe-assignment')])
def test_bad_upload_content_does_not_leave_staging(env,name,content):
    root,app,c=env;r=c.post('/api/import-asset',files={'file':(name,content)},data={'metadata':json.dumps({'kind':'visual','name':'bad','source':'test','rights':'unknown'})})
    assert r.status_code in (422,409) and not list((app.state.data_root/'staging').glob('*'))


def test_cleanup_only_removes_owned_unreferenced_stale_staging(env):
    root,app,c=env;data=app.state.data_root;directory=data/'staging';directory.mkdir()
    own=directory/'owned.txt';own.write_text('owned orphan');user=directory/'not-owned.txt';user.write_text('never delete')
    old=time.time()-7200
    for p in (own,user):os.utime(p,(old,old))
    db=connect(data/'studio.sqlite3');db.execute('INSERT INTO upload_staging VALUES(?,?)',(str(own),json.dumps({'path':str(own),'status':'ready'})));db.commit();db.close()
    preview=c.get('/api/storage').json();assert len(preview['candidates'])==1
    assert c.post('/api/storage/cleanup',json={'signature':'wrong'}).status_code==422
    assert c.post('/api/storage/cleanup',json={'signature':preview['signature']}).json()['deleted_files']==1
    assert user.exists() and not own.exists()


def test_version_subtitles_and_feedback_never_use_latest_metadata(env,monkeypatch):
    root,app,c=env;project=root/'reports/production/versions';versions=[]
    for n in (1,2):
        w=project/f'v{n}';(w/'out').mkdir(parents=True);(w/'narration').mkdir();(w/'src').mkdir();(w/'out/final.mp4').write_bytes(b'synthetic media fixture '+str(n).encode())
        atomic_json(w/'narration/captions.json',{'captions':[{'id':1,'start':0,'end':1,'text':'version '+str(n)}]})
        (w/'src/data.js').write_text('export default '+json.dumps({'chapters':[{'id':'ch001','duration':10,'scenes':[{'id':'S'+str(n),'start':0,'end':10}]}]})+';')
        versions.append({'version':n,'workspace':str(w),'video_path':str(w/'out/final.mp4'),'video_sha256':file_hash(w/'out/final.mp4'),'duration':10,'qa':{'passed':True}})
    atomic_json(project/'status.local.json',{'status':'test_fixture_candidate','delivery':versions[-1],'composition_versions':versions,'chapters':{}})
    row=c.get('/api/projects?refresh=true').json()[0];pid=row['id'];url=row['videos'][0]['url'];fid=url.rsplit('/',1)[-1]
    detail=c.get('/api/projects/'+pid+'?video='+fid).json();assert detail['captions'][0]['text']=='version 1'
    monkeypatch.setattr('trendflow.agents.context_builder.inspect_media',lambda *a,**k:{'duration':10,'decoded':True})
    feedback=c.post('/api/feedback',json={'project':pid,'video_url':url,'text':'synthetic isolated feedback','start':1,'end':2})
    assert feedback.status_code==200 and feedback.json()['coordinates'][0]['shots']==['S1']
    (Path(versions[0]['workspace'])/'narration/captions.json').write_text('{}')
    assert c.get('/api/projects/'+pid+'?video='+fid).status_code==422


def test_real_api_concurrent_launch_and_fast_worker_exit(env,monkeypatch):
    root,_,_=env;app=create_app(root,allow_worker=True);m=root/'reports/manifest.json'
    atomic_json(m,{'source':'invalid fixture, real child must fail','fixture':True,'entry_stage':'voice','chapters':[{'id':'ch001','title':'test','duration':10,'files':{}}]})
    # Isolate launch race from preflight. Child process uses real unpatched validation.
    monkeypatch.setattr('trendflow.workbench.preflight.check',lambda *a,**k:{'executable':True,'issues':[],'signature':'lifecycle-test','assets':[]})
    with TestClient(app) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token']
        body=c.post('/api/projects',json={'config':{'topic':'isolated lifecycle','duration':10,'entry_stage':'voice','import_manifest':str(m)},'use_memory':False}).json()
        req={'preview_signature':body['preview']['signature'],'idempotency_key':'same-concurrent-request'};pid=body['id']
        original=subprocess.Popen
        def delayed(*a,**k):
            p=original(*a,**k);p.wait(timeout=30);return p
        monkeypatch.setattr('trendflow.workbench.api.subprocess.Popen',delayed)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:rs=list(pool.map(lambda _:c.post('/api/projects/'+pid+'/execute',json=req),range(8)))
        assert all(r.status_code==200 for r in rs),[r.text for r in rs]
        db=connect(app.state.data_root/'studio.sqlite3');rows=db.execute('SELECT body FROM jobs').fetchall();assert len(rows)==1
        job=json.loads(rows[0][0]);assert job['status']=='failed' and job.get('reason') and job.get('error_code');db.close()


def test_asset_page_reports_missing_files_instead_of_breaking_list(env):
    root,app,c=env;r=c.post('/api/import-asset',files={'file':('fixture.txt',b'file-loss-unit-test')},data={'metadata':json.dumps({'kind':'visual','name':'fixture','source':'test'})}).json()
    from trendflow.creative_memory import CreativeLibrary
    lib=CreativeLibrary(root/'data/creative');_,p=lib.file(r['id']);p.unlink();lib.close()
    result=c.get('/api/assets');assert result.status_code==200 and result.json()[0]['unavailable']


def test_profile_concurrent_edits_keep_all_versions(tmp_path):
    from trendflow.creative_memory import CreativeLibrary
    lib=CreativeLibrary(tmp_path/'creative')
    memory=lib.profile.add({'key':'isolated.f2','text':'initial','origin':'user_explicit','source':'isolated regression','status':'active'})
    lib.close()
    def edit(i):
        other=CreativeLibrary(tmp_path/'creative')
        try:return other.profile.edit(memory['id'],{'text':'edit '+str(i)})['version']
        finally:other.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:versions=list(ex.map(edit,range(16)))
    assert sorted(versions)==list(range(2,18))
    lib=CreativeLibrary(tmp_path/'creative')
    assert lib.profile.get(memory['id'])['version']==17
    assert lib.profile.get(memory['id'],1)['text']=='initial'
    lib.close()


def test_uppercase_source_extension_is_never_active_content(env):
    root,app,c=env;p=root/'reports/untrusted.HTML';p.parent.mkdir(exist_ok=True);p.write_text('<script>throw new Error("must not run")</script>')
    db=connect(app.state.data_root/'studio.sqlite3');url=Catalog(root,db).file_handle(p);db.close()
    response=c.get(url)
    assert response.status_code==200 and response.headers['content-type'].startswith('text/plain')
    assert response.headers['x-content-type-options']=='nosniff'


def test_corrupt_png_checksum_is_validation_error_not_server_error(env):
    import io
    from PIL import Image
    root,app,c=env;stream=io.BytesIO();Image.new('RGB',(8,8),'blue').save(stream,format='PNG')
    data=bytearray(stream.getvalue());data[-17]^=1  # Corrupt IDAT CRC, keep PNG/header valid.
    response=c.post('/api/import-asset',files={'file':('broken.png',bytes(data))},data={'metadata':json.dumps({'kind':'visual','name':'corrupt fixture','source':'isolated'})})
    assert response.status_code==422
    assert not list((app.state.data_root/'staging').glob('*'))


@pytest.mark.parametrize('name',['.env.txt','AUTH.JSON','Config/source.json'])
def test_private_names_casefolded_at_mint_and_read(env,name):
    root,app,c=env;p=root/'reports/src'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('synthetic private-name unit fixture')
    db=connect(app.state.data_root/'studio.sqlite3')
    with pytest.raises(ValueError,match='Private'):Catalog(root,db).file_handle(p)
    # A pre-existing bound capability must also lose access after a policy fix.
    db.execute('INSERT INTO files(id,path,sha256) VALUES(?,?,?)',('old-policy-cap',str(p),file_hash(p)));db.commit();db.close()
    assert c.get('/api/files/old-policy-cap').status_code==422


@pytest.mark.parametrize('host',['[','user@127.0.0.1','127.0.0.1:invalid','127.0.0.1/path'])
def test_malformed_host_is_rejected_without_exception(env,host):
    _,_,c=env
    assert c.get('/api/session',headers={'Host':host}).status_code==403


@pytest.mark.parametrize('state',[{'composition_versions':[{'version':1}]},{'delivery':None}])
def test_structurally_corrupt_project_is_isolated(env,state):
    root,_,c=env;p=root/'reports/production/bad-shape';p.mkdir(parents=True);atomic_json(p/'status.local.json',state)
    response=c.get('/api/projects?refresh=true');assert response.status_code==200
    row=response.json()[0];assert row['status']=='corrupt'
    assert c.get('/api/projects/'+row['id']).status_code==422
