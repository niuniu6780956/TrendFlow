import json
import httpx
import pytest
from agent_helpers import make_registry,run
from trendflow.agents import AgentTask,ArtifactInput
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.fixtures import fixture
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask,InputBinding,TeamPlan
from trendflow.collaboration.planning import install_plan
from trendflow.gateway import AgentRouter


def test_4096_is_one_attempt_only_and_reaches_serialized_request(tmp_path):
    r=make_registry(tmp_path);role=r.get('content_reviewer');_,inputs,output=fixture(role)
    # This regression exercises the Chat wire contract independently of production role routing.
    r.gateway.models[role.model_alias].protocol='chat';r.gateway.models[role.model_alias].prompt_json=False
    r.gateway.models[role.model_alias].chat_token_field='max_tokens'
    calls=[]
    def handler(request):
        body=json.loads(request.content);calls.append(body)
        assert body['max_tokens']==4096 and 'max_completion_tokens' not in body
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps(output,ensure_ascii=False)}}],
            'usage':{'prompt_tokens':20,'completion_tokens':50}})
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,transport=httpx.MockTransport(handler)),evidence_source='mock')
    store=CollaborationStore(tmp_path/'state');pid=store.create('Mock review','mock');s=Scheduler(store,runtime)
    try:
        bindings=[]
        for kind,value in inputs.items():
            p=tmp_path/(kind+'.json');p.write_text(json.dumps(value),encoding='utf-8')
            a=s.artifacts.register(pid,p,kind,slot=kind,schema=role.input_schema['properties'][kind],evidence_source='mock')
            bindings.append(InputBinding(artifact_type=kind,artifact_id=a['artifact_id']))
        task=ProductionTask(task_id='review',production_id=pid,role_id=role.role_id,objective='Offline compact review',
            required_artifacts=bindings,expected_artifacts=['content-review.json'],output_budget=2048)
        install_plan(store,r,s.artifacts,pid,TeamPlan(source='mock',tasks=[task]))
        expected=s.preview(pid,'review',single_task=True,attempt_output_budget=4096)
        s.authorize(pid,'review',expected,paid=True);run(s.run_once(pid,'review'));run(s.run_once(pid,'review'))
        assert len(calls)==1 and store.task(pid,'review')['status']=='completed'
        assert store.task(pid,'review')['spec']['output_budget']==2048
        assert s.preview(pid,'review')['output_budget']==2048
        a=store.attempts(pid)[0];folder=store.root/'workspaces'/pid/a['id']/'agents'/a['id']
        proof=json.loads((folder/'request-parameters.json').read_text(encoding='utf-8'))
        assert proof['parameters']['max_tokens']==4096 and proof['checked_before_submission']
        assert a['runtime_receipt']['max_output_tokens']==4096
        for bad in (True,4097,0):
            with pytest.raises(ValueError):s.preview(pid,'review',single_task=True,attempt_output_budget=bad)
        with pytest.raises(ValueError):s.preview(pid,'review',attempt_output_budget=4096)
    finally:store.close()


def test_compact_prompt_preserves_schema_and_evidence_rules(tmp_path):
    r=make_registry(tmp_path);role=r.get('content_reviewer');text=(r.root/role.prompt_path).read_text(encoding='utf-8')
    assert '精简JSON' in text and '每个输入 facts[].id 恰好审核一次' in text
    assert 'source_claim不得升级verified' in text
    _,inputs,out=fixture(role)
    from trendflow.agents.validation import validate_semantics
    from trendflow.agents.base import AgentBlocked
    out['deliverables']['content-review.json']['claims'][0]['quote']='not present in source'
    with pytest.raises(AgentBlocked):validate_semantics(role,out,inputs)
