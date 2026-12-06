"""Isolated application/control contracts; no models, TTS or remote uploads."""
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from trendflow.workbench.api import create_app
from trendflow.workbench.jobs import connect,transition,load
from trendflow.workbench.control import request,JobControl,Cancelled
from trendflow.gateway.config import atomic_json
from trendflow.collaboration.artifacts import file_hash

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


@pytest.fixture
def env(tmp_path):
    app=create_app(tmp_path,allow_worker=False)
    with TestClient(app) as c:
        c.headers['X-Studio-Token']=c.get('/api/session').json()['token']
        yield tmp_path,app,c


def reserve(p):
    db=connect(p);db.execute('CREATE TABLE jobs(id TEXT PRIMARY KEY,project TEXT,request_key TEXT UNIQUE,body TEXT)')
    db.execute('INSERT INTO jobs VALUES(?,?,?,?)',('job','project','key',json.dumps({'id':'job','project':'project','status':'running'})));db.commit();db.close()


def test_pause_resume_cancel_and_stale_writer(tmp_path):
    p=tmp_path/'jobs.db';reserve(p);db=connect(p)
    assert request(db,'job','pause')['status']=='pause_requested'
    assert transition(db,'job','running',pid=1)['status']=='pause_requested'
    assert transition(db,'job','paused',_control_ack=True)['status']=='paused'
    assert request(db,'job','resume')['status']=='running'
    assert request(db,'job','cancel')['status']=='cancel_requested'
    with pytest.raises(ValueError):request(db,'job','resume')
    assert transition(db,'job','cancelled')['status']=='cancelled'
    assert transition(db,'job','completed')['status']=='cancelled';db.close()


def test_real_boundary_pause_no_successor_then_resume(tmp_path):
    p=tmp_path/'jobs.db';reserve(p);db=connect(p);request(db,'job','pause');db.close();done=[]
    def runner():
        with JobControl(p,'job') as c:c.checkpoint();done.append('next')
    t=threading.Thread(target=runner);t.start()
    try:
        time.sleep(.4);assert done==[]
        db=connect(p);assert load(db,'job')['status']=='paused';request(db,'job','resume');db.close()
        t.join(timeout=5);assert done==['next']
    finally:
        if t.is_alive():
            db=connect(p);request(db,'job','cancel');db.close();t.join(5)


def test_real_child_tree_cancel_leaves_unrelated_sentinel(tmp_path):
    from trendflow.controlled_process import run
    import psutil
    p=tmp_path/'jobs.db';reserve(p)
    script=tmp_path/'child.py';child=tmp_path/'child-pid.txt'
    script.write_text("import subprocess,sys,time;from pathlib import Path;p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);Path(sys.argv[1]).write_text(str(p.pid));time.sleep(60)")
    sentinel=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
    result=[]
    def worker():
        try:
            with JobControl(p,'job'):run([sys.executable,str(script),str(child)],timeout=30,capture_output=True)
        except Cancelled:result.append('cancelled')
    t=threading.Thread(target=worker);t.start()
    try:
        deadline=time.monotonic()+10
        while not child.exists() and time.monotonic()<deadline:time.sleep(.1)
        assert child.exists();time.sleep(.4);db=connect(p);request(db,'job','cancel');db.close();t.join(15)
        assert result==['cancelled'] and sentinel.poll() is None
        assert not psutil.pid_exists(int(child.read_text()))
    finally:
        sentinel.terminate();sentinel.wait(timeout=5)


def test_one_use_delegation_cannot_be_replayed_or_raise_budget(tmp_path):
    from trendflow.workbench.authorization import install,confirm,Authorizer
    p=tmp_path/'web.db';db=connect(p);install(db)
    config={'topic':'isolated'};binding={'alias':'test','provider':'fixture','actual_model_id':'never-called','protocol':'chat'}
    plan={'signature':'snapshot','snapshot':{'config':config,'inputs':[],'routes':{'head_writer':binding},'memory':None},'groups':{'content':1},'max_agent_calls':1,'output_tokens_per_call':128}
    scope={'roles':['head_writer'],'max_calls':1,'output_tokens':128,'tts':False,'media':False}
    grant=confirm(db,'project',plan,scope,key='a'*12);db.commit()
    assert confirm(db,'project',plan,scope,key='a'*12)['id']==grant['id']
    with pytest.raises(ValueError):confirm(db,'project',plan,{**scope,'max_calls':2},key='b'*12)
    db.close()
    app=SimpleNamespace(config=SimpleNamespace(model_dump=lambda:config),store=SimpleNamespace(task=lambda *a:{'spec':{'role_id':'head_writer'}}),pid='actual-engine',scheduler=SimpleNamespace(inputs_signature=lambda *a:('real-inputs',[])))
    authorizer=Authorizer(p,grant['id'],'project');preview={'model':binding,'inputs_signature':'real-inputs','output_budget':128}
    authorizer.consume(app,'writer','content',preview)
    with pytest.raises(ValueError,match='never replay'):authorizer.consume(app,'writer','content',preview)
    with pytest.raises(ValueError,match='exhausted'):authorizer.consume(app,'writer-two','content',preview)


