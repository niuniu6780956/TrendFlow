import asyncio
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
import pytest
from agent_helpers import make_registry,mock_runtime,FakeProvider,run
from trendflow.agents import AgentTask,ArtifactInput
from trendflow.agents.fixtures import fixture
from trendflow.agents.runtime import AgentRuntime
from trendflow.gateway import AgentRouter
from trendflow.gateway.types import Result


@pytest.mark.parametrize('role_id',['chief_director','news_scout','topic_planner','researcher','fact_checker','story_planner','hook_director','head_writer','copy_editor','storyboard_director','motion_designer','asset_researcher','voice_director','editing_director','sound_designer','content_reviewer','audience_reviewer'])
def test_independent_role_runtime_uses_router_and_validates_delivery(tmp_path,role_id):
    r=make_registry(tmp_path);role=r.get(role_id);task,_,output=fixture(role)
    runtime,provider=mock_runtime(r,role,output)
    result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.status=='completed',result.error
    assert result.evidence_source=='mock' and len(provider.calls)==1
    assert result.artifacts and all(Path(a['path']).is_file() for a in result.artifacts)
    assert role.display_name in provider.calls[0].system
    assert not provider.calls[0].tools


def test_claude_unavailable_does_not_block_other_role(tmp_path):
    r=make_registry(tmp_path);m=r.gateway.models['claude_director']
    r.gateway.record(r.gateway.fingerprint(m.alias,m.protocol),{'status':'failed','error':{'category':'upstream_no_available_accounts','http_status':503}})
    role=r.get('chief_director');task,_,out=fixture(role);runtime,p=mock_runtime(r,role,out)
    result=run(runtime.run(task,tmp_path/'claude',allow_paid=True))
    assert result.status=='unavailable' and result.error['code']=='MODEL_UNAVAILABLE' and not p.calls
    role=r.get('hook_director');task,_,out=fixture(role);runtime,p=mock_runtime(r,role,out)
    assert run(runtime.run(task,tmp_path/'gpt',allow_paid=True)).status=='completed'


def test_missing_alias_and_media_evidence_are_explicit(tmp_path):
    r=make_registry(tmp_path);del r.gateway.models['claude_director']
    runtime=AgentRuntime(r,evidence_source='mock')
    assert runtime.availability(r.get('chief_director'))['status']=='unconfigured'
    m=r.gateway.models['gemini_media'];r.gateway.record(r.gateway.fingerprint(m.alias,m.protocol),{'tested':{'text':True}})
    assert runtime.availability(r.get('audiovisual_reviewer'))['code']=='MEDIA_CAPABILITY_NOT_VERIFIED'


def test_explicit_transient_retry_does_not_clear_history_or_disable_other_gates(tmp_path):
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role)
    model=r.gateway.models[role.model_alias];key=r.gateway.fingerprint(model.alias,model.protocol)
    r.gateway.record(key,{'status':'failed','error':{'category':'network_timeout'},'tested':{'text':True}})
    runtime,p=mock_runtime(r,role,out)
    assert runtime.availability(role)['status']=='unavailable'
    result=run(runtime.run(task,tmp_path/'retry',allow_paid=True,retry_unavailable=True))
    assert result.status=='completed' and len(p.calls)==1
    assert r.gateway.state()[key]['error']['category']=='network_timeout'
    assert 'EXPLICIT_SINGLE_RETRY' in result.warnings[0]
    r.gateway.record(key,{'error':{'category':'authentication'}})
    assert runtime.availability(role,retry_transient=True)['status']=='unavailable'
    r.gateway.record(key,{'error':{'category':'network_timeout'},'tested':{'text':True}})
    media=r.get('audiovisual_reviewer');m=r.gateway.models[media.model_alias]
    r.gateway.record(r.gateway.fingerprint(m.alias,m.protocol),{'error':{'category':'network_timeout'},'tested':{'text':True}})
    assert runtime.availability(media,retry_transient=True)['status']=='capability_missing'


def test_no_authorization_means_zero_calls(tmp_path):
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role);runtime,p=mock_runtime(r,role,out)
    result=run(runtime.run(task,tmp_path/'job'))
    assert result.status=='awaiting_authorization' and not p.calls
    assert not (tmp_path/'job/agents'/task.task_id/'attempt.json').exists()


def test_schema_failure_no_published_artifacts_and_no_retry(tmp_path):
    r=make_registry(tmp_path);role=r.get('hook_director');task,_,out=fixture(role);out['deliverables']={}
    runtime,p=mock_runtime(r,role,out);workspace=tmp_path/'job'
    result=run(runtime.run(task,workspace,allow_paid=True))
    assert result.error['code']=='OUTPUT_SCHEMA_INVALID' and not result.artifacts and len(p.calls)==1
    reservation=json.loads((workspace/'agents'/task.task_id/'attempt.json').read_text())
    assert reservation['max_output_tokens']==task.max_output_tokens and len(reservation['sanitized_context_sha256'])==64
    receipt=(workspace/'agents'/task.task_id/'result.json').read_bytes()
    again=run(runtime.run(task,workspace,allow_paid=True))
    assert 'ALREADY_ATTEMPTED' in again.error['code'] and len(p.calls)==1
    assert (workspace/'agents'/task.task_id/'result.json').read_bytes()==receipt


