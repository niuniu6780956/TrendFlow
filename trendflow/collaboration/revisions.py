"""Append-only, user-confirmed manuscript revision chains."""
import json
from contextlib import nullcontext
from pathlib import Path
from .models import ProductionTask, TeamPlan
from .planning import install_plan, downstream
from .store import digest, dumps
from ..agents.base import AgentBlocked


def cycle_for(store, pid, tid):
    return next((c for c in store.body(pid).get('revision_cycles', [])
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
    if cycles and store.task(pid, cycles[-1]['task_ids'][2])['status'] != 'completed':
        raise ValueError('Previous cycle requires a completed independent review')
    report, path = scheduler.artifacts.verify(pid, report_id)
    reviewer = store.task(pid, report['creator_task_id'])
    if (report['artifact_type'] != 'content-review.json' or report['creator_role'] != 'content_reviewer'
            or reviewer['status'] != 'completed' or report_id not in reviewer['artifact_ids']):
        raise ValueError('Current registered independent review required')
    if cycles and report['creator_task_id'] != cycles[-1]['task_ids'][2]:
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
        rebuilt = propose(scheduler, pid, c['report_id'], c['segments'], c['issues'], c['max_rounds'])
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
    if cycle and spec.task_id == cycle['task_ids'][0]:
        for source in cycle['sources']:
            artifact, _ = scheduler.artifacts.verify(pid, source['id'])
            if artifact['content_hash'] != source['sha256']:
                raise ValueError('Revision source changed')
            if artifact['artifact_id'] not in {r['artifact_id'] for r in records}:
                records.append(artifact)
        return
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
        if spec.task_id == cycle['task_ids'][0]:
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
        if cycle and spec.task_id == cycle['task_ids'][0]:
            body = scheduler.store.body(pid)
            body['superseded_artifacts'] = list(dict.fromkeys([
                *body.get('superseded_artifacts', []), *[s['id'] for s in cycle['sources']], *cycle['affected_artifacts']]))
            scheduler.store.put(pid, body)
            scheduler.store.event(pid, 'revision_dependents_invalidated', '新稿版本已登记，旧稿、分镜及审核仅供历史查看。',
                                  spec.task_id, affected_tasks=cycle['affected_tasks'])
    return result
