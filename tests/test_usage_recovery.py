import json
import copy
import pytest
from agent_helpers import make_registry,mock_runtime,run
from trendflow.agents.fixtures import fixture
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask,InputBinding,TeamPlan
from trendflow.collaboration.planning import install_plan
from trendflow.collaboration.artifacts import file_hash
from trendflow.collaboration.recovery import record_only_for_project,recover_storyboard


@pytest.fixture
def failed(tmp_path):
    r=make_registry(tmp_path);role=r.get('storyboard_director');task,inputs,output=fixture(role)
    runtime,p=mock_runtime(r,role,output);store=CollaborationStore(tmp_path/'state');pid=store.create('Mock recovery','mock')
    s=Scheduler(store,runtime);bindings=[]
    for kind,value in inputs.items():
        path=tmp_path/(kind+'.json');path.write_text(json.dumps(value),encoding='utf-8')
        a=s.artifacts.register(pid,path,kind,slot=kind,schema=role.input_schema['properties'][kind],evidence_source='mock')
        bindings.append(InputBinding(artifact_type=kind,artifact_id=a['artifact_id']))
    spec=ProductionTask(task_id='storyboard_director',production_id=pid,role_id=role.role_id,objective='Mock recovery test',
        required_artifacts=bindings,expected_artifacts=['storyboard.json'],output_budget=10)
    install_plan(store,r,s.artifacts,pid,TeamPlan(source='mock',tasks=[spec]))
    s.authorize(pid,spec.task_id,s.preview(pid,spec.task_id,single_task=True),paid=True)
    run(s.run_once(pid,spec.task_id));a=store.attempts(pid)[0]
    folder=store.root/'workspaces'/pid/a['id']/'agents'/a['id']
    hashes={name:file_hash(folder/name) for name in ('result.json','attempt.json','candidate-output.json','validated-output.json')}
    yield store,pid,s,p,a,folder,hashes
    store.close()


def test_usage_only_recovery_preserves_failed_receipt_and_does_not_call_model(failed):
    store,pid,s,p,a,folder,hashes=failed
    old=copy.deepcopy(store.attempts(pid));record_only_for_project(s,pid,'User explicitly approved project-only policy')
    result=recover_storyboard(s,pid,a['id'],hashes,'User explicitly approved offline recovery')
    assert result['new_model_calls']==0 and len(p.calls)==1 and store.attempts(pid)==old
    task=store.task(pid,'storyboard_director');assert task['status']=='completed' and len(task['artifact_ids'])==1
    for name,sha in hashes.items():assert file_hash(folder/name)==sha
    assert any(e['event_type']=='task_recovered' for e in store.events(pid))
    with pytest.raises(ValueError):recover_storyboard(s,pid,a['id'],hashes,'Duplicate recovery denied')


def test_recovery_requires_explicit_project_policy(failed):
    store,pid,s,p,a,folder,hashes=failed
    with pytest.raises(ValueError):recover_storyboard(s,pid,a['id'],hashes,'not opted in')
    assert store.task(pid,'storyboard_director')['status']=='failed'


@pytest.mark.parametrize('damage',['hash','other_error','input'])
def test_invalid_evidence_or_content_failure_cannot_be_recovered(failed,damage):
    store,pid,s,p,a,folder,hashes=failed;record_only_for_project(s,pid,'User opted in')
    if damage=='hash':(folder/'candidate-output.json').write_text('{}')
    if damage=='other_error':store.update_task(pid,'storyboard_director',reason={'code':'OUTPUT_SCHEMA_INVALID'})
    if damage=='input':
        source=s.artifacts.verify(pid,store.task(pid,'storyboard_director')['spec']['required_artifacts'][0]['artifact_id'])[1]
        source.write_text('{}')
    with pytest.raises(ValueError):recover_storyboard(s,pid,a['id'],hashes,'Recovery must fail')
    assert not store.task(pid,'storyboard_director')['artifact_ids'] and len(p.calls)==1


def test_opt_in_does_not_change_other_projects(failed):
    store,pid,s,p,a,folder,hashes=failed;other=store.create('Other','mock');before=store.body(other)
    record_only_for_project(s,pid,'Only this project')
    assert store.body(other)==before and store.body(pid)['single_task_usage_policy']=='record_only'
    assert 'single_task_usage_policy' not in store.body(other)


def test_publication_rollback_leaves_task_failed_and_no_formal_artifact(failed,monkeypatch):
    store,pid,s,p,a,folder,hashes=failed;record_only_for_project(s,pid,'User opted in')
    original=store.update_task
    def fail(pid,tid,**kw):
        if kw.get('status')=='completed':raise ValueError('Simulated persistence failure')
        return original(pid,tid,**kw)
    monkeypatch.setattr(store,'update_task',fail)
    with pytest.raises(ValueError):recover_storyboard(s,pid,a['id'],hashes,'Recovery')
    assert not [v for v in store.artifacts(pid) if v['creator_task_id']=='storyboard_director']
    assert store.task(pid,'storyboard_director')['status']=='failed'


def test_project_opt_in_allows_future_single_task_overage(failed):
    store,pid,s,p,a,folder,hashes=failed;record_only_for_project(s,pid,'User opted in')
    s.retry_task(pid,'storyboard_director','Mock explicit retry')
    s.authorize(pid,'storyboard_director',s.preview(pid,'storyboard_director',single_task=True),paid=True)
    run(s.run_once(pid,'storyboard_director'))
    assert store.task(pid,'storyboard_director')['status']=='completed' and len(p.calls)==2
    assert store.attempts(pid)[0]==a
    assert any(e['event_type']=='budget_anomaly' and e.get('record_only') for e in store.events(pid))
