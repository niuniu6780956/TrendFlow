import copy
import json
import pytest
from agent_helpers import make_registry,mock_runtime,run
from trendflow.agents.fixtures import fixture
from trendflow.agents.base import AgentBlocked
from trendflow.agents.validation import validate_semantics
from trendflow.agents.writer_diagnostics import writer_diff
from test_collaboration import team,task,install,grant


@pytest.mark.parametrize('change',['valid','character','punctuation','omit','reverse','polish','space','newline','empty','fact'])
def test_strict_writer_contract_and_diagnostic(tmp_path,change):
    role=make_registry(tmp_path).get('head_writer');_,inputs,out=fixture(role)
    parts=[{'id':'P1','text':'这是第一段。','fact_ids':['F1'],'purpose':'开场'},
           {'id':'P2','text':'这是第二段。','fact_ids':['F1'],'purpose':'推进'}]
    out['deliverables']['script.json']['segments']=parts
    out['deliverables']['narration.md']='这是第一段。\n这是第二段。'
    if change=='character':out['deliverables']['narration.md']=out['deliverables']['narration.md'].replace('一','三')
    if change=='punctuation':out['deliverables']['narration.md']=out['deliverables']['narration.md'].replace('。','！',1)
    if change=='omit':out['deliverables']['narration.md']='这是第一段。'
    if change=='reverse':out['deliverables']['narration.md']='这是第二段。\n这是第一段。'
    if change=='polish':out['deliverables']['narration.md']+='她的故事令人惊叹。'
    if change=='space':out['deliverables']['narration.md']=out['deliverables']['narration.md'].replace('第一','第 一')
    if change=='newline':out['deliverables']['narration.md']=out['deliverables']['narration.md'].replace('\n','\\n')
    if change=='empty':out['deliverables']['narration.md']=''
    if change=='fact':parts[0]['fact_ids']=['invented']
    before=copy.deepcopy(out)
    if change=='valid':assert validate_semantics(role,out,inputs)['semantic_checks_passed'] and writer_diff(out)['passed']
    else:
        with pytest.raises(AgentBlocked):validate_semantics(role,out,inputs)
        if change!='fact':
            diff=writer_diff(out);assert not diff['passed'] and diff['first_difference_index']>=0
            assert diff['paragraph_order_changed']==(change=='reverse')
    assert out==before


def test_schema_failure_keeps_original_and_candidate_without_publish(tmp_path):
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role)
    del out['deliverables']['script.json']['segments']
    runtime,p=mock_runtime(r,role,out);workspace=tmp_path/'job';result=run(runtime.run(task,workspace,allow_paid=True))
    folder=workspace/'agents'/task.task_id
    assert result.error['code']=='OUTPUT_SCHEMA_INVALID' and not result.artifacts
    assert json.loads((folder/'candidate-output.json').read_text(encoding='utf-8'))['output']==out
    assert json.loads((folder/'original-response.json').read_text(encoding='utf-8'))['response']['structured']==out
    assert not (folder/'validated-output.json').exists() and len(p.calls)==1


def single_grant(team,tid):
    store,r,pid,_,s=team
    return s.authorize(pid,tid,s.preview(pid,tid,single_task=True),paid=True)


def test_single_task_stops_with_downstream_granted(team):
    store,r,pid,_,s=team;install(team,[task(team,'a'),task(team,'b',deps=['a'])])
    single_grant(team,'a');grant(team,'b')
    run(s.run_once(pid,'a'));run(s.run_once(pid,'a'))
    assert len(s.runtime.calls)==1 and store.task(pid,'a')['status']=='completed'
    assert store.task(pid,'b')['status']=='pending' and not store.attempts(pid,'b')


def test_single_grant_cannot_be_consumed_by_regular_run(team):
    store,r,pid,_,s=team;install(team,[task(team)]);single_grant(team,'hook')
    run(s.run(pid));assert not s.runtime.calls
    run(s.run_once(pid,'hook'));assert len(s.runtime.calls)==1