def add_video(root,c):
    project=root/'reports/production/video';w=project/'v1';(w/'out').mkdir(parents=True);(w/'narration').mkdir();(w/'src').mkdir()
    (w/'out/final.mp4').write_bytes(b'EXPLICIT SYNTHETIC VIDEO CONTRACT FIXTURE')
    atomic_json(w/'narration/captions.json',{'captions':[{'id':1,'start':0,'end':2,'text':'frozen'}]})
    atomic_json(w/'narration/timeline.json',{'segments':[{'timestamps':[{'start':0,'end':2,'text':'actual fixture boundary'}]}]})
    (w/'src/data.js').write_text('export default '+json.dumps({'chapters':[{'id':'ch001','duration':10,'scenes':[{'id':'S01','start':0,'end':10,'text':'fixture','component':'dynamic_title'}]}]})+';')
    version={'version':1,'workspace':str(w),'video_path':str(w/'out/final.mp4'),'video_sha256':file_hash(w/'out/final.mp4'),'duration':10,'qa':{'passed':True}}
    atomic_json(project/'status.local.json',{'delivery':version,'composition_versions':[version],'chapters':{},'status':'test_fixture_candidate'})
    row=c.get('/api/projects?refresh=true').json()[0];return row['id'],row['videos'][0]['url']


def test_timeline_dialogue_is_bound_to_frozen_video_and_remains_plan(env):
    root,app,c=env;pid,url=add_video(root,c)
    timeline=c.get('/api/projects/'+pid+'/timeline',params={'video':url}).json()
    assert len(timeline['tracks'])==7 and timeline['tracks'][3]['items'][0]['end']==2
    body={'text':'这里的字太小了','video_url':url,'start':1,'end':2,'idempotency_key':'one-request-123'}
    response=c.post('/api/projects/'+pid+'/dialogue',json=body);assert response.status_code==200
    p=response.json();assert p['model_calls']==0 and p['status']=='planned' and p['plan']['patches']['ch001']['scenes']['S01']['params']['size']==120
    assert c.post('/api/projects/'+pid+'/dialogue',json=body).json()['id']==p['id']
    assert c.post('/api/projects/'+pid+'/dialogue',json={**body,'text':'changed'}).status_code==422
    assert c.post('/api/projects/'+pid+'/dialogue',json={**body,'start':9,'end':12,'idempotency_key':'different-123'}).status_code==422
    assert c.get('/api/projects/'+pid+'/timeline',params={'video':url}).json()['tracks'][-1]['items']
    assert not list(app.state.data_root.glob('jobs/*'))


@pytest.mark.parametrize('text,kind',[('改写文稿','content'),('旁白要自然','voice'),('镜头太慢','timing'),('音乐太吵','audio')])
def test_semantic_changes_do_not_become_visual_patches(env,text,kind):
    root,_,c=env;pid,url=add_video(root,c)
    row=c.post('/api/projects/'+pid+'/dialogue',json={'text':text,'video_url':url,'start':1,'end':2}).json()
    assert row['plan']['kind']==kind and row['plan']['requires_model'] and not row['plan']['patches']


def test_unpaid_topic_cannot_execute_and_controls_require_owned_job(env):
    _,_,c=env;row=c.post('/api/projects',json={'config':{'topic':'offline topic','duration':30},'use_memory':False}).json()
    assert c.post('/api/projects/'+row['id']+'/execute',json={'operation':'produce','preview_signature':'fake','idempotency_key':'not-authorized'}).status_code==409
    assert c.post('/api/projects/'+row['id']+'/control',json={'job':'not-owned','action':'cancel'}).status_code==422


def test_resource_preview_never_moves_assets_or_deletes_files(env):
    root,_,c=env;value=c.get('/api/resources').json()
    assert len(value['volumes'])==3 and value['estimated_working_bytes']>0
    assert c.post('/api/resources/temporary',json={'path':str(root/'outside')}).status_code==422
    assert not (root/'outside').exists()


