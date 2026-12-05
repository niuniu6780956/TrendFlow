"""Append-only, user-confirmed manuscript revision chains."""
import json
from contextlib import nullcontext
from pathlib import Path
from .models import ProductionTask, TeamPlan
from .planning import install_plan, downstream
from .store import digest, dumps
from ..agents.base import AgentBlocked


def cycle_for(store, pid, tid):
    return next((c for c in (store.body(pid).get('revision_cycles', [])+store.body(pid).get('recovery_exceptions', [])+store.body(pid).get('special_revisions', [])+store.body(pid).get('execution_recoveries', []))
                 if tid in c['task_ids']), None)


def closure(artifacts, pid, ids):
    found = set()
    pending = list(ids)
    while pending:
        aid = pending.pop()
        if aid in found:
            continue
        artifact, _ = artifacts.verify(pid, aid)
        found.add(aid)
        pending.extend(artifact['parent_artifact_ids'])
    return found


def propose(scheduler, pid, report_id, segments, issues, max_rounds=2):
    store = scheduler.store
    cycles = store.body(pid).get('revision_cycles', [])
    if type(max_rounds) is not int or not 1 <= max_rounds <= 2:
        raise ValueError('Revision limit must be one or two rounds')
    if cycles and max_rounds != cycles[0]['max_rounds']:
        raise ValueError('Confirmed revision limit cannot change')
    if len(cycles) >= max_rounds:
        raise ValueError('Revision limit reached')
    if cycles and store.task(pid, cycles[-1]['task_ids'][-1])['status'] != 'completed':
        raise ValueError('Previous cycle requires a completed independent review')
    report, path = scheduler.artifacts.verify(pid, report_id)
    reviewer = store.task(pid, report['creator_task_id'])
    if (report['artifact_type'] != 'content-review.json' or report['creator_role'] != 'content_reviewer'
            or reviewer['status'] != 'completed' or report_id not in reviewer['artifact_ids']):
        raise ValueError('Current registered independent review required')
    if cycles and report['creator_task_id'] != cycles[-1]['task_ids'][-1]:
        raise ValueError('Review does not cover the latest revision')
    review = json.loads(path.read_text(encoding='utf-8'))
    if review['verdict'] != 'revise':
        raise ValueError('Only a revise report can initiate a revision')
    if (not issues or len(issues) != len(set(issues))
            or any(type(i) is not int or not 0 <= i < len(review['issues']) for i in issues)):
        raise ValueError('Select explicit review issue indexes')
    if report_id in store.body(pid).get('superseded_artifacts', []):
        raise ValueError('Superseded review cannot initiate a revision')
    ancestors = closure(scheduler.artifacts, pid, report['parent_artifact_ids'])
    scripts = [store.artifact(pid, aid) for aid in ancestors
               if store.artifact(pid, aid)['artifact_type'] == 'script.json']
    # A report may include older ancestors. Select its direct script input.
    scripts = [s for s in scripts if s['artifact_id'] in report['parent_artifact_ids']]
    if len(scripts) != 1:
        raise ValueError('Unique reviewed manuscript required')
    script = scripts[0]
    writer = store.task(pid, script['creator_task_id'])
    siblings = [store.artifact(pid, aid) for aid in writer['artifact_ids']]
    narration = next(a for a in siblings if a['artifact_type'] == 'narration.md')
    script_data = json.loads(scheduler.artifacts.verify(pid, script['artifact_id'])[1].read_text(encoding='utf-8'))
    original_segments = {s['id']: s for s in script_data['segments']}
    if not segments or len(segments) != len(set(segments)) or set(segments) - original_segments.keys():
        raise ValueError('Select explicit existing segment IDs')
    boards = [store.task(pid, tid) for tid in reviewer['spec']['dependencies']
              if store.task(pid, tid)['spec']['role_id'] == 'storyboard_director']
    if len(boards) != 1 or boards[0]['status'] != 'completed':
        raise ValueError('Reviewed storyboard dependency required')
    board = boards[0]
    number = len(cycles) + 1
    ids = [f'revision_{number}_{role}' for role in ('head_writer', 'storyboard_director', 'content_reviewer')]
    manuscript = json.loads(dumps(writer['spec']))
    instructions = {'approved_issues': [review['issues'][i] for i in issues],
                    'editable_segment_ids': segments, 'original_script': script_data}
    manuscript.update(task_id=ids[0], revision_number=number, dependencies=list(dict.fromkeys([
        *writer['spec']['dependencies'], writer['spec']['task_id'], reviewer['spec']['task_id']])),
        objective='仅按人工确认范围修订原双稿。保持所有段落ID、顺序、fact_ids，未批准段落逐字保留；'
                  '不添加事实或改变来源确定性。script.json与narration.md必须逐字一致。范围与原稿：'+dumps(instructions),
        gates=[], output_budget=min(4096, scheduler.registry.get('head_writer').output_budget))
    tasks = [ProductionTask.model_validate(manuscript)]
    for old, tid in ((board, ids[1]), (reviewer, ids[2])):
        spec = json.loads(dumps(old['spec']))
        replacements = {writer['spec']['task_id']: ids[0], board['spec']['task_id']: ids[1]}
        spec.update(task_id=tid, revision_number=number,
                    dependencies=list(dict.fromkeys(replacements.get(d, d) for d in spec['dependencies'])))
        for binding in spec['required_artifacts']:
            if binding.get('producer_task') in replacements:
                binding['producer_task'] = replacements[binding['producer_task']]
            if binding.get('artifact_id') == script['artifact_id']:
                binding.update(artifact_id=None, producer_task=ids[0], output_name='script.json')
        # The new storyboard requires explicit confirmation of the new manuscript.
        spec['gates'] = ['script'] if tid == ids[1] else []
        tasks.append(ProductionTask.model_validate(spec))
    sources = [script, narration, report, *[store.artifact(pid, a) for a in board['artifact_ids']]]
    affected_artifacts = [a['artifact_id'] for a in store.artifacts(pid)
                          if script['artifact_id'] in closure(scheduler.artifacts, pid, [a['artifact_id']])]
    record = {'affected_artifacts': affected_artifacts, 'round': number, 'max_rounds': max_rounds, 'report_id': report_id,
              'segments': list(segments), 'issues': list(issues), 'task_ids': ids,
              'source_task_ids': [writer['spec']['task_id'], board['spec']['task_id'], reviewer['spec']['task_id']],
              'sources': [{'id': a['artifact_id'], 'sha256': a['content_hash'], 'version': a['version']}
                          for a in sources],
              'original_script': script_data,
              'affected_tasks': sorted(set([board['spec']['task_id'], reviewer['spec']['task_id'],
                                            *downstream(store.tasks(pid), writer['spec']['task_id'])]))}
    plan = TeamPlan(source='user_approved', tasks=[
        *[ProductionTask.model_validate(r['spec']) for r in store.tasks(pid)], *tasks],
        note='人工确认的有界修订；每次模型调用仍需独立许可。')
    value = {'production_id': pid, 'base_plan_hash': store.body(pid)['plan_hash'],
             'models': [scheduler.binding(t.model_dump()) for t in tasks],
             'cycle': record, 'plan': plan.model_dump()}
    return dict(value, signature=digest(value), model_calls=0)


