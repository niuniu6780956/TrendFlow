import asyncio,copy,json
from types import SimpleNamespace
import httpx,jsonschema,pytest
from agent_helpers import make_registry,run,mock_runtime
from trendflow.gateway import HTTPModelProvider,Request,AgentRouter
from trendflow.gateway.structured import gemini_json
from trendflow.gateway.security import GatewayError
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.fixtures import fixture


@pytest.mark.parametrize('text',['{"a":1}','```json\n{"a":1}\n```',' \r\n```JSON\r\n{"a":1}\r\n```  '])
def test_single_complete_json_fence_or_plain_json(text):assert gemini_json(text)=={'a':1}


@pytest.mark.parametrize('text',['Explanation\n```json\n{}\n```','```json\n{}\n```\nDone','```json\n{}\n```\n```json\n{}\n```',
    '{} {}','```json\n{"a":1','```python\n{}\n```','```\n{}\n```','{"a":NaN}','{"a":Infinity}','{"a":1e999}','{"a":1,"a":2}','{"nested":{"a":1,"a":2}}','{"a":1,}'])
def test_rejects_extra_duplicate_truncated_non_json_or_nonfinite_content(text):
    with pytest.raises(ValueError):gemini_json(text)


@pytest.mark.parametrize('mode',['valid','schema','upgrade','quote','truncated'])
def test_gemini_fence_still_requires_original_role_and_evidence_validation(tmp_path,mode):
    r=make_registry(tmp_path);role=r.get('content_reviewer');model=r.gateway.models[role.model_alias]
    model.protocol='gemini';model.prompt_json=True
    task,_,output=fixture(role)
    if mode=='schema':del output['deliverables']['content-review.json']['claims']
    if mode=='upgrade':output['deliverables']['content-review.json']['claims'][0]['verdict']='verified'
    if mode=='quote':output['deliverables']['content-review.json']['claims'][0]['quote']='Not a source quote'
    text='```json\n'+json.dumps(output)+'\n```';calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(200,json={'candidates':[{'finishReason':'MAX_TOKENS' if mode=='truncated' else 'STOP','content':{'parts':[{'text':text}]}}]})
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,transport=httpx.MockTransport(handler)),evidence_source='mock')
    result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert len(calls)==1
    if mode=='valid':assert result.status=='completed' and result.validation_result['passed']
    else:assert result.status!='completed' and not result.artifacts


def test_non_gemini_protocol_does_not_gain_fence_compatibility(tmp_path):
    r=make_registry(tmp_path)
    body={'choices':[{'finish_reason':'stop','message':{'content':'```json\n{"a":1}\n```'}}]}
    p=HTTPModelProvider(r.gateway,'gpt_planner',transport=httpx.MockTransport(lambda _:httpx.Response(200,json=body)))
    with pytest.raises(GatewayError):run(p.generate(Request(messages=[{'role':'user','content':'offline'}],schema={'type':'object'},allow_paid=True)))


def test_root_structure_is_checked_by_schema_not_fence_repair(tmp_path):
    r=make_registry(tmp_path)
    body={'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'```json\nnull\n```'}]}}]}
    p=HTTPModelProvider(r.gateway,'gemini_writer',transport=httpx.MockTransport(lambda _:httpx.Response(200,json=body)))
    with pytest.raises(GatewayError):run(p.generate(Request(messages=[{'role':'user','content':'offline'}],schema={'type':'object'},allow_paid=True)))


def test_workspace_routing_category_is_retained_without_exception_text(tmp_path):
    from trendflow.app_server import ExecutionError
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,output=fixture(role)
    runtime,p=mock_runtime(r,role,output)
    def fail(_):raise ExecutionError('workspace routing discovery timed out PRIVATE_EXCEPTION_TEXT')
    p.callback=fail;result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.error=={'code':'HOST_EXECUTION_FAILED','category':'workspace_routing'}
    assert 'PRIVATE_EXCEPTION_TEXT' not in json.dumps(result.model_dump())
