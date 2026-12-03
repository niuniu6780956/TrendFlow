"""Offline timeout evidence and one-attempt proposal; no model/price queries or state writes."""
import hashlib
import json
from pathlib import Path
import tempfile
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry,AgentTask
from trendflow.agents.runtime import AgentRuntime
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.provider import HTTPModelProvider
from trendflow.gateway.types import Request
from trendflow.gateway.adapters import payload
from trendflow.gateway.config import atomic_json
from tools.prepare_writer_retry import state_evidence,PID


def main():
    role=AgentRegistry().get('content_reviewer')
    if role.model_family!='DeepSeek':
        raise SystemExit('DeepSeek content_reviewer retry preview retired. Use tools.prepare_claude_review; new route and authorization required.')
    out=ROOT/'reports/collaboration/review-timeout';out.mkdir(parents=True,exist_ok=True)
    store=CollaborationStore(ROOT/'data/collaboration');r=AgentRegistry();runtime=AgentRuntime(r);s=Scheduler(store,runtime)
    try:
        before=state_evidence(store,PID)
        old=store.attempts(PID,'content_reviewer')[-1]
        assert len(store.attempts(PID,'content_reviewer'))==2 and old['id']=='3d848f12690b409db6cc08fa1b664133'
        folder=Path(old['workspace'])/'agents'/old['id']
        role=r.get('content_reviewer');model=r.gateway.models[role.model_alias];provider=r.gateway.providers[model.provider]
        assert model.model_id=='deepseek-v4.1-flash' and model.provider=='relay_5cac7f40' and (model.protocol or provider.protocol)=='chat'
        spec=ProductionTask.model_validate(store.task(PID,'content_reviewer')['spec'])
        assert provider.timeout==60 and spec.timeout==120 and spec.output_budget==2048
        assert not model.prompt_json and model.chat_token_field=='max_tokens'
        diagnosis={'historical_attempt_id':old['id'],'duration_seconds':old['result']['duration'],
            'recorded_error':old['result']['error'],'historical_parameter_receipt':json.loads((folder/'request-parameters.json').read_text(encoding='utf-8')),
            'provider_timeout_configuration':provider.timeout,'outer_timeout_configuration':old['grant']['preview']['timeout'],
            'historical_exception_chain':'unknown; old network_error flattened TimeoutException without persisting subclass/chain',
            'historical_timeout_phase':'unknown (read/connect/write/pool subtype not recorded)',
            'read_timeout_mechanism':'confirmed configured 60s read limit; reproduced only with offline delayed loopback tests',
            'outer_120_assessment':'Record is gateway network_timeout after ~61s, not runtime AGENT_TIMEOUT; does not support normal 120s outer expiration.',
            'relay_hard_timeout':'unknown; no HTTP response/status or upstream trace was obtained',
            'provider_response_available':(folder/'provider-response.json').exists(),
            'cost':'unknown','usage':old['result']['usage'],
            'evidence_hashes':{p.name:file_hash(p) for p in folder.iterdir() if p.is_file()}}
        expected=s.preview(PID,'content_reviewer',single_task=True,next_retry=True,attempt_output_budget=4096,
                           attempt_read_timeout=180,attempt_timeout=240)
        with tempfile.TemporaryDirectory() as temp:
            artifacts,records,_=s._stage(PID,spec,Path(temp))
            task=AgentTask(role_id=spec.role_id,objective=spec.objective,input_artifacts=artifacts,
                max_output_tokens=4096,read_timeout=180,timeout=240,revision_number=spec.revision_number)
            built=runtime.context_builder.build(role,task,Path(temp),'chat')
            system,prompt=runtime.context_builder.prompt(role,task,built,runtime.sanitize)
        request=Request(messages=[{'role':'user','content':prompt}],system=system,schema=role.output_schema,
                        max_tokens=4096,read_timeout=180,allow_paid=True)
        wire=payload('chat',model.model_id,request,model.parameters,provider.custom)
        if model.chat_token_field=='max_tokens':wire['max_tokens']=wire.pop('max_completion_tokens')
        assert wire['max_tokens']==4096 and 'read_timeout' not in wire
        p=HTTPModelProvider(r.gateway,role.model_alias)
        # Inspect timeout construction without opening a client or socket.
        import httpx
        transport=httpx.Timeout(provider.timeout,read=180).as_dict()
        _,dependency_ids=s.inputs_signature(PID,'content_reviewer')
        dependencies=[s.artifacts.verify(PID,aid)[0] for aid in dict.fromkeys(dependency_ids)]
        proposal={'preview_only':True,'authorization_granted':False,'production_id':PID,'task_id':'content_reviewer',
            'expected':expected,'next_attempt':3,'attempt_id':'Allocated atomically only after future authorization and reservation',
            'actual_outbound_parameters':{'method':'POST','url':p.url(),'model':wire['model'],'max_tokens':wire['max_tokens'],
                 'response_format':wire['response_format']['type'],'json_schema_name':wire['response_format']['json_schema']['name'],
                 'json_schema_strict':wire['response_format']['json_schema']['strict'],
                 'schema_sha256':hashlib.sha256(json.dumps(role.output_schema,sort_keys=True).encode()).hexdigest(),
                 'other_wire_parameters':{k:v for k,v in wire.items() if k not in ('model','max_tokens','messages','response_format')},
                 'message_roles':[m['role'] for m in wire['messages']],
                 'messages_sha256':hashlib.sha256(json.dumps(wire['messages'],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
                 'message_utf8_bytes':len(json.dumps(wire['messages'],ensure_ascii=False).encode()),
                 'stream':False},
            'transport_timeouts_seconds':transport,'outer_model_execution_deadline_seconds':240,
            'transport_settings_are_not_wire_JSON':True,
            'unchanged_defaults':{'provider_timeout':provider.timeout,'task_timeout':spec.timeout,'task_output_budget':spec.output_budget},
            'inputs':[{'id':a['artifact_id'],'version':a['version'],'sha256':a['content_hash']} for a in records],
            'bound_inputs_and_dependency_artifacts':[{'id':a['artifact_id'],'type':a['artifact_type'],
                'version':a['version'],'sha256':a['content_hash']} for a in dependencies],
            'max_calls':1,'automatic_retries':0,'media_uploads':0,'upstream_calls':0,'fallbacks':0,'downstream_automatic_execution':False,
            'estimated_cost':'unknown','price_basis':'unknown; no external query','previous_cost':'unknown',
            'risk':'May be billed even on timeout, truncation or validation failure; 4096 is not an absolute billing cap. Relay hard limit unknown.',
            'diagnostic_limit':'Historical read subtype cannot be proven. 180/240 is a tested client-side candidate, not a guarantee about the relay.',
            'future_commands_only':[
                '.venv\\Scripts\\python.exe -m tools.prepare_review_timeout',
                f'.venv\\Scripts\\python.exe -m trendflow production retry-task {PID} content_reviewer --reason "用户新授权：仅审核一次，读取180/外层240，4096输出参数"',
                f'.venv\\Scripts\\python.exe -m trendflow production approve {PID} --grant-file reports/collaboration/review-timeout/grant.draft.json',
                f'.venv\\Scripts\\python.exe -m trendflow production run {PID} --task content_reviewer --once']}
        assert before==state_evidence(store,PID),'Offline preparation mutated production'
        verification={'production_state_unchanged':True,'model_calls':0,'authorization_granted':False,
            'attempts_before':len(before['attempts']),'attempts_after':len(store.attempts(PID)),
            'production_evidence_sha256':hashlib.sha256(json.dumps(before,sort_keys=True).encode()).hexdigest()}
        atomic_json(out/'diagnosis.json',diagnosis);atomic_json(out/'preview.json',proposal)
        atomic_json(out/'verification.json',verification)
        atomic_json(out/'grant.draft.json',[{'expected':expected,'paid':True,'retry_transient':True}])
        (out/'preview.md').write_text('# DeepSeek超时专项单次预览（未授权）\n\n```json\n'+json.dumps(proposal,ensure_ascii=False,indent=2)+'\n```\n',encoding='utf-8')
        print(json.dumps({'historical_phase':'unknown','candidate_read_seconds':180,'candidate_outer_seconds':240,
            'transport_timeouts':transport,'max_tokens':4096,'model_calls':0,'state_unchanged':True,'preview':str(out/'preview.json')},ensure_ascii=False))
    finally:store.close()


if __name__=='__main__':main()