def test_concurrent_same_task_has_one_durable_reservation(tmp_path):
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role)
    seen=asyncio.Event();release=asyncio.Event()
    async def wait(request):seen.set();await release.wait()
    p=FakeProvider(out,wait);runtime=AgentRuntime(r,router=AgentRouter(r.gateway,bindings={role.model_alias:p}),evidence_source='mock')
    async def execute():
        first=asyncio.create_task(runtime.run(task,tmp_path/'job',allow_paid=True));await seen.wait()
        second=await runtime.run(task,tmp_path/'job',allow_paid=True);release.set();return await first,second
    first,second=run(execute())
    assert first.status=='completed' and second.status=='failed' and len(p.calls)==1


def test_known_keys_never_enter_prompt_or_logs(tmp_path):
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role)
    task.objective='Do not expose PRIVATE_UNIT_KEY'
    runtime,p=mock_runtime(r,role,out,secrets=('PRIVATE_UNIT_KEY',));result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.status=='completed'
    assert 'PRIVATE_UNIT_KEY' not in p.calls[0].messages[0]['content']
    for path in (tmp_path/'job/agents').rglob('*'):
        if path.is_file():assert 'PRIVATE_UNIT_KEY' not in path.read_text()


def test_secret_in_output_rejected_before_delivery(tmp_path):
    r=make_registry(tmp_path);role=r.get('topic_planner');task,_,out=fixture(role);out['summary']='PRIVATE_UNIT_KEY'
    runtime,p=mock_runtime(r,role,out,secrets=('PRIVATE_UNIT_KEY',));result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.error['code']=='SENSITIVE_MODEL_OUTPUT_REJECTED' and not result.artifacts
    assert not (tmp_path/'job/agents'/task.task_id/'candidate-output.json').exists()


def test_semantic_failure_keeps_safe_candidate_without_delivering_it(tmp_path):
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,out=fixture(role)
    out['deliverables']['narration.md']='与分段口播正文不同的未通过草稿'
    runtime,p=mock_runtime(r,role,out);workspace=tmp_path/'job'
    result=run(runtime.run(task,workspace,allow_paid=True))
    assert result.error['code']=='NARRATION_SCRIPT_MISMATCH' and not result.artifacts and len(p.calls)==1
    folder=workspace/'agents'/task.task_id
    candidate=json.loads((folder/'candidate-output.json').read_text(encoding='utf-8'))
    assert candidate['validation_status']=='unvalidated_candidate' and candidate['evidence_source']=='mock'
    assert candidate['output']['deliverables']['narration.md']==out['deliverables']['narration.md']
    assert not (folder/'validated').exists() and not (folder/'validated-output.json').exists()


def test_reported_usage_above_request_limit_is_not_hidden(tmp_path):
    r=make_registry(tmp_path);role=r.get('topic_planner');task,_,out=fixture(role)
    class Supplier:
        async def generate(self,request):return Result(structured=out,usage={'input_tokens':10,'output_tokens':9000})
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,bindings={role.model_alias:Supplier()}),evidence_source='mock')
    result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.status=='completed' and result.usage['output_tokens']==9000
    assert any('EXCEEDS_REQUEST_LIMIT' in w for w in result.warnings)


def test_model_tool_calls_are_never_automatically_executed(tmp_path):
    r=make_registry(tmp_path);role=r.get('topic_planner');task,_,out=fixture(role)
    class ToolProvider:
        async def generate(self,request):return Result(text='',tools=[{'name':'shell','arguments':'anything'}])
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,bindings={role.model_alias:ToolProvider()}),evidence_source='mock')
    result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.error['code']=='MODEL_TOOL_CALL_NOT_EXECUTED'


@pytest.mark.parametrize('role_id',['animation_engineer','composition_engineer','qa_engineer'])
def test_three_codex_roles_use_independent_existing_executor_binding(tmp_path,role_id,monkeypatch):
    r=make_registry(tmp_path);role=r.get(role_id);task,_,out=fixture(role);workspace=tmp_path/'job';calls=[]
    class Existing:
        async def generate_text(self,prompt):
            calls.append(prompt);sandbox=workspace/'technical';(sandbox/'src/index.html').write_text('<canvas></canvas>')
            (sandbox/'out/final.mp4').write_bytes(b'explicit-mock-media')
            (sandbox/'qa/check.json').write_text('{"source":"mock"}')
            return Result(text=json.dumps(out,ensure_ascii=False),usage={'input_tokens':1})
    import trendflow.validation,trendflow.production.reviewer
    monkeypatch.setattr(trendflow.validation,'validate_video',lambda *a:{'passed':True,'evidence_source':'mock'})
    monkeypatch.setattr(trendflow.production.reviewer,'technical_review',lambda *a:({'passed':True,'evidence_source':'mock'},{'frames':[]}))
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,bindings={'existing_codex':Existing()}),evidence_source='mock')
    result=run(runtime.run(task,workspace,allow_codex=True))
    assert result.status=='completed',result.error
    assert result.evidence_source=='mock' and len(calls)==1
    assert all('/technical/' in a['path'].replace('\\','/') for a in result.artifacts if a['kind']=='actual_codex_file')


def test_codex_cannot_claim_supervisor_receipt_as_source(tmp_path):
    r=make_registry(tmp_path);role=r.get('animation_engineer');task,_,out=fixture(role)
    out['deliverables']['animation-build-report.json']['source_files']=['../agents/'+task.task_id+'/attempt.json']
    class Existing:
        async def generate_text(self,prompt):return Result(text=json.dumps(out))
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,bindings={'existing_codex':Existing()}),evidence_source='mock')
    result=run(runtime.run(task,tmp_path/'job',allow_codex=True))
    assert result.status=='failed' and result.error['code']=='ARTIFACT_PATH_DENIED'