def test_single_task_failure_and_crash_do_not_resubmit(team):
    store,r,pid,_,s=team;install(team,[task(team)]);single_grant(team,'hook')
    prepared=s._ready(pid,store.task(pid,'hook'),single_task=True);attempt=s._reserve(pid,prepared)
    run(s.run_once(pid,'hook'));assert store.task(pid,'hook')['status']=='interrupted' and not s.runtime.calls
    assert store.attempts(pid)[0]['id']==attempt['id']


def test_preview_does_not_change_state_and_binds_actual_inputs(team):
    store,r,pid,seeds,s=team;install(team,[task(team)])
    before=store.snapshot(pid);events=store.events(pid)
    expected=s.preview(pid,'hook',single_task=True,next_retry=True)
    assert expected['inputs_signature']==s.inputs_signature(pid,'hook')[0]
    assert store.snapshot(pid)==before and store.events(pid)==events and not s.runtime.calls
    single_grant(team,'hook')
    s.artifacts.verify(pid,seeds['facts'])[1].write_text('[]')
    run(s.run_once(pid,'hook'));assert not s.runtime.calls


def test_no_authorization_no_request_and_mock_store_isolation(team,tmp_path):
    store,r,pid,seeds,s=team;install(team,[task(team)])
    run(s.run_once(pid,'hook'));assert not s.runtime.calls
    real=store.create('real production','staged');a,p=s.artifacts.verify(pid,seeds['brief'])
    with pytest.raises(ValueError):s.artifacts.register(real,p,'brief',slot='brief',validated=True,evidence_source='mock')
    with pytest.raises(ValueError):run(s.run_once(real,'hook'))
    assert not store.artifacts(real)


def test_single_request_overage_is_failed_without_publishing(team):
    store,r,pid,_,s=team;t=task(team);t.output_budget=10;install(team,[t]);single_grant(team,'hook')
    s.clear_budget_hold(pid,'default','historical user policy',record_only=True)
    run(s.run_once(pid,'hook'));run(s.run_once(pid,'hook'))
    assert len(s.runtime.calls)==1 and store.task(pid,'hook')['status']=='failed'
    assert store.task(pid,'hook')['reason']['code']=='ONE_SHOT_USAGE_EXCEEDS_REQUEST_LIMIT'
    assert not store.task(pid,'hook')['artifact_ids']


def test_raw_provider_response_survives_gateway_schema_failure(tmp_path):
    import httpx
    from trendflow.agents.runtime import AgentRuntime
    from trendflow.gateway import AgentRouter
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role)
    raw={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'{"deliverables":{}}'}]}}]}
    calls=[]
    def handler(request):calls.append(request);return httpx.Response(200,json=raw)
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,transport=httpx.MockTransport(handler)),evidence_source='mock')
    workspace=tmp_path/'job';result=run(runtime.run(task,workspace,allow_paid=True))
    saved=json.loads((workspace/'agents'/task.task_id/'provider-response.json').read_text(encoding='utf-8'))
    assert json.loads(saved['body'])==raw and saved['validation_status']=='unvalidated_response'
    assert len(calls)==1 and result.status=='failed' and not result.artifacts


def test_cli_can_import_reviewed_scope_metadata_but_rejects_credentials(team,tmp_path):
    from trendflow.collaboration.cli import read,run as cli_run
    from types import SimpleNamespace
    store,r,pid,_,s=team;install(team,[task(team)])
    from trendflow.gateway import Registry
    r.gateway=Registry(r.path.parent)  # Match CLI's persisted configuration types.
    value=[{'expected':s.preview(pid,'hook',single_task=True),'paid':True}]
    path=tmp_path/'grant.json';path.write_text(json.dumps(value),encoding='utf-8')
    assert read(path)==value
    args=SimpleNamespace(data_dir=str(store.root),config_dir=str(r.path.parent),production_action='approve',
        production_id=pid,preview_task=None,grant_file=str(path))
    result=cli_run(args)
    assert result[0]['preview']==value[0]['expected'] and not s.runtime.calls
    for bad in ({'authorization':'Bearer fake'}, {'api_key':'fake'}, {'authorization_scope':'contains spaces'}):
        path.write_text(json.dumps(bad),encoding='utf-8')
        with pytest.raises(ValueError):read(path)
