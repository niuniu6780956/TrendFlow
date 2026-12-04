import copy
import json
import pytest
from agent_helpers import make_registry
from trendflow.agents.fixtures import fixture
from trendflow.agents.validation import validate_semantics
from trendflow.agents.base import AgentBlocked


@pytest.mark.parametrize('case',['zero','negative','gap','overlap','end'])
def test_original_timeline_boundary_checks(tmp_path,case):
    role=make_registry(tmp_path).get('storyboard_director')
    _,inputs,output=fixture(role)
    first=output['deliverables']['storyboard.json']['shots'][0]
    first.update(start=0,end=10)
    second=copy.deepcopy(first);second.update(id='second',start=10,end=20)
    output['deliverables']['storyboard.json']['shots']=[first,second]
    assert validate_semantics(role,output,inputs)['semantic_checks_passed']
    if case=='zero':first['end']=0
    elif case=='negative':first['end']=-1
    elif case=='gap':second['start']=10.2
    elif case=='overlap':second['start']=9.8
    else:second['end']=19
    with pytest.raises(AgentBlocked):validate_semantics(role,output,inputs)
from test_revision_cycle_c7 import revision,execute
from trendflow.collaboration.revisions import propose,confirm,propose_storyboard_revision
from trendflow.collaboration import recovery
from trendflow.collaboration.store import dumps
from pathlib import Path


def failed_storyboard(revision):
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0]);cycle=confirm(s,pid,p,p['signature'])
    for tid in cycle['task_ids']:assert execute(s,pid,tid)['status']=='completed'
    aid=s.store.task(pid,cycle['task_ids'][-1])['artifact_ids'][0]
    artifact,path=s.artifacts.verify(pid,aid)
    value=json.loads(path.read_text(encoding='utf8'))
    value.update(verdict='partial',issues=[dict(severity='minor',location='storyboard.json',
        issue='fixture citation',evidence='E1',fix='fixture correction')])
    file=s.store.root/'fixture-review.json';file.write_text(json.dumps(value),encoding='utf8')
    report=s.artifacts.register(pid,file,'content-review.json',slot=artifact['slot'],
        creator_role='content_reviewer',creator_task_id=cycle['task_ids'][-1],
        parents=artifact['parent_artifact_ids'],validated=True,evidence_source='mock')
    s.store.update_task(pid,cycle['task_ids'][-1],artifact_ids=[report['artifact_id']])
    p=propose_storyboard_revision(s,pid,report['artifact_id'],[0]);c2=confirm(s,pid,p,p['signature'])
    failed=c2['task_ids'][0];s.runtime.failures['storyboard_director']='schema'
    assert execute(s,pid,failed)['status']=='failed'
    attempt=s.store.attempts(pid,failed)[0]
    # Synthetic receipt setup is explicitly mock; no historical real response is edited.
    attempt['result']['error']={'code':'INVALID_TIME_INTERVAL'}
    s.store.db.execute('update attempts set body=? where pid=? and task=?',(dumps(attempt),pid,failed))
    folder=Path(attempt['workspace'])/'agents'/attempt['id'];folder.mkdir(parents=True,exist_ok=True)
    for name in ('attempt.json','result.json','events.jsonl','candidate-output.json','original-response.json'):
        (folder/name).write_text('offline fixture only',encoding='utf8')
    s.runtime.failures.clear()
    return s,pid,failed


def test_independent_recovery_preserves_two_round_limit(revision):
    s,pid,failed=failed_storyboard(revision)
    p=recovery.propose(s,pid,failed);record=recovery.confirm(s,pid,p,p['signature'])
    assert len(s.store.body(pid)['revision_cycles'])==2
    assert len(s.store.body(pid)['recovery_exceptions'])==1
    tid=record['task_ids'][0]
    from trendflow.collaboration.models import ProductionTask
    _,_,data=s._stage(pid,ProductionTask.model_validate(s.store.task(pid,tid)['spec']),s.store.root/'inspect')
    assert 'reference_storyboard' in json.dumps(data)
    assert execute(s,pid,tid)['status']=='completed'
    assert s.store.task(pid,failed)['status']=='failed'
    assert execute(s,pid,record['task_ids'][1])['status']=='completed'
    assert failed in s.store.body(pid)['superseded_tasks']
    with pytest.raises(ValueError):recovery.propose(s,pid,failed)
    with pytest.raises(ValueError):s.retry_task(pid,tid,'repeat')


def test_local_recovery_rejects_changed_legal_timeline(revision):
    import hashlib
    s,pid,failed=failed_storyboard(revision)
    p=recovery.propose(s,pid,failed);record=recovery.confirm(s,pid,p,p['signature'])
    original=s.runtime.run
    async def changed(task,workspace,**flags):
        result=await original(task,workspace,**flags)
        for artifact in result.artifacts:
            if artifact['path'].endswith('storyboard.json'):
                path=Path(artifact['path']);doc=json.loads(path.read_text(encoding='utf8'))
                one=doc['shots'][0];one.update(start=0,end=10)
                two=copy.deepcopy(one);two.update(id='another',start=10,end=20)
                doc['shots']=[one,two];path.write_text(json.dumps(doc),encoding='utf8')
                artifact['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        return result
    s.runtime.run=changed
    row=execute(s,pid,record['task_ids'][0])
    assert row['status']=='failed' and row['reason']['code']=='LOCAL_REVISION_TIMELINE_CHANGED'
    assert not row['artifact_ids']
def test_partial_content_report_prevents_paid_production_grant(revision):
    s,pid,report,segment=revision
    from trendflow.collaboration.models import ProductionTask
    row=s.store.task(pid,'head_writer')
    spec=ProductionTask.model_validate(dict(row['spec'],task_id='gated_production',gates=['content']))
    # Isolated fixture task registration; no production database is touched.
    s.store.db.execute('insert into tasks values(?,?,?,?)',(pid,spec.task_id,dumps(spec.model_dump()),
        dumps({'status':'pending','attempt_id':None,'next_attempt':1,'artifact_ids':[]})))
    with pytest.raises(ValueError,match='Content'):
        s.preview(pid,spec.task_id,single_task=True)
    with pytest.raises(ValueError,match='Content'):
        s.approve(pid,'content',spec.task_id,'unapproved')
    assert not s.store.attempts(pid,spec.task_id)
