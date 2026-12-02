import asyncio
import copy
import json
from pathlib import Path
import pytest
from agent_helpers import make_registry,run
from trendflow.agents.fixtures import fixture
from trendflow.agents.base import AgentBlocked
from trendflow.gateway.config import atomic_json
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask,InputBinding,TeamPlan
from trendflow.collaboration.artifacts import ArtifactStore
from trendflow.collaboration.models import Concurrency
from trendflow.collaboration.mock import MockRuntime
from trendflow.collaboration.planning import install_plan,skip_task,install_director_proposal
from trendflow.collaboration.store import dumps


@pytest.fixture
def team(tmp_path):
    registry=make_registry(tmp_path)
    store=CollaborationStore(tmp_path/'state');pid=store.create('MOCK 协作验收','mock')
    artifacts=ArtifactStore(store);seeds={}
    _,inputs,_=fixture(registry.get('hook_director'))
    for kind,value in inputs.items():
        p=tmp_path/(kind+'.json');atomic_json(p,value)
        seeds[kind]=artifacts.register(pid,p,kind,slot=kind,schema=registry.get('hook_director').input_schema['properties'][kind],evidence_source='mock')['artifact_id']
    runtime=MockRuntime(registry);scheduler=Scheduler(store,runtime,limits=Concurrency(min_available_memory_mib=0))
    yield store,registry,pid,seeds,scheduler
    store.close()


def task(team,tid='hook',rid='hook_director',deps=(),**kw):
    store,r,pid,seeds,s=team;role=r.get(rid)
    return ProductionTask(task_id=tid,production_id=pid,role_id=rid,objective='明确离线夹具任务',dependencies=list(deps),
        required_artifacts=[InputBinding(artifact_type=k,artifact_id=v) for k,v in seeds.items()],
        expected_artifacts=list(role.output_schema['properties']['deliverables']['properties']),
        output_budget=min(1024,role.output_budget),timeout=min(120,role.timeout),**kw)


def install(team,tasks,source='mock'):
    store,r,pid,_,s=team;return install_plan(store,r,s.artifacts,pid,TeamPlan(source=source,tasks=tasks))


def grant(team,tid):
    store,r,pid,_,s=team
    return s.authorize(pid,tid,s.preview(pid,tid),paid=True)


def test_valid_dag_events_and_duplicate_execution(team):
    store,r,pid,_,s=team
    install(team,[task(team,'a'),task(team,'b',deps=['a'])]);grant(team,'a');grant(team,'b')
    result=run(s.run(pid));assert len(result['completed_tasks'])==2
    run(s.run(pid));assert len(s.runtime.calls)==2 and len(store.attempts(pid))==2
    events=store.events(pid);assert [e['position'] for e in events]==sorted(set(e['position'] for e in events))
    assert len({e['event_id'] for e in events})==len(events)
    assert any(e['event_type']=='handoff_completed' for e in events)
    cursor=events[4]['position'];assert all(e['position']>cursor for e in store.events(pid,cursor))


@pytest.mark.parametrize('invalid',['cycle','self','missing','role','permission','budget','state','extra_input'])
def test_invalid_plan_never_creates_tasks(team,invalid):
    store,r,pid,_,s=team;a=task(team,'a');b=task(team,'b')
    if invalid=='cycle':a.dependencies=['b'];b.dependencies=['a']
    if invalid=='self':a.dependencies=['a']
    if invalid=='missing':a.dependencies=['missing']
    if invalid=='role':a.role_id='missing_role'
    if invalid=='permission':a.allowed_tools=['workspace_write']
    if invalid=='budget':a.output_budget=16000
    if invalid=='state':a.status='completed'
    if invalid=='extra_input':a.required_artifacts[0].artifact_type='creator_self_review'
    with pytest.raises((ValueError,KeyError,AgentBlocked)):install(team,[a,b])
    assert not store.tasks(pid) and not s.runtime.calls


def test_no_grant_no_requests_and_grant_cannot_move_task_id(team):
    store,r,pid,_,s=team;install(team,[task(team,'a'),task(team,'b')])
    preview=s.preview(pid,'a');run(s.run(pid));assert not s.runtime.calls
    with pytest.raises(ValueError):s.authorize(pid,'b',preview,paid=True)
    grant(team,'a');run(s.run(pid));assert len(s.runtime.calls)==1
    assert store.task(pid,'b')['status']=='awaiting_authorization'


def test_dynamic_append_invalidates_old_authorizations_without_overwriting(team):
    store,r,pid,_,s=team;a=task(team,'a');install(team,[a]);grant(team,'a')
    run(s.run(pid));before=store.task(pid,'a')
    install(team,[a,task(team,'b',deps=['a'])]);run(s.run(pid))
    assert store.task(pid,'a')==before and len(s.runtime.calls)==1
    grant(team,'b');run(s.run(pid));assert len(s.runtime.calls)==2
    changed=a.model_copy(update={'objective':'changed'})
    with pytest.raises(ValueError):install(team,[changed,task(team,'b',deps=['a'])])


