"""Audited reuse of a previously validated storyboard rejected solely by usage policy."""
import json
import tempfile
from pathlib import Path
import jsonschema
from ..agents.permissions import safe_path
from ..agents.validation import validate_semantics
from .artifacts import file_hash
from .models import ProductionTask
from .store import digest,now


def record_only_for_project(scheduler,pid,reason):
    if not reason.strip():raise ValueError('Explicit project policy instruction required')
    store=scheduler.store
    with store.transaction():
        body=store.body(pid)
        body.update(budget_policy='record_only',single_task_usage_policy='record_only',paused_scopes=[])
        store.put(pid,body)
        store.event(pid,'usage_policy_changed','用户明确要求本项目所有入口仅记录供应商Token超额，不因此拒绝产物或阻断交接。',reason=reason)


def recover_storyboard(scheduler,pid,attempt_id,expected_hashes,reason):
    """No model calls. Old attempt and runtime receipts are never updated."""
    store=scheduler.store;scheduler.check_mode(pid)
    required={'result.json','attempt.json','candidate-output.json','validated-output.json'}
    if not required<=set(expected_hashes) or not reason.strip():raise ValueError('Evidence hashes and explicit recovery reason required')
    with store.runner_lease(pid):
        with store.transaction():
            if store.body(pid).get('single_task_usage_policy')!='record_only':raise ValueError('Project has not opted in')
            task=store.task(pid,'storyboard_director');spec=ProductionTask.model_validate(task['spec'])
            attempts=store.attempts(pid,'storyboard_director')
            if not attempts or attempts[-1]['id']!=attempt_id:raise ValueError('Latest attempt differs')
            attempt=attempts[-1]
            if task['status']!='failed' or task['attempt_id']!=attempt_id or task['artifact_ids']:
                raise ValueError('Only unpublished failed tasks can be recovered')
            for error in (task.get('reason'),attempt.get('result',{}).get('error')):
                if (error or {}).get('code')!='ONE_SHOT_USAGE_EXCEEDS_REQUEST_LIMIT':raise ValueError('Failure was not usage-only')
            if attempt['status']!='failed':raise ValueError('Original failure receipt required')
            if attempt['grant']['preview']['model']!=scheduler.binding(task['spec']):raise ValueError('Role/model configuration changed')
            if attempt['grant']['preview']['task_hash']!=digest(task['spec']):raise ValueError('Task changed')
            if attempt['grant']['preview']['inputs_signature']!=scheduler.inputs_signature(pid,'storyboard_director')[0]:
                raise ValueError('Input versions changed')
            folder=store.root/'workspaces'/pid/attempt_id/'agents'/attempt_id
            if Path(attempt['workspace']).resolve()!=folder.parent.parent.resolve():raise ValueError('Unexpected attempt workspace')
            for name,sha in expected_hashes.items():
                if Path(name).name!=name or file_hash(safe_path(folder,name))!=sha:raise ValueError('Historical evidence hash mismatch')
            result=json.loads(safe_path(folder,'result.json').read_text(encoding='utf-8'))
            output=json.loads(safe_path(folder,'validated-output.json').read_text(encoding='utf-8'))
            candidate=json.loads(safe_path(folder,'candidate-output.json').read_text(encoding='utf-8'))
            if result['status']!='completed' or not result['validation_result'].get('passed'):
                raise ValueError('Original content validation did not pass')
            if result['task_id']!=attempt_id or result['role_id']!=spec.role_id or result['evidence_source']!=scheduler.runtime.source:
                raise ValueError('Response provenance mismatch')
            binding=attempt['grant']['preview']['model']
            if result['provider']!=binding['provider'] or result['actual_model_id']!=binding['actual_model_id']:
                raise ValueError('Actual provider/model mismatch')
            if candidate['output']!=output or candidate['task_id']!=attempt_id:raise ValueError('Candidate provenance mismatch')
            if result['usage']!=attempt['result']['usage']:raise ValueError('Historical usage mismatch')
            role=scheduler.registry.get(spec.role_id)
            jsonschema.validate(output,role.output_schema)
            with tempfile.TemporaryDirectory() as temp:_,records,data=scheduler._stage(pid,spec,Path(temp))
            jsonschema.validate(data,role.input_schema)
            checked=validate_semantics(role,output,data)
            rows={Path(v['path']).name:v for v in result['artifacts'] if v['kind']=='validated_deliverable'}
            if set(rows)!=set(spec.expected_artifacts):raise ValueError('Missing deliverables')
            artifact_ids=[]
            for name,entry in rows.items():
                path=safe_path(folder,'validated/'+name)
                if path.resolve()!=Path(entry['path']).resolve() or file_hash(path)!=entry['sha256']:
                    raise ValueError('Checked deliverable hash mismatch')
                if json.loads(path.read_text(encoding='utf-8'))!=output['deliverables'][name]:raise ValueError('Deliverable contents changed')
                artifact=scheduler.artifacts.register(pid,path,name,slot=spec.task_id+'/'+name,
                    creator_role=spec.role_id,creator_task_id=spec.task_id,parents=[r['artifact_id'] for r in records],
                    schema=role.output_schema['properties']['deliverables']['properties'][name],evidence_source=result['evidence_source'])
                artifact_ids.append(artifact['artifact_id'])
            recovery={'source_attempt_id':attempt_id,'reason':reason,'at':now(),'evidence_hashes':expected_hashes,
                      'new_model_calls':0,'original_failure_preserved':True,'validation':checked}
            store.update_task(pid,spec.task_id,status='completed',reason=None,artifact_ids=artifact_ids,recovery=recovery)
            store.event(pid,'task_recovered','离线复核原候选通过，按用户项目规则恢复正式产物；原失败收据不变，无新模型调用。',
                        spec.task_id,spec.role_id,recovery=recovery,artifact_ids=artifact_ids)
            store.event(pid,'handoff_completed','已登记恢复的正式分镜版本，可供依赖核对。',spec.task_id,spec.role_id,artifact_ids=artifact_ids,source='audited_recovery')
            return recovery
