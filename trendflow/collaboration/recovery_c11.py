"""Separately authorized C.11 recovery, never a retry of the consumed C.10 grant."""
import json
from pathlib import Path
from .models import ProductionTask,TeamPlan
from .planning import install_plan
from .store import digest
from .artifacts import file_hash


def propose(scheduler,pid):
    store=scheduler.store;body=store.body(pid)
    if body.get('execution_recoveries'):raise ValueError('Independent C.11 recovery already installed')
    old=store.task(pid,'attribution_storyboard_director');attempts=store.attempts(pid,old['spec']['task_id'])
    if (len(attempts)!=1 or attempts[0]['result']['error']['category']!='network_timeout'
        or attempts[0]['result']['error'].get('timeout_phase')!='read'):raise ValueError('Expected previous read timeout')
    source=body['special_revisions'][0]
    baseline,path=scheduler.artifacts.verify(pid,source['baseline_storyboard'])
    board=json.loads(path.read_text(encoding='utf8'))
    writer=store.task(pid,'attribution_head_writer')
    if writer['status']!='completed':raise ValueError('Current v3 writer must be complete')
    sources=[scheduler.artifacts.verify(pid,a)[0] for a in writer['artifact_ids']]
    if {a['artifact_type'] for a in sources}!={'script.json','narration.md'} or any(a['version']!=3 for a in sources):raise ValueError('Expected v3 double manuscript')
    ids=['c11_storyboard_recovery','c11_preproduction_review']
    bs=dict(old['spec'],task_id=ids[0],stage='storyboard_recovery_c11',timeout=240)
    review=store.task(pid,'attribution_content_reviewer')
    rs=json.loads(json.dumps(review['spec']));rs['task_id']=ids[1]
    rs['dependencies']=[ids[0] if d==old['spec']['task_id'] else d for d in rs['dependencies']]
    for b in rs['required_artifacts']:
        if b.get('producer_task')==old['spec']['task_id']:b['producer_task']=ids[0]
    folder=Path(attempts[0]['workspace'])/'agents'/attempts[0]['id']
    hashes={p.name:file_hash(p) for p in folder.iterdir() if p.is_file()}
    if not {'attempt.json','result.json','events.jsonl'}<=hashes.keys():raise ValueError('Old timeout receipts incomplete')
    record={'kind':'storyboard_recovery_c11','task_ids':ids,'source_task_ids':[old['spec']['task_id'],review['spec']['task_id']],
        'sources':[{'id':a['artifact_id'],'sha256':a['content_hash'],'version':a['version']} for a in sources],
        'preserve_timeline':True,'baseline_storyboard':baseline['artifact_id'],
        'baseline_timeline':[{k:s[k] for k in ('id','start','end')} for s in board['shots']],
        'affected_artifacts':[baseline['artifact_id']],'retired_failed_tasks':[old['spec']['task_id'],review['spec']['task_id']],
        'failed_attempt_id':attempts[0]['id'],'failure_hashes':hashes,'read_timeout':180,'task_timeout':240}
    plan=TeamPlan(source='user_approved',tasks=[*[ProductionTask.model_validate(t['spec']) for t in store.tasks(pid)],ProductionTask.model_validate(bs),ProductionTask.model_validate(rs)],note='C.11 independent recovery and one preproduction review; no upstream rewrite.')
    value={'production_id':pid,'base_plan_hash':body['plan_hash'],'record':record,'plan':plan.model_dump(),
        'models':[scheduler.binding(bs),scheduler.binding(rs)],'max_calls':2}
    return dict(value,signature=digest(value))


def confirm(scheduler,pid,proposal):
    with scheduler.store.transaction():
        if propose(scheduler,pid)!=proposal:raise ValueError('Recovery inputs or configuration changed')
        install_plan(scheduler.store,scheduler.registry,scheduler.artifacts,pid,proposal['plan'])
        body=scheduler.store.body(pid);body['execution_recoveries']=[dict(proposal['record'],signature=proposal['signature'])]
        scheduler.store.put(pid,body)
        scheduler.store.event(pid,'recovery_c11_confirmed','用户C.11独立授权一次分镜恢复及一次制作前审核，未授权上游重跑。',signature=proposal['signature'])
    return proposal['record']
