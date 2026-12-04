"""Mock-only migration boundaries. No external model or production state is used."""
import copy
import json
import httpx
import pytest
from agent_helpers import make_registry,run
from trendflow.agents.fixtures import fixture
from trendflow.agents.runtime import AgentRuntime
from trendflow.gateway import AgentRouter
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask,InputBinding,TeamPlan
from trendflow.collaboration.planning import install_plan


def prepare(tmp_path,mode):
    r=make_registry(tmp_path)
    r.assign('content_reviewer','claude_sonnet_55')
    role=r.get('content_reviewer');_,inputs,output=fixture(role);calls=[]
    def handler(request):
        wire=json.loads(request.content);calls.append(wire)
        assert request.url.path=='/v1/messages' and wire['max_tokens']==2048
        assert 'response_format' not in wire and 'Return only JSON matching this schema:' in wire['messages'][-1]['content']
        data=copy.deepcopy(output)
        if mode=='quote':data['deliverables']['content-review.json']['claims'][0]['quote']='NOT_IN_SOURCE'
        if mode=='upgrade':data['deliverables']['content-review.json']['claims'][0]['verdict']='verified'
        if mode=='schema':del data['deliverables']['content-review.json']['claims']
        if mode=='timeout':raise httpx.ReadTimeout('synthetic offline delay')
        return httpx.Response(200,json={'type':'message','stop_reason':'max_tokens' if mode=='truncated' else 'end_turn',
            'content':[{'type':'text','text':'invalid JSON' if mode=='json' else json.dumps(data)}],
            'usage':{'input_tokens':1,'output_tokens':2}})
    rt=AgentRuntime(r,router=AgentRouter(r.gateway,transport=httpx.MockTransport(handler)),evidence_source='mock')
    store=CollaborationStore(tmp_path/'state');pid=store.create('C2 isolated','mock');s=Scheduler(store,rt);bindings=[]
    for kind,value in inputs.items():
        p=tmp_path/(kind+'.json');p.write_text(json.dumps(value),encoding='utf-8')
        a=s.artifacts.register(pid,p,kind,slot=kind,schema=role.input_schema['properties'][kind],evidence_source='mock')
        bindings.append(InputBinding(artifact_type=kind,artifact_id=a['artifact_id']))
    spec=ProductionTask(task_id='review',production_id=pid,role_id='content_reviewer',objective='Offline review only',
        required_artifacts=bindings,expected_artifacts=['content-review.json'],output_budget=2048,timeout=120)
    upstream=spec.model_copy(update={'task_id':'upstream'})
    install_plan(store,r,s.artifacts,pid,TeamPlan(source='mock',tasks=[upstream,spec]))
    return store,r,pid,s,calls


@pytest.mark.parametrize('mode',['success','json','schema','quote','upgrade','truncated','timeout'])
def test_single_claude_review_never_retries_or_dispatches_upstream(tmp_path,mode):
    store,r,pid,s,calls=prepare(tmp_path,mode)
    try:
        original=store.task(pid,'upstream');preview=s.preview(pid,'review',single_task=True)
        s.authorize(pid,'review',preview,paid=True);run(s.run_once(pid,'review'));run(s.run_once(pid,'review'))
        assert len(calls)==1 and len(store.attempts(pid))==1
        assert store.task(pid,'upstream')==original and not store.attempts(pid,'upstream')
        task=store.task(pid,'review');a=store.attempts(pid)[0]
        from pathlib import Path
        folder=Path(a['workspace'])/'agents'/a['id']
        assert (folder/'attempt.json').is_file() and (folder/'result.json').is_file()
        if mode=='success':assert task['status']=='completed' and task['artifact_ids']
        else:
            assert task['status']!='completed' and not task['artifact_ids']
            if mode!='timeout':assert (folder/'provider-response.json').is_file()
            if mode in ('quote','upgrade'):assert (folder/'candidate-output.json').is_file()
            # Gateway validates Schema before runtime parses a candidate; retain HTTP body instead.
            if mode=='schema':assert not (folder/'candidate-output.json').exists()
    finally:store.close()


def test_old_deepseek_grant_cannot_authorize_or_run_claude(tmp_path):
    store,r,pid,s,calls=prepare(tmp_path,'success')
    try:
        original=r.get('content_reviewer')
        r.roles['content_reviewer']=original.model_copy(update={'model_family':'DeepSeek','model_alias':'deepseek_reviewer'})
        old=s.preview(pid,'review',single_task=True);s.authorize(pid,'review',old,paid=True)
        r.roles['content_reviewer']=original
        with pytest.raises(ValueError):s.authorize(pid,'review',old,paid=True)
        run(s.run_once(pid,'review'));assert not calls and not store.attempts(pid)
        assert store.task(pid,'review')['status']=='awaiting_authorization'
    finally:store.close()