def test_model_change_invalidates_grant(team):
    store,r,pid,_,s=team;install(team,[task(team)]);grant(team,'hook')
    r.gateway.models['gpt_planner'].model_id='new-model'
    run(s.run(pid));assert not s.runtime.calls


@pytest.mark.parametrize('failure',['blocked_model','blocked_capability','timeout','incomplete','schema'])
def test_failure_propagation_and_independent_work(team,failure):
    store,r,pid,_,s=team
    install(team,[task(team,'upstream'),task(team,'dependent',deps=['upstream']),task(team,'independent','story_planner')])
    s.runtime.failures['hook_director']=failure
    for tid in ('upstream','dependent','independent'):grant(team,tid)
    run(s.run(pid))
    assert store.task(pid,'independent')['status']=='completed'
    assert store.task(pid,'dependent')['status'].startswith('blocked')
    assert not any(c.task_id==store.task(pid,'dependent')['attempt_id'] for c in s.runtime.calls)
    upstream=store.task(pid,'upstream')
    if failure in ('timeout','incomplete','schema'):
        assert upstream['status']=='failed'
        assert store.attempts(pid,'upstream')[0]['result']['error']['category']=={'timeout':'network_timeout','incomplete':'incomplete_response','schema':'schema_failure'}[failure]
    else:assert upstream['status']==failure


def test_explicit_retry_is_new_number_and_requires_new_grant(team):
    store,r,pid,_,s=team;install(team,[task(team)]);grant(team,'hook');s.runtime.failures['hook_director']='incomplete'
    run(s.run(pid));s.runtime.failures.clear();run(s.run(pid));assert len(s.runtime.calls)==1
    s.retry_task(pid,'hook','用户确认原调用可能计费，要求再试一次');run(s.run(pid));assert len(s.runtime.calls)==1
    grant(team,'hook');run(s.run(pid))
    assert len(s.runtime.calls)==2 and store.task(pid,'hook')['status']=='completed'
    assert [a['number'] for a in store.attempts(pid)]==[1,2]


def test_hash_tampering_blocks_and_project_artifacts_are_isolated(team):
    store,r,pid,seeds,s=team;install(team,[task(team)]);grant(team,'hook')
    artifact,path=s.artifacts.verify(pid,seeds['facts']);path.write_text('[]')
    run(s.run(pid));assert not s.runtime.calls and store.task(pid,'hook')['status']=='blocked_input'
    other=store.create('other','mock')
    with pytest.raises(ValueError):s.artifacts.verify(other,seeds['facts'])


def test_artifact_versions_freezing_and_parent_integrity(team,tmp_path):
    store,r,pid,seeds,s=team
    a,path=s.artifacts.verify(pid,seeds['brief']);s.artifacts.freeze(pid,[a['artifact_id']])
    b=s.artifacts.register(pid,path,'brief',slot='brief',schema=r.get('hook_director').input_schema['properties']['brief'],parents=[a['artifact_id']],evidence_source='mock')
    assert b['version']==2 and b['parent_artifact_ids']==[a['artifact_id']]
    assert s.artifacts.verify(pid,a['artifact_id'])[0]['frozen']
    assert b['artifact_id']!=a['artifact_id']


def test_gate_binds_dependency_output_versions(team):
    store,r,pid,_,s=team
    install(team,[task(team,'a'),task(team,'b',deps=['a'],gates=['script'])]);grant(team,'a');grant(team,'b')
    run(s.run(pid));assert store.task(pid,'b')['status']=='awaiting_authorization'
    sig,ids=s.inputs_signature(pid,'b');assert set(store.task(pid,'a')['artifact_ids'])<=set(ids)
    with pytest.raises(ValueError):s.approve(pid,'script','b','stale')
    s.approve(pid,'script','b',sig);run(s.run(pid));assert store.task(pid,'b')['status']=='completed'


def test_restart_recovers_uncertain_attempt_without_resubmission(team):
    store,r,pid,_,s=team;install(team,[task(team)]);grant(team,'hook')
    prepared=s._ready(pid,store.task(pid,'hook'));attempt=s._reserve(pid,prepared)
    assert attempt
    run(s.run(pid));assert store.task(pid,'hook')['status']=='interrupted' and not s.runtime.calls
    assert store.attempts(pid)[0]['billing_status']=='unknown'
    run(s.run(pid));assert not s.runtime.calls


