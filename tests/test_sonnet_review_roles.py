"""Offline Anthropic transport and unchanged review gates; never contacts a model."""
import json
import httpx
import pytest
from agent_helpers import make_registry,run
from trendflow.agents.fixtures import fixture
from trendflow.agents.runtime import AgentRuntime
from trendflow.gateway import AgentRouter


@pytest.mark.parametrize('role_id',['fact_checker','content_reviewer'])
@pytest.mark.parametrize('bad_quote',[False,True])
def test_sonnet_review_alias_uses_anthropic_and_retains_evidence_gate(tmp_path,role_id,bad_quote):
    registry=make_registry(tmp_path)
    if role_id=='content_reviewer':
        registry.assign(role_id,'claude_sonnet_55')
        registry.roles[role_id]=registry.get(role_id).model_copy(update={'model_family':'Claude'})
    role=registry.get(role_id)
    assert role.model_alias=='claude_sonnet_55' and role.model_family=='Claude'
    model=registry.gateway.models[role.model_alias];model.model_id='claude-sonnet-5-5'
    task,_,output=fixture(role)
    filename='fact-check-report.json' if role_id=='fact_checker' else 'content-review.json'
    if bad_quote:output['deliverables'][filename]['claims'][0]['quote']='ABSENT_FROM_REGISTERED_EVIDENCE'
    calls=[]
    def handle(request):
        wire=json.loads(request.content);calls.append(wire)
        assert request.url.path=='/v1/messages'
        assert wire['model']=='claude-sonnet-5-5' and wire['max_tokens']==task.max_output_tokens
        assert 'response_format' not in wire and 'Return only JSON matching this schema:' in wire['messages'][-1]['content']
        return httpx.Response(200,json={'type':'message','stop_reason':'end_turn',
            'content':[{'type':'text','text':json.dumps(output,ensure_ascii=False)}],
            'usage':{'input_tokens':1,'output_tokens':2}})
    runtime=AgentRuntime(registry,router=AgentRouter(registry.gateway,transport=httpx.MockTransport(handle)),evidence_source='mock')
    result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert len(calls)==1 and result.evidence_source=='mock'
    if bad_quote:
        assert result.status=='failed' and result.error['code']=='QUOTE_NOT_IN_SOURCE' and not result.artifacts
    else:
        assert result.status=='completed' and result.validation_result['passed'] and result.artifacts
