"""C.2 offline evidence and blocked Claude preview. Never authorizes or runs a task."""
import hashlib
import json
from pathlib import Path
import tempfile
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry,AgentTask
from trendflow.agents.runtime import AgentRuntime
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json
from trendflow.gateway.provider import HTTPModelProvider
from trendflow.gateway.adapters import payload
from trendflow.gateway.types import Request
from tools.prepare_writer_retry import PID,state_evidence


def prepare():
    store=CollaborationStore(ROOT/'data/collaboration');r=AgentRegistry();s=Scheduler(store,AgentRuntime(r))
    try:
        before=state_evidence(store,PID);role=r.get('content_reviewer');model=r.gateway.models[role.model_alias]
        p=r.gateway.providers[model.provider];protocol=model.protocol or p.protocol
        assert len(store.attempts(PID,'content_reviewer'))==3,'Review history changed; inspect before preparing'
        spec=ProductionTask.model_validate(store.task(PID,'content_reviewer')['spec'])
        old=store.attempts(PID,'content_reviewer')
        historical=[]
        for a in old:
            assert a['grant']['preview']['model']['actual_model_id']=='deepseek-v4.1-flash'
            folder=Path(a['workspace'])/'agents'/a['id']
            assert all((folder/f).is_file() for f in ('attempt.json','result.json','events.jsonl'))
            historical.append({'id':a['id'],'number':a['number'],'status':a['status'],'error':a['result']['error'],
                'usage':a['result']['usage'],'files':{f.name:file_hash(f) for f in folder.iterdir() if f.is_file()}})
        expected_frozen={'25cc962ea69f4103ae3a08d15a1b47b1':'dcdc9f4ed89b507e38f69e96fa0d7cb374479a62addb7a24c68e3919c0223281',
            'b5dc87391de14dc8b9407df317dfaaff':'e84c0f7892f7603771a76c726669d753489f816d7112d22824c618ddbbb0a913',
            'cbf489013b5c4051be21acb2e7cae3bd':'e931c34f6036085a666a7edaa6c79c8d51ce172c1c7b8df20da9699988f325c5'}
        frozen=[]
        for aid,digest in expected_frozen.items():
            a,path=s.artifacts.verify(PID,aid);assert file_hash(path)==digest and a['version']==1
            if a['artifact_type'] in ('script.json','narration.md'):assert a['frozen'] is True
            frozen.append({'id':aid,'type':a['artifact_type'],'version':a['version'],'sha256':digest,'frozen':a.get('frozen')})
        current=s.preview(PID,'content_reviewer',single_task=True,next_retry=True)
        evidence=json.loads((ROOT/'docs/collaboration/c1/sonnet-channel-retest-2/verification.json').read_text(encoding='utf-8'))
        blockers=[]
        if sum(x.model_alias==role.model_alias for x in r.roles.values())!=1:blockers.append('CONTENT_REVIEW_ALIAS_SHARED_WITH_FACT_CHECKER')
        if model.model_id!='claude-sonnet-5-5':blockers.append('TARGET_MODEL_ID_MISMATCH')
        if evidence['current_fingerprint']==r.gateway.fingerprint(model.alias,protocol) and evidence['http_status']==503:
            blockers.append('CURRENT_TARGET_ROUTE_LAST_REAL_RESULT_503_NO_ACCOUNTS')
        # Historical success cannot authorize a new call. This prep does not probe route health.
        state=r.gateway.state().get(r.gateway.fingerprint(model.alias,protocol),{})
        if not (state.get('status')=='inference_passed' and state.get('tested',{}).get('json') is True):
            blockers.append('TARGET_ROUTE_JSON_NOT_REAL_VERIFIED')
        with tempfile.TemporaryDirectory() as directory:
            inputs,records,_=s._stage(PID,spec,Path(directory))
            task=AgentTask(role_id=role.role_id,objective=spec.objective,input_artifacts=inputs,max_output_tokens=spec.output_budget,timeout=spec.timeout)
            built=s.runtime.context_builder.build(role,task,Path(directory),protocol)
            system,prompt=s.runtime.context_builder.prompt(role,task,built,s.runtime.sanitize)
        request=Request(messages=[{'role':'user','content':prompt}],system=system,max_tokens=spec.output_budget,allow_paid=True)
        # Mirror explicit Anthropic prompt-JSON mode while keeping original output Schema.
        assert protocol=='anthropic' and model.prompt_json
        request.messages.append({'role':'user','content':'Return only JSON matching this schema: '+json.dumps(role.output_schema)})
        wire=payload(protocol,model.model_id,request,model.parameters,p.custom)
        assert wire['max_tokens']==spec.output_budget and 'response_format' not in wire
        _,ids=s.inputs_signature(PID,'content_reviewer')
        bindings=[s.artifacts.verify(PID,aid)[0] for aid in dict.fromkeys(ids)]
        report={'stage':'V0.5.5-C.2 preparation','preview_only':True,'authorization_granted':False,'execution_ready':False,
            'blockers':blockers,'production_id':PID,'task_id':'content_reviewer','next_attempt_if_authorized':4,
            'current_alias':role.model_alias,'proposed_independent_alias':'claude_content_reviewer','independent_alias_configured':False,
            'target_model_id':'claude-sonnet-5-5','actual_current_model_id':model.model_id,'provider':model.provider,'protocol':protocol,
            'current_binding_candidate_not_grant':current,'request_candidate':{'method':'POST','endpoint':HTTPModelProvider(r.gateway,role.model_alias).url(),
                'model':wire['model'],'max_tokens':wire['max_tokens'],'json_mode':'explicit prompt JSON, local original Schema and evidence validation',
                'native_response_format':False,'schema_sha256':hashlib.sha256(json.dumps(role.output_schema,sort_keys=True).encode()).hexdigest(),
                'message_sha256':hashlib.sha256(json.dumps(wire,sort_keys=True).encode()).hexdigest()},
            'transport_seconds':{'connect':p.timeout,'read':p.timeout,'write':p.timeout,'pool':p.timeout,'outer_task':spec.timeout},
            'parameter_basis':'Candidate uses existing task 2048 output and 120s deadline, current provider 60s. No inherited DeepSeek one-shot 4096/180/240. Final budgets require route confirmation and new preview.',
            'inputs':[{'id':a['artifact_id'],'type':a['artifact_type'],'version':a['version'],'sha256':a['content_hash']} for a in bindings],
            'frozen_artifacts':frozen,'deepseek_attempts':historical,'old_grants_valid_for_claude':False,
            'old_model_binding_differs':all(a['grant']['preview']['model']!=current['model'] for a in old),
            'production_state_unchanged':before==state_evidence(store,PID),
            'production_evidence_sha256':hashlib.sha256(json.dumps(before,sort_keys=True).encode()).hexdigest(),
            'max_calls':1,'automatic_retries':0,'media_uploads':0,'upstream_calls':0,'fallbacks':0,'model_calls_this_round':0,
            'estimated_input_tokens':'unknown','estimated_cost':'unknown','fees_risk':'Failures may be billed; request output parameter is not a billing cap.',
            'safe_command':'.venv\\Scripts\\python.exe -m tools.prepare_claude_review',
            'execution_command_reference_only':f'.venv\\Scripts\\python.exe -m trendflow production run {PID} --task content_reviewer --once',
            'execution_command_blocked':True,'grant_file_generated':False,
            'required_before_execution':['Confirm exact target route availability without substituting dot-ID or other models',
                'Configure dedicated review alias without changing fact_checker or other roles',
                'Regenerate complete preview with final route, limits and input hashes',
                'Obtain new explicit one-attempt authorization, then explicit retry-task and exact grant; do not use old drafts'],
            'stop_on':['timeout','truncation','JSON or Schema failure','evidence or contract failure'],
            'publish_only':'Complete response passing all original validators; keep candidate/receipts on failure; no fallback or retry; C acceptance remains pending; no D'}
        assert report['production_state_unchanged']
        return report
    finally:store.close()


def main():
    report=prepare();out=ROOT/'reports/collaboration/claude-review-c2';out.mkdir(parents=True,exist_ok=True)
    atomic_json(out/'preview.blocked.json',report)
    atomic_json(ROOT/'reports/collaboration/DEEPSEEK_REVIEW_RETIRED.json',{
        'task_id':'content_reviewer','production_id':PID,'deepseek_retry_plans':'retired by user C.2 instruction',
        'historical_drafts':'evidence only; do not import','old_grants':'invalid for changed Claude binding',
        'new_authorization_created':False,'replacement_preview':'claude-review-c2/preview.blocked.json'})
    print(json.dumps({'execution_ready':False,'blockers':report['blockers'],'model_calls':0,'production_unchanged':report['production_state_unchanged'],'preview':str(out/'preview.blocked.json')},ensure_ascii=False))


if __name__=='__main__':main()