def test_single_permit_concurrent_consumption_fails_closed(tmp_path):
    from trendflow.workbench.authorization import install,confirm,Authorizer
    p=tmp_path/'permits.db';db=connect(p);install(db);config={'topic':'fixture'};binding={'alias':'same'}
    plan={'signature':'bound','snapshot':{'config':config,'inputs':[],'routes':{'head_writer':binding},'memory':None},'groups':{'content':1},'max_agent_calls':1,'output_tokens_per_call':128}
    g=confirm(db,'project',plan,{'roles':['head_writer'],'max_calls':1,'output_tokens':128},key='concurrent-permit-123');db.commit();db.close()
    app=SimpleNamespace(config=SimpleNamespace(model_dump=lambda:config),store=SimpleNamespace(task=lambda *a:{'spec':{'role_id':'head_writer'}}),pid='engine',scheduler=SimpleNamespace(inputs_signature=lambda *a:('actual',[])))
    def consume(i):
        try:Authorizer(p,g['id'],'project').consume(app,'writer','content',{'model':binding,'inputs_signature':'actual','output_budget':128});return 'reserved'
        except ValueError:return 'refused'
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(consume,range(8)))
    assert results.count('reserved')==1 and results.count('refused')==7


def test_dialogue_preference_is_candidate_with_real_version_source(env):
    root,app,c=env;pid,url=add_video(root,c)
    m=c.post('/api/projects/'+pid+'/dialogue',json={'text':'以后多使用这种配色','video_url':url,'start':1,'end':2,'scope':'global'}).json()
    assert m['plan']['preference_candidate']
    result=c.post('/api/projects/'+pid+'/dialogue/'+m['id']+'/preference',json={'scope':'global','confirmed':False})
    assert result.status_code==200
    p=result.json();assert p['status']=='candidate' and p['origin']=='ai_inferred' and m['video_sha256'] in p['source']


def test_new_work_directory_must_not_move_existing_project(env):
    root,app,c=env
    row=c.post('/api/projects',json={'config':{'topic':'old explicit project','duration':10},'use_memory':False}).json()
    db=connect(app.state.data_root/'studio.sqlite3');old=json.loads(db.execute('SELECT body FROM projects WHERE id=?',(row['id'],)).fetchone()[0])['config']['output_dir'];db.close()
    assert c.post('/api/resources/workspace',json={'path':str(root/'reports/studio/new-projects')}).status_code==200
    db=connect(app.state.data_root/'studio.sqlite3');assert json.loads(db.execute('SELECT body FROM projects WHERE id=?',(row['id'],)).fetchone()[0])['config']['output_dir']==old;db.close()


def test_assistant_requires_preview_confirmation_and_does_not_replay(env,monkeypatch):
    from trendflow.gateway.types import Result
    root,_,c=env;pid,url=add_video(root,c)
    m=c.post('/api/projects/'+pid+'/dialogue',json={'text':'这里改自然一些','video_url':url,'start':1,'end':2}).json();calls=[]
    plan={'signature':'isolated-model-plan','blocked':False,'max_calls':1,'context':{},'model':{'alias':'offline-fixture'}}
    monkeypatch.setattr('trendflow.workbench.assistant.preview',lambda *a:plan)
    async def generate(value):
        calls.append(value);return Result(text='isolated transport mock',usage={'input_tokens':1,'output_tokens':2}),{'kind':'visual','summary':'local test suggestion','parameters':{'easing':'sine'}}
    monkeypatch.setattr('trendflow.workbench.assistant.generate',generate)
    base='/api/projects/'+pid+'/dialogue/'+m['id']
    assert c.get(base+'/agent-preview').json()['max_calls']==1 and not calls
    body={'signature':plan['signature'],'confirmed':False,'idempotency_key':'a'*12}
    assert c.post(base+'/agent-execute',json=body).status_code==422 and not calls
    body['confirmed']=True;r=c.post(base+'/agent-execute',json=body);assert r.status_code==200 and r.json()['status']=='completed'
    assert c.post(base+'/agent-execute',json=body).json()['status']=='completed' and len(calls)==1
    assert 'response_text' not in r.json() and 'raw_response_base64' not in r.json()


def test_assistant_failure_receipt_stays_consumed(env,monkeypatch):
    root,app,c=env;pid,url=add_video(root,c);m=c.post('/api/projects/'+pid+'/dialogue',json={'text':'这里自然些','video_url':url,'start':1,'end':2}).json();calls=[]
    monkeypatch.setattr('trendflow.workbench.assistant.preview',lambda *a:{'signature':'fixture','blocked':False})
    async def broken(value):calls.append(1);raise TimeoutError('synthetic timeout, no network')
    monkeypatch.setattr('trendflow.workbench.assistant.generate',broken)
    req={'signature':'fixture','confirmed':True,'idempotency_key':'b'*12};path='/api/projects/'+pid+'/dialogue/'+m['id']+'/agent-execute'
    r=c.post(path,json=req);assert r.status_code==200 and r.json()['status']=='failed' and r.json()['cost']=='unknown'
    assert c.post(path,json=req).json()['status']=='failed' and len(calls)==1