def confirm(scheduler, pid, proposal, signature):
    store = scheduler.store
    for old in store.body(pid).get('revision_cycles', []):
        if old['signature'] == signature:
            return old
    c = proposal['cycle']
    # Rebuild under the same write transaction as installation.
    with store.transaction():
        rebuilt = (propose_storyboard_revision(scheduler,pid,c['report_id'],c['issues'],c['max_rounds'])
                   if c.get('kind')=='storyboard_only' else
                   propose(scheduler,pid,c['report_id'],c['segments'],c['issues'],c['max_rounds']))
        if rebuilt != proposal or signature != rebuilt['signature']:
            raise ValueError('Confirm the exact current revision scope and versions: '+','.join(k for k in rebuilt if rebuilt[k]!=proposal.get(k)))
        install_plan(store, scheduler.registry, scheduler.artifacts, pid, proposal['plan'])
        body = store.body(pid)
        cycle = dict(c, signature=signature)
        body.setdefault('revision_cycles', []).append(cycle)
        store.put(pid, body)
        store.event(pid, 'revision_scope_confirmed', '人工确认修订范围和轮数；尚未授权模型调用。',
                    scope_signature=signature, round=c['round'], segments=c['segments'], issues=c['issues'])
    return cycle


def check_inputs(scheduler, pid, spec, records):
    cycle = cycle_for(scheduler.store, pid, spec.task_id)
    stale = set(scheduler.store.body(pid).get('superseded_artifacts', []))
    # Old sources are readable by their own revision writer only.
    if cycle and spec.role_id == 'head_writer':
        for source in cycle['sources']:
            artifact, _ = scheduler.artifacts.verify(pid, source['id'])
            if artifact['content_hash'] != source['sha256']:
                raise ValueError('Revision source changed')
            if artifact['artifact_id'] not in {r['artifact_id'] for r in records}:
                records.append(artifact)
        return
    if cycle and cycle.get('kind') in ('storyboard_only','storyboard_recovery') and spec.role_id=='storyboard_director':
        for source in cycle['sources']:
            artifact,_=scheduler.artifacts.verify(pid,source['id'])
            if artifact['content_hash']!=source['sha256']:raise ValueError('Revision source changed')
            records.append(artifact)
    if cycle and cycle.get('kind')=='storyboard_recovery':
        attempt=next(a for a in scheduler.store.attempts(pid,cycle['failed_task']) if a['id']==cycle['failed_attempt_id'])
        folder=Path(attempt['workspace'])/'agents'/attempt['id']
        from .artifacts import file_hash
        if any(file_hash(folder/name)!=expected for name,expected in cycle['failure_receipts'].items()):
            raise ValueError('Historical failure evidence changed')
    if cycle and cycle.get('kind')=='storyboard_recovery_c11':
        attempt=next(a for a in scheduler.store.attempts(pid,'attribution_storyboard_director') if a['id']==cycle['failed_attempt_id'])
        folder=Path(attempt['workspace'])/'agents'/attempt['id']
        from .artifacts import file_hash
        if any(file_hash(folder/name)!=expected for name,expected in cycle['failure_hashes'].items()):raise ValueError('Old timeout receipt changed')
        for source in cycle['sources']:
            artifact,_=scheduler.artifacts.verify(pid,source['id'])
            if artifact['content_hash']!=source['sha256']:raise ValueError('C.11 manuscript changed')
    pending = [r['artifact_id'] for r in records]
    checked = set()
    while pending:
        aid = pending.pop()
        if aid in checked:
            continue
        checked.add(aid)
        if aid in stale:
            raise ValueError('Superseded revision inputs require explicit revalidation')
        artifact, _ = scheduler.artifacts.verify(pid, aid)
        producer_cycle = cycle_for(scheduler.store, pid, artifact['creator_task_id'])
        # Confirmed new outputs retain old lineage, but satisfy their own version.
        if producer_cycle and scheduler.store.task(pid, artifact['creator_task_id'])['status'] == 'completed':
            continue
        pending.extend(artifact['parent_artifact_ids'])


