"""Offline C.1 evidence/preview. Never authorizes, retries, runs or modifies production state."""
import hashlib
import json
from pathlib import Path
import tempfile
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.base import AgentTask
from trendflow.agents.validation import validate_semantics
from trendflow.agents.writer_diagnostics import writer_diff
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json

PID='39f058e1af684dc993da664c228b3684'


def state_evidence(store,pid):
    return {'production':store.snapshot(pid),'tasks':store.tasks(pid),'artifacts':store.artifacts(pid),
            'attempts':store.attempts(pid),'events':store.events(pid,limit=10000),
            'grants':[dict(r) for r in store.db.execute('SELECT * FROM grants WHERE pid=? ORDER BY task,number',(pid,))],
            'files':{str(p.relative_to(store.root)):file_hash(p) for a in store.attempts(pid)
                     for p in Path(a['workspace']).rglob('*') if p.is_file()}}


def prepare(store,registry,pid):
    runtime=AgentRuntime(registry);scheduler=Scheduler(store,runtime)
    before=state_evidence(store,pid);task=store.task(pid,'head_writer');spec=ProductionTask.model_validate(task['spec'])
    last=store.attempts(pid,'head_writer')[-1];folder=Path(last['workspace'])/'agents'/last['id']
    candidate=folder/'candidate-output.json';raw=folder/'original-response.json'
    replay={'historical_attempt_id':last['id'],'task_id':last['task_id'],'runtime_task_id':last['id'],
        'role_id':spec.role_id,'actual_model_id':last['result']['actual_model_id'],
        'provider_and_protocol':last['grant']['preview']['model'],
        'request_parameters':{'max_tokens':last['grant']['preview']['output_budget'],
                              'task_timeout':last['grant']['preview']['timeout']},
        'usage':last['result']['usage'],'billing_status':'unknown','error':last['result']['error'],
        'candidate_exists':candidate.exists(),'original_response_exists':raw.exists(),
        'receipt_sha256':file_hash(folder/'attempt.json'),'result_sha256':file_hash(folder/'result.json'),
        'response_completeness':'Schema passed according to historical error path; full contents unavailable',
        'reproduced':False,'difference':{'segment_id':None,'json_text':None,'markdown_text':None,'first_difference_index':None,
        'characters':None,'punctuation_space_newline_changes':'unknown','paragraph_order_changed':'unknown'},
        'evidence_gap':'No historical raw/candidate payload retained; cannot reproduce exact mismatch or invent text.'}
    if candidate.exists():
        payload=json.loads(candidate.read_text(encoding='utf-8'));replay['candidate_sha256']=file_hash(candidate)
        if 'output' in payload:
            # Run the unchanged formal validator with actual bounded inputs.
            with tempfile.TemporaryDirectory() as temp:
                _,_,inputs=scheduler._stage(pid,spec,Path(temp))
            try:validate_semantics(registry.get(spec.role_id),payload['output'],inputs);replay['formal_result']='passed'
            except Exception as exc:replay['formal_result']=getattr(exc,'code',type(exc).__name__)
            replay.update(reproduced=True,difference=writer_diff(payload['output']))
    preview=scheduler.preview(pid,'head_writer',single_task=True,next_retry=True)
    inputs=[]
    for b in spec.required_artifacts:
        a,_,_=scheduler.artifacts.resolve(pid,b)
        inputs.append({'input_type':b.artifact_type,'artifact_id':a['artifact_id'],'version':a['version'],
            'sha256':a['content_hash'],'creator_role':a['creator_role'],'selection':b.select,'fields':b.fields})
    with tempfile.TemporaryDirectory() as temp:
        artifacts,_,_=scheduler._stage(pid,spec,Path(temp))
        agent_task=AgentTask(role_id=spec.role_id,objective=spec.objective,input_artifacts=artifacts,
            max_output_tokens=spec.output_budget,timeout=spec.timeout,revision_number=spec.revision_number)
        built=runtime.context_builder.build(registry.get(spec.role_id),agent_task,Path(temp),preview['model']['protocol'])
        system,prompt=runtime.context_builder.prompt(registry.get(spec.role_id),agent_task,built,runtime.sanitize)
        byte_bound=len((system+prompt).encode())+len(json.dumps(registry.get(spec.role_id).output_schema).encode())+256
    commands=[f'.venv\\Scripts\\python.exe -m trendflow production retry-task {pid} head_writer --reason "用户新授权：仅主编剧单次真实重试"',
        f'.venv\\Scripts\\python.exe -m trendflow production approve {pid} --grant-file reports/collaboration/gemini-writer-single-grant.draft.json',
        f'.venv\\Scripts\\python.exe -m trendflow production run {pid} --task head_writer --once']
    proposal={'authorization_granted':False,'preview_only':True,'production_id':pid,'task_id':spec.task_id,
        'scope':'原已确认20秒开场的解说稿','expected':preview,'inputs':inputs,
        'next_attempt':{'number':preview['attempt_number'],'attempt_id':'UUID allocated atomically by host at reservation; not reserved by preview'},
        'limits':{'requests':1,'automatic_retries':0,'fallbacks':0,'media_uploads':0,'GPT':0,'DeepSeek':0,'Claude':0,'MiniMax':0,'new_Codex':0,'downstream_execution':False},
        'provider_timeout':registry.gateway.providers[preview['model']['provider']].timeout,
        'task_timeout':spec.timeout,'max_output_tokens':spec.output_budget,
        'estimated_input_tokens':'unknown','local_context_utf8_byte_bound':byte_bound,
        'estimated_output_tokens':{'minimum':0,'requested_maximum':spec.output_budget},
        'pricing_source':'unknown; no external pricing lookup','expected_cost':'unknown','previous_failure_cost':'unknown',
        'risk':'Request may be billed even after timeout/validation failure; max_tokens is not an absolute billing cap.',
        'requires_user_authorization':'New explicit one-task/one-attempt permission bound to this preview. Existing downstream grants are not consumed.',
        'future_commands_only':commands,
        'gates':['Gate 1 offline verification','Gate 2 new explicit authorization','Gate 3 genuine writer validation',
                 'Gate 4 downstream preview','Gate 5 separate downstream authorization','Gate 6 C teamwork acceptance; D still requires confirmation']}
    after=state_evidence(store,pid)
    assert before==after,'Offline preview changed real production evidence'
    return replay,proposal,{'real_state_unchanged':True,'production_evidence_sha256':hashlib.sha256(json.dumps(before,sort_keys=True).encode()).hexdigest(),
        'hook_artifacts':[a for a in before['artifacts'] if a['creator_task_id']=='hook_director'],
        'model_requests':0,'paid_retries':0,'media_uploads':0}


def main():
    out=ROOT/'reports/collaboration';out.mkdir(parents=True,exist_ok=True)
    store=CollaborationStore(ROOT/'data/collaboration')
    try:replay,proposal,state=prepare(store,AgentRegistry(),PID)
    finally:store.close()
    atomic_json(out/'writer-c1-replay.json',replay);atomic_json(out/'writer-c1-state-check.json',state)
    atomic_json(out/'gemini-writer-retry-preview.json',proposal)
    atomic_json(out/'gemini-writer-single-grant.draft.json',[{'expected':proposal['expected'],'paid':True}])
    (out/'gemini-writer-retry-preview.md').write_text('# Gemini 主编剧单次重试预览（未授权）\n\n```json\n'+json.dumps(proposal,ensure_ascii=False,indent=2)+'\n```\n\n未来授权后才可执行：\n\n```powershell\n'+'\n'.join(proposal['future_commands_only'])+'\n```\n',encoding='utf-8')
    print(json.dumps({'replay':replay,'preview_path':str(out/'gemini-writer-retry-preview.json'),'state_unchanged':True,'model_requests':0},ensure_ascii=False))


if __name__=='__main__':main()