@pytest.mark.parametrize('per_provider,expected',[(1,1),(2,2)])
def test_finite_remote_and_provider_concurrency(team,per_provider,expected):
    store,r,pid,_,s=team;s.limits=Concurrency(remote=2,per_provider=per_provider,min_available_memory_mib=0)
    install(team,[task(team,str(i)) for i in range(4)])
    for i in range(4):grant(team,str(i))
    run(s.run(pid));assert s.runtime.peak==expected and len(s.runtime.calls)==4


def test_pause_then_resume_reuses_success_and_final_confirmation(team):
    store,r,pid,_,s=team;install(team,[task(team)]);grant(team,'hook');store.set_status(pid,'paused')
    run(s.run(pid));assert not s.runtime.calls
    store.set_status(pid,'active');run(s.run(pid));assert store.body(pid)['status']=='awaiting_final_approval'
    s.approve(pid,'final','*',s.inputs_signature(pid,'*')[0]);run(s.run(pid))
    assert store.body(pid)['status']=='completed' and len(s.runtime.calls)==1


def test_active_runner_lease_excludes_second_runner(team):
    store,r,pid,_,s=team
    with store.runner_lease(pid):
        with pytest.raises(ValueError):run(s.run(pid))


def test_cannot_skip_essential_review_and_downstream_is_reported(team):
    store,r,pid,_,s=team
    install(team,[task(team,'review','fact_checker'),task(team,'next',deps=['review'])])
    with pytest.raises(ValueError):skip_task(store,pid,'review','skip')
    assert skip_task(store,pid,'next','不执行无必要的策划分支')==[]


def test_over_reported_tokens_pause_scope_before_next_request(team):
    store,r,pid,_,s=team;a=task(team,'a');b=task(team,'b',deps=['a']);a.output_budget=10
    install(team,[a,b]);grant(team,'a');grant(team,'b');run(s.run(pid))
    assert len(s.runtime.calls)==1 and 'default' in store.body(pid)['paused_scopes']
    assert store.task(pid,'b')['reason']=='TOKEN_ACCOUNTING_SCOPE_PAUSED'
    s.clear_budget_hold(pid,'default','核查中转站用量后明确继续');run(s.run(pid));assert len(s.runtime.calls)==2


def test_full_24_role_mock_handoffs(team):
    from tools.acceptance_collaboration import mock_seeds,authorize_mock,complete_mock
    from trendflow.collaboration.templates import standard_plan
    store,r,pid,_,s=team;seeds=mock_seeds(store,r,pid)
    plan=standard_plan(r,pid,seeds,mock=True);install_plan(store,r,s.artifacts,pid,plan)
    authorize_mock(s,pid);state=run(complete_mock(s,pid))
    assert state['status']=='completed',[(r['spec']['task_id'],r['status'],r.get('reason')) for r in store.tasks(pid) if r['status']!='completed']
    assert len(set(t.role_id for t in s.runtime.calls))==24 and len(s.runtime.calls)==25
    assert all(a['evidence_source']=='mock' for a in store.attempts(pid))
    assert any(a['parent_artifact_ids'] for a in store.artifacts(pid))


def test_scheduler_delegates_to_existing_agent_runtime_and_keeps_receipt(team):
    from agent_helpers import mock_runtime
    store,r,pid,_,s=team;role=r.get('hook_director');_,_,output=fixture(role)
    runtime,provider=mock_runtime(r,role,output)
    s.runtime=runtime;install(team,[task(team)]);grant(team,'hook')
    run(s.run(pid))
    assert store.task(pid,'hook')['status']=='completed' and len(provider.calls)==1
    receipt=store.attempts(pid)[0]['runtime_receipt']
    assert receipt['calls_started']==1 and receipt['max_output_tokens']==1024
    assert len(receipt['sanitized_context_sha256'])==64


def test_mid_wave_pause_finishes_inflight_but_starts_no_successor(team):
    store,r,pid,_,s=team;install(team,[task(team,'a'),task(team,'b',deps=['a'])]);grant(team,'a');grant(team,'b')
    s.runtime.delay=.2
    async def scenario():
        worker=asyncio.create_task(s.run(pid))
        while not s.runtime.calls:await asyncio.sleep(.005)
        store.set_status(pid,'paused');await worker
    run(scenario())
    assert store.task(pid,'a')['status']=='completed' and len(s.runtime.calls)==1
    store.set_status(pid,'active');run(s.run(pid));assert store.task(pid,'b')['status']=='completed'


def test_cancellation_does_not_complete_downstream(team):
    store,r,pid,_,s=team;install(team,[task(team,'a'),task(team,'b',deps=['a'])]);grant(team,'a');grant(team,'b')
    s.runtime.delay=1
    async def scenario():
        worker=asyncio.create_task(s.run(pid))
        while not s.runtime.calls:await asyncio.sleep(.005)
        store.set_status(pid,'cancelled');await worker
    run(scenario())
    assert store.body(pid)['status']=='cancelled' and store.task(pid,'a')['status']=='cancelled'
    assert store.task(pid,'b')['status']=='cancelled' and len(s.runtime.calls)==1