def publish(scheduler, pid, spec, paths, records, evidence_source):
    cycle = cycle_for(scheduler.store, pid, spec.task_id)
    slot_task = spec.task_id
    if cycle:
        slot_task = cycle['source_task_ids'][cycle['task_ids'].index(spec.task_id)]
        # Follow previous cycle's producer back to its logical slot.
        previous = cycle_for(scheduler.store, pid, slot_task)
        while previous:
            slot_task = previous['source_task_ids'][previous['task_ids'].index(slot_task)]
            previous = cycle_for(scheduler.store, pid, slot_task)
        if spec.role_id=='storyboard_director' and cycle.get('preserve_timeline'):
            candidate=json.loads(Path(paths['storyboard.json']['path']).read_text(encoding='utf8'))
            actual=[{k:shot[k] for k in ('id','start','end')} for shot in candidate['shots']]
            if actual!=cycle['baseline_timeline']:
                raise AgentBlocked('failed','LOCAL_REVISION_TIMELINE_CHANGED')
            if cycle.get('preserve_storyboard_content'):
                _,source=scheduler.artifacts.verify(pid,cycle['baseline_storyboard'])
                baseline=json.loads(source.read_text(encoding='utf8'))
                if ({k:v for k,v in candidate.items() if k not in ('shots','unresolved_assets')} !=
                    {k:v for k,v in baseline.items() if k not in ('shots','unresolved_assets')}):
                    raise AgentBlocked('failed','LOCAL_REVISION_SCOPE_EXCEEDED')
                for before,after in zip(baseline['shots'],candidate['shots']):
                    if ({k:v for k,v in before.items() if k!='evidence_ids'} !=
                        {k:v for k,v in after.items() if k!='evidence_ids'}):
                        raise AgentBlocked('failed','LOCAL_REVISION_SCOPE_EXCEEDED')
        if spec.role_id == 'head_writer':
            candidate = json.loads(Path(paths['script.json']['path']).read_text(encoding='utf-8'))
            original = cycle['original_script']
            if [s['id'] for s in candidate['segments']] != [s['id'] for s in original['segments']]:
                raise AgentBlocked('failed', 'REVISION_SEGMENT_IDS_CHANGED')
            if {k:v for k,v in candidate.items() if k!='segments'} != {k:v for k,v in original.items() if k!='segments'}:
                raise AgentBlocked('failed', 'REVISION_SCOPE_EXCEEDED')
            for old, new in zip(original['segments'], candidate['segments']):
                if old['fact_ids'] != new['fact_ids'] or (old['id'] not in cycle['segments'] and old != new):
                    raise AgentBlocked('failed', 'REVISION_SCOPE_EXCEEDED')
    result = []
    with (nullcontext() if scheduler.store.db.in_transaction else scheduler.store.transaction()):
        for name, row in paths.items():
            path = Path(row['path'])
            schema = scheduler.registry.get(spec.role_id).output_schema['properties']['deliverables']['properties'][name]
            a = scheduler.artifacts.register(pid, path, name, slot=slot_task+'/'+name,
                    creator_role=spec.role_id, creator_task_id=spec.task_id,
                    parents=[r['artifact_id'] for r in records], schema=schema if name.endswith('.json') else None,
                    validated=True, evidence_source=evidence_source)
            result.append(a['artifact_id'])
        if cycle and (spec.role_id == 'head_writer' or (cycle.get('kind') in ('storyboard_only','storyboard_recovery') and spec.role_id=='storyboard_director')):
            body = scheduler.store.body(pid)
            if cycle.get('kind')=='storyboard_recovery':
                body['superseded_tasks']=list(dict.fromkeys([*body.get('superseded_tasks',[]),*cycle['retired_failed_tasks']]))
            body['superseded_artifacts'] = list(dict.fromkeys([
                *body.get('superseded_artifacts', []), *[s['id'] for s in cycle['sources']], *cycle['affected_artifacts']]))
            scheduler.store.put(pid, body)
            scheduler.store.event(pid, 'revision_dependents_invalidated', '新稿版本已登记，旧稿、分镜及审核仅供历史查看。',
                                  spec.task_id, affected_tasks=cycle['affected_tasks'])
        if cycle and cycle.get('kind')=='storyboard_recovery_c11' and spec.role_id=='storyboard_director':
            body=scheduler.store.body(pid)
            body['superseded_tasks']=list(dict.fromkeys([*body.get('superseded_tasks',[]),*cycle['retired_failed_tasks']]))
            body['superseded_artifacts']=list(dict.fromkeys([*body.get('superseded_artifacts',[]),*cycle['affected_artifacts']]))
            scheduler.store.put(pid,body)
            scheduler.store.event(pid,'storyboard_recovery_published','独立恢复分镜已登记，旧超时收据及文稿保持。',spec.task_id)
    return result


