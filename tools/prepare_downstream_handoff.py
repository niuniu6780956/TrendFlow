"""Read-only downstream proposals; no authorization, dispatch or model requests."""
import json
from pathlib import Path
import jsonschema
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask
from trendflow.collaboration.store import digest
from trendflow.gateway.config import atomic_json

PID='39f058e1af684dc993da664c228b3684'


def preview(scheduler,pid,tid):
    store=scheduler.store;row=store.task(pid,tid);spec=ProductionTask.model_validate(row['spec'])
    data={};inputs=[]
    for binding in spec.required_artifacts:
        artifact,_,value=scheduler.artifacts.resolve(pid,binding)
        if value is None:raise ValueError('Text-only handoff preview requires text artifacts')
        data[binding.artifact_type]=value
        inputs.append({'input_type':binding.artifact_type,'artifact_id':artifact['artifact_id'],
            'artifact_type':artifact['artifact_type'],'version':artifact['version'],'sha256':artifact['content_hash'],
            'frozen':artifact['frozen'],'creator_task':artifact['creator_task_id'],
            'projection':{'select':binding.select,'fields':binding.fields,'adapter':binding.adapter},
            'projected_value_sha256':digest(value)})
    jsonschema.validate(data,scheduler.registry.get(spec.role_id).input_schema)
    dependencies=[]
    for dep in spec.dependencies:
        task=store.task(pid,dep)
        artifacts=[scheduler.artifacts.verify(pid,aid)[0] for aid in task['artifact_ids']]
        dependencies.append({'task_id':dep,'status':task['status'],
            'artifact_versions':[{'id':a['artifact_id'],'version':a['version'],'sha256':a['content_hash']} for a in artifacts]})
    missing=[d['task_id'] for d in dependencies if d['status']!='completed']
    gates=[{'gate':g,'approved':scheduler.gate_ok(pid,g,tid)} for g in spec.gates]
    ready=not missing and all(g['approved'] for g in gates)
    base=scheduler.preview(pid,tid)
    return {'preview_only':True,'new_authorization_granted':False,'production_id':pid,'task_id':tid,'role_id':spec.role_id,
        'objective':spec.objective,'manuscript_scope':'C阶段交接测试稿，不是成片最终稿',
        'model':base['model'],'inputs':inputs,'input_schema_passed':True,
        'dependencies':dependencies,'pending_dependencies':missing,'gates':gates,
        'authorization_snapshot_resolvable':ready,
        'single_task_authorization_preview':scheduler.preview(pid,tid,single_task=True) if ready else None,
        'why_recheck_required':None if ready else 'Dependency output versions do not exist yet; regenerate the single-task authorization preview after upstream completion. No placeholders are executable grants.',
        'max_calls':1,'automatic_retries':0,'automatic_model_or_provider_switch':False,'media_uploads':0,
        'max_output_tokens':spec.output_budget,'task_timeout_seconds':spec.timeout,
        'provider_timeout_seconds':scheduler.registry.gateway.providers[base['model']['provider']].timeout,
        'estimated_input_tokens':'unknown','estimated_output_tokens':{'minimum':0,'requested_maximum':spec.output_budget},
        'price_basis':'unknown; no external price lookup','estimated_cost':'unknown',
        'billing_note':'Output parameters are not absolute billing caps; timeout or validation failure may still be billed.',
        'downstream_automatic_execution':False,'future_permission':'Separate explicit permission required before each scoped execution.',
        'current_attempts':len(store.attempts(pid,tid))}


def main():
    out=ROOT/'reports/collaboration/frozen-handoff';out.mkdir(parents=True,exist_ok=True)
    store=CollaborationStore(ROOT/'data/collaboration')
    try:
        scheduler=Scheduler(store,AgentRuntime(AgentRegistry()))
        def state():
            return {'body':store.snapshot(PID),'tasks':store.tasks(PID),'artifacts':store.artifacts(PID),
                'attempts':store.attempts(PID),'events':store.events(PID,limit=10000),
                'grants':[dict(r) for r in store.db.execute('SELECT * FROM grants WHERE pid=? ORDER BY task,number',(PID,))]}
        before=state()
        proposals=[preview(scheduler,PID,t) for t in ('storyboard_director','content_reviewer')]
        assert before==state(),'Preview changed production state'
        report={'production_id':PID,'source_commit':'7c267ba','preview_only':True,
            'manuscript_approval_scope':'C阶段交接测试稿，非成片最终稿',
            'proposals':proposals,'execution_order':['storyboard_director','content_reviewer'],
            'dag_changed':False,'model_calls_this_round':0,'paid_calls_this_round':0,'media_uploads_this_round':0,
            'new_execution_grants':0,'production_state_unchanged_by_preview':True}
        atomic_json(out/'downstream-preview.json',report)
        for p in proposals:atomic_json(out/(p['task_id']+'-preview.json'),p)
        print(json.dumps({'models':[{'role':p['role_id'],'model':p['model']['actual_model_id'],
            'max_calls':p['max_calls'],'output_budget':p['max_output_tokens'],'cost':p['estimated_cost'],
            'pending_dependencies':p['pending_dependencies']} for p in proposals],'model_calls':0,'state_unchanged':True},ensure_ascii=False))
    finally:store.close()


if __name__=='__main__':main()