def test_future_media_capability_cannot_be_granted_by_text_claim(team):
    store,r,pid,seeds,s=team;a=task(team);a.required_capabilities=['video']
    install(team,[a]);s.runtime.failures['hook_director']='blocked_capability';grant(team,'hook')
    run(s.run(pid));assert store.task(pid,'hook')['status']=='blocked_capability' and not s.runtime.calls


def test_plan_gate_cannot_claim_director_decision(team):
    store,r,pid,_,s=team;install(team,[task(team)],source='director_proposal');grant(team,'hook');run(s.run(pid))
    assert not s.runtime.calls and store.task(pid,'hook')['reason']=='DIRECTOR_PLAN_NEEDS_HUMAN_APPROVAL'
    s.approve(pid,'plan','*',store.body(pid)['plan_hash']);run(s.run(pid));assert len(s.runtime.calls)==1


def test_technical_and_render_resource_slots_are_exclusive(team):
    from tools.acceptance_collaboration import mock_seeds
    store,r,pid,_,s=team;seeds=mock_seeds(store,r,pid,media=False)
    specs=[];role=r.get('composition_engineer')
    for tid in ('one','two'):
        specs.append(ProductionTask(task_id=tid,production_id=pid,role_id=role.role_id,objective='MOCK 技术互斥',
            required_artifacts=[InputBinding(artifact_type=k,artifact_id=seeds[k]) for k in role.input_schema['required']],
            expected_artifacts=list(role.output_schema['properties']['deliverables']['properties'])))
    install(team,specs)
    for t in specs:s.authorize(pid,t.task_id,s.preview(pid,t.task_id),codex=True)
    prepared=[s._ready(pid,store.task(pid,t.task_id)) for t in specs]
    first=s._reserve(pid,prepared[0]);assert first['codex'] and first['render']
    assert s._reserve(pid,prepared[1]) is None


def test_deleted_artifact_blocks_instead_of_crashing_graph(team):
    store,r,pid,seeds,s=team;install(team,[task(team)]);grant(team,'hook')
    s.artifacts.verify(pid,seeds['brief'])[1].unlink()
    run(s.run(pid));assert store.task(pid,'hook')['status']=='blocked_input' and not s.runtime.calls


def test_reopened_database_and_checkpoints_reuse_completed_work(team):
    store,r,pid,_,s=team;install(team,[task(team)]);grant(team,'hook');run(s.run(pid))
    root=store.root;events=store.events(pid);store.close()
    reopened=CollaborationStore(root)
    try:
        other=Scheduler(reopened,MockRuntime(r));run(other.run(pid))
        assert not other.runtime.calls and len(reopened.attempts(pid))==1
        assert reopened.task(pid,'hook')['status']=='completed'
        assert reopened.events(pid)[:len(events)]==events
    finally:reopened.close()


def test_incompatible_handoff_rejected_before_execution(team):
    store,r,pid,seeds,s=team;a=task(team,'a');b=task(team,'b',deps=['a'])
    b.required_artifacts[0]=InputBinding(artifact_type='brief',producer_task='a',output_name='hook-plan.json',select=['missing'])
    with pytest.raises(ValueError):install(team,[a,b])
    assert not store.tasks(pid)


def test_user_can_opt_project_into_recording_overages_without_pausing(team):
    store,r,pid,_,s=team;a=task(team,'a');b=task(team,'b',deps=['a']);a.output_budget=10
    install(team,[a,b]);grant(team,'a');grant(team,'b')
    s.clear_budget_hold(pid,'default','用户明确要求不用管额度限制',record_only=True)
    run(s.run(pid))
    assert len(s.runtime.calls)==2 and store.task(pid,'b')['status']=='completed'
    assert store.body(pid)['budget_policy']=='record_only' and not store.body(pid)['paused_scopes']
    assert store.attempts(pid,'a')[0]['result']['usage']['output_tokens']==20
    assert next(e for e in store.events(pid) if e['event_type']=='budget_anomaly')['record_only']
    run(s.run(pid));assert len(s.runtime.calls)==2


def test_record_only_budget_policy_does_not_approve_artifact_gates(team):
    store,r,pid,_,s=team
    install(team,[task(team,'a'),task(team,'b',deps=['a'],gates=['research'])]);grant(team,'a');grant(team,'b')
    s.clear_budget_hold(pid,'default','用户不限制额度',record_only=True);run(s.run(pid))
    assert len(s.runtime.calls)==1 and store.task(pid,'b')['reason']=='APPROVAL_REQUIRED:research'