def propose_storyboard_revision(scheduler,pid,report_id,issues,max_rounds=2):
    """A minor storyboard-only review cannot trigger a paid manuscript rewrite."""
    store=scheduler.store
    cycles=store.body(pid).get('revision_cycles',[])
    if (not cycles or max_rounds!=cycles[0]['max_rounds'] or len(cycles)>=max_rounds):
        raise ValueError('Revision limit or cycle history mismatch')
    report,path=scheduler.artifacts.verify(pid,report_id)
    reviewer=store.task(pid,report['creator_task_id'])
    if (report['artifact_type']!='content-review.json' or report['creator_role']!='content_reviewer'
        or reviewer['status']!='completed' or reviewer['spec']['task_id']!=cycles[-1]['task_ids'][-1]
        or report_id not in reviewer['artifact_ids'] or report_id in store.body(pid).get('superseded_artifacts',[])):
        raise ValueError('Latest completed review required')
    review=json.loads(path.read_text(encoding='utf8'))
    if (review['verdict'] not in ('revise','partial') or not issues or len(issues)!=len(set(issues))
        or any(type(i) is not int for i in issues) or set(issues)!=set(range(len(review['issues'])))):
        raise ValueError('Explicit complete issue scope required')
    selected=[review['issues'][i] for i in issues]
    if any(i['severity']!='minor' or not i['location'].startswith('storyboard.json') for i in selected):
        raise ValueError('Only minor storyboard-local issues qualify')
    boards=[store.task(pid,d) for d in reviewer['spec']['dependencies']
            if store.task(pid,d)['spec']['role_id']=='storyboard_director']
    if len(boards)!=1 or boards[0]['status']!='completed':raise ValueError('Current storyboard required')
    board=boards[0];number=len(cycles)+1
    ids=[f'revision_{number}_storyboard_director',f'revision_{number}_content_reviewer']
    board_spec=json.loads(dumps(board['spec']))
    board_spec.update(task_id=ids[0],revision_number=number,
        objective='根据原已确认文稿和证据修正分镜，仅处理以下审核意见。不得改变文稿、补造事实、来源或参考素材；保留原时间轴验收要求。审核意见：'+dumps(selected),
        dependencies=list(dict.fromkeys([*board_spec['dependencies'],board['spec']['task_id'],reviewer['spec']['task_id']])),
        gates=['script'])
    review_spec=json.loads(dumps(reviewer['spec']))
    review_spec.update(task_id=ids[1],revision_number=number,
        dependencies=[ids[0] if d==board['spec']['task_id'] else d for d in review_spec['dependencies']])
    for b in review_spec['required_artifacts']:
        if b.get('producer_task')==board['spec']['task_id']:b['producer_task']=ids[0]
    tasks=[ProductionTask.model_validate(board_spec),ProductionTask.model_validate(review_spec)]
    sources=[report,*[store.artifact(pid,a) for a in board['artifact_ids']]]
    affected=[a['artifact_id'] for a in store.artifacts(pid)
              if set(board['artifact_ids']) & closure(scheduler.artifacts,pid,[a['artifact_id']])]
    record={'kind':'storyboard_only','round':number,'max_rounds':max_rounds,'report_id':report_id,
        'segments':[],'issues':issues,'task_ids':ids,
        'source_task_ids':[board['spec']['task_id'],reviewer['spec']['task_id']],
        'sources':[{'id':a['artifact_id'],'sha256':a['content_hash'],'version':a['version']} for a in sources],
        'affected_artifacts':affected,'affected_tasks':[board['spec']['task_id'],reviewer['spec']['task_id']]}
    plan=TeamPlan(source='user_approved',tasks=[*[ProductionTask.model_validate(t['spec']) for t in store.tasks(pid)],*tasks],
        note='批量授权范围内的第二轮分镜局部修正；稿件不变，每个岗位单次许可。')
    value={'production_id':pid,'base_plan_hash':store.body(pid)['plan_hash'],
        'models':[scheduler.binding(t.model_dump()) for t in tasks],'cycle':record,'plan':plan.model_dump()}
    return dict(value,signature=digest(value),model_calls=0)
