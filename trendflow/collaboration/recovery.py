"""Audited reuse of a previously validated storyboard rejected solely by usage policy."""
import json
import tempfile
from pathlib import Path
import jsonschema
from ..agents.permissions import safe_path
from ..agents.validation import validate_semantics
from .artifacts import file_hash
from .models import ProductionTask,TeamPlan
from .store import digest,now
from .planning import install_plan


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


def propose(scheduler,pid,failed_task):
    store=scheduler.store
    if store.body(pid).get('recovery_exceptions'):
        raise ValueError('Independent recovery already consumed or confirmed')
    cycles=store.body(pid).get('revision_cycles',[])
    if len(cycles)!=2 or cycles[-1].get('kind')!='storyboard_only' or cycles[-1]['max_rounds']!=2 or failed_task!=cycles[-1]['task_ids'][0]:
        raise ValueError('Recovery requires the exhausted two-round storyboard history')
    failed=store.task(pid,failed_task);attempts=store.attempts(pid,failed_task)
    if failed['status']!='failed' or len(attempts)!=1 or attempts[0]['result']['error']['code']!='INVALID_TIME_INTERVAL':
        raise ValueError('Expected failed time-interval attempt not found')
    source_boards=[store.artifact(pid,s['id']) for s in cycles[-1]['sources']
                   if store.artifact(pid,s['id'])['artifact_type']=='storyboard.json']
    if len(source_boards)!=1:raise ValueError('Unique legal baseline required')
    baseline,path=scheduler.artifacts.verify(pid,source_boards[0]['artifact_id'])
    board=json.loads(path.read_text(encoding='utf8'))
    role=scheduler.registry.get('storyboard_director')
    jsonschema.validate(board,role.output_schema['properties']['deliverables']['properties']['storyboard.json'])
    spec=ProductionTask.model_validate(failed['spec'])
    # Resolving registered inputs is local and does not dispatch the failed task.
    _,_,data=scheduler.artifacts.stage(pid,spec.required_artifacts,store.root/'staging'/pid/'recovery-validation')
    validate_semantics(role,{'deliverables':{'storyboard.json':board}},data)
    report,report_path=scheduler.artifacts.verify(pid,cycles[-1]['report_id'])
    review=json.loads(report_path.read_text(encoding='utf8'))
    if any(i['severity']!='minor' or not i['location'].startswith('storyboard.json') for i in review['issues']):
        raise ValueError('Only the existing minor storyboard issues are in scope')
    ids=['recovery_1_storyboard_director','recovery_1_content_reviewer']
    if any(t['spec']['task_id'] in ids for t in store.tasks(pid)):
        raise ValueError('Recovery task names already exist')
    board_spec=dict(failed['spec'],task_id=ids[0],
        objective='独立失败恢复，只处理已确认的分镜局部意见。必须返回完整五镜，不得返回补丁。'
                  '逐镜保留reference_storyboard的id/start/end和顺序，原文稿不变。除shots[].evidence_ids和unresolved_assets外，其他字段逐字保留。'
                  '仅修正事实引用和未提供参考素材的限制描述。意见：'+json.dumps(review['issues'],ensure_ascii=False))
    old_review=store.task(pid,cycles[-1]['task_ids'][-1])
    review_spec=dict(json.loads(json.dumps(old_review['spec'])),task_id=ids[1],
        dependencies=[ids[0] if d==failed_task else d for d in old_review['spec']['dependencies']])
    for b in review_spec['required_artifacts']:
        if b.get('producer_task')==failed_task:b['producer_task']=ids[0]
    tasks=[ProductionTask.model_validate(board_spec),ProductionTask.model_validate(review_spec)]
    source_ids=[baseline['artifact_id'],report['artifact_id']]
    folder=Path(attempts[0]['workspace'])/'agents'/attempts[0]['id']
    if any(not (folder/name).is_file() for name in ('attempt.json','result.json','events.jsonl','candidate-output.json','original-response.json')):
        raise ValueError('Failure evidence incomplete')
    receipts={p.name:file_hash(p) for p in folder.iterdir() if p.is_file()}
    record={'kind':'storyboard_recovery','round':2,'max_rounds':2,'task_ids':ids,
        'source_task_ids':[baseline['creator_task_id'],report['creator_task_id']],
        'baseline_storyboard':baseline['artifact_id'],
        'baseline_timeline':[{k:s[k] for k in ('id','start','end')} for s in board['shots']],
        'preserve_timeline':True,'preserve_storyboard_content':True,'failed_task':failed_task,'failed_attempt_id':attempts[0]['id'],
        'failure_receipts':receipts,'retired_failed_tasks':[failed_task,old_review['spec']['task_id']],
        'affected_artifacts':source_ids,'affected_tasks':[baseline['creator_task_id'],report['creator_task_id']],
        'sources':[{'id':aid,'sha256':store.artifact(pid,aid)['content_hash'],'version':store.artifact(pid,aid)['version']} for aid in source_ids]}
    plan=TeamPlan(source='user_approved',tasks=[*[ProductionTask.model_validate(t['spec']) for t in store.tasks(pid)],*tasks],
        note='用户单独授权的一次失败恢复及一次新审核，不增加普通修订轮数。')
    value={'production_id':pid,'base_plan_hash':store.body(pid)['plan_hash'],'record':record,
        'models':[scheduler.binding(t.model_dump()) for t in tasks],'plan':plan.model_dump(),'max_calls':2}
    return dict(value,signature=digest(value))


def confirm(scheduler,pid,proposal,signature):
    store=scheduler.store
    with store.transaction():
        rebuilt=propose(scheduler,pid,proposal['record']['failed_task'])
        if rebuilt!=proposal or signature!=proposal['signature']:
            raise ValueError('Recovery scope changed')
        install_plan(store,scheduler.registry,scheduler.artifacts,pid,proposal['plan'])
        body=store.body(pid)
        body['recovery_exceptions']=[dict(proposal['record'],signature=signature)]
        store.put(pid,body)
        store.event(pid,'recovery_scope_confirmed','用户独立授权失败恢复；普通修订轮数仍为2。',
                    failed_attempt_id=proposal['record']['failed_attempt_id'],scope_signature=signature)
    return proposal['record']
