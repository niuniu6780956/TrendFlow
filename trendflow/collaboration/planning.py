"""Untrusted director proposals and fixed/user plans use the same host DAG validator."""
import json
from contextlib import nullcontext
import jsonschema
from ..agents.base import AgentTask
from ..agents.permissions import check_permissions, REVIEWERS
from .models import TeamPlan,ProductionTask,InputBinding
from .store import digest,dumps,now
from .artifacts import project


def validate_plan(plan,registry,pid,artifacts):
    tasks={t.task_id:t for t in plan.tasks}
    if len(tasks)!=len(plan.tasks):raise ValueError('Duplicate logical task ID')
    for task in tasks.values():
        if task.production_id!=pid:raise ValueError('Cross-project task denied')
        if task.status!='pending' or task.attempt_id is not None:raise ValueError('Plans cannot supply execution state')
        role=registry.get(task.role_id)
        from .preproduction import PREPRODUCTION_INPUTS
        scoped=bool(artifacts.store.body(pid).get('review_obligations')) or task.stage=='preproduction'
        if scoped and plan.source!='mock' and task.role_id in PREPRODUCTION_INPUTS and 'preproduction_content' not in task.gates:
            raise ValueError('Real preproduction tasks require the scoped content gate')
        if task.review_sources and task.role_id!='chief_director':raise ValueError('Only director decision may aggregate independent reviews')
        for producer in task.review_sources:
            if producer not in task.dependencies or tasks[producer].role_id not in REVIEWERS:
                raise ValueError('Director review sources must be dependent independent review roles')
        if task.technical_sources and role.model_family!='Codex':raise ValueError('Only technical roles may stage source files')
        for producer in task.technical_sources:
            if producer not in task.dependencies or registry.get(tasks[producer].role_id).model_family!='Codex':
                raise ValueError('Technical files require an explicit technical producer dependency')
        check_permissions(role,AgentTask(role_id=task.role_id,objective=task.objective,
            max_output_tokens=task.output_budget,timeout=task.timeout,allowed_tools=task.allowed_tools))
        outputs=role.output_schema['properties']['deliverables']['properties']
        if set(task.expected_artifacts)!=set(outputs):raise ValueError('All role deliverables must be declared')
        if len(set(task.dependencies))!=len(task.dependencies) or task.task_id in task.dependencies or set(task.dependencies)-tasks.keys():
            raise ValueError('Invalid task dependencies')
        kinds=[b.artifact_type for b in task.required_artifacts]
        if set(kinds)-set(role.allowed_artifact_types) or set(role.input_schema.get('required',[]))-set(kinds):
            raise ValueError('Handoff inputs do not satisfy role contract')
        if len(kinds)!=len(set(kinds)):raise ValueError('Duplicate input type')
        for binding in task.required_artifacts:
            if binding.producer_task:
                if binding.producer_task not in task.dependencies:raise ValueError('Handoff producer must be an explicit dependency')
                if binding.output_name not in tasks[binding.producer_task].expected_artifacts:
                    if binding.output_name not in ('@video','@image') or tasks[binding.producer_task].role_id!='composition_engineer':
                        raise ValueError('Unknown producer output')
                elif binding.artifact_type not in ('image','audio','video'):
                    # Early structural compatibility check. Actual contents are validated again
                    # immediately before dispatch; representative values are never delivered.
                    from ..agents.fixtures import sample
                    producer_role=registry.get(tasks[binding.producer_task].role_id)
                    schema=producer_role.output_schema['properties']['deliverables']['properties'][binding.output_name]
                    try:jsonschema.validate(project(sample(schema),binding),role.input_schema['properties'][binding.artifact_type])
                    except (KeyError,TypeError,jsonschema.ValidationError):raise ValueError('Incompatible handoff projection') from None
            else:
                artifact,_,value=artifacts.resolve(pid,binding)
                schema=role.input_schema.get('properties',{}).get(binding.artifact_type)
                if value is not None and schema:jsonschema.validate(value,schema)
    visiting=set();visited=set()
    def visit(tid):
        if tid in visiting:raise ValueError('Cyclic task graph')
        if tid in visited:return
        visiting.add(tid)
        for parent in tasks[tid].dependencies:visit(parent)
        visiting.remove(tid);visited.add(tid)
    for tid in tasks:visit(tid)
    # Include implicit gate edges: a preproduction reviewer cannot wait for
    # production that itself requires that review, even in an acyclic task DAG.
    for review in tasks.values():
        if review.stage!='preproduction_review':continue
        pending=list(review.dependencies);seen=set()
        while pending:
            tid=pending.pop()
            if tid in seen:continue
            seen.add(tid)
            if 'preproduction_content' in tasks[tid].gates:raise ValueError('Cyclic review gate dependency')
            pending.extend(tasks[tid].dependencies)
    return digest(plan.model_dump())


def install_plan(store,registry,artifacts,pid,plan):
    plan=TeamPlan.model_validate(plan) if isinstance(plan,dict) else plan
    signature=validate_plan(plan,registry,pid,artifacts)
    with (nullcontext() if store.db.in_transaction else store.transaction()):
        body=store.body(pid)
        if body['status'] in ('completed','cancelled'):raise ValueError('Terminal production')
        # Append-only dynamics preserve completed tasks and their execution/authorization lineage.
        existing={x['spec']['task_id']:x for x in store.tasks(pid)}
        proposed={t.task_id:t.model_dump() for t in plan.tasks}
        if set(existing)-set(proposed):raise ValueError('Plans may not remove existing tasks')
        for tid,row in existing.items():
            if proposed[tid]!=row['spec']:raise ValueError('Existing task definition is immutable')
        if store.db.execute('SELECT 1 FROM leases WHERE pid=?',(pid,)).fetchone():raise ValueError('Pause and stop runner before editing plan')
        for tid,spec in proposed.items():
            if tid in existing:continue
            store.db.execute('INSERT INTO tasks VALUES(?,?,?,?)',(pid,tid,dumps(spec),dumps({
                'status':'pending','attempt_id':None,'next_attempt':1,'reason':None,'artifact_ids':[]})))
            store.event(pid,'task_created','已建立岗位任务及明确依赖。',tid,spec['role_id'],plan_source=plan.source)
            store.event(pid,'task_assigned','任务已绑定现有岗位；未授予额外权限。',tid,spec['role_id'])
        body.update(plan_hash=signature,plan_source=plan.source,plan_note=plan.note,status='planned')
        store.put(pid,body)
        store.event(pid,'plan_validated','宿主已验证任务图、角色契约与权限；计划不等于付费授权。',plan_hash=signature,plan_source=plan.source)
    return signature


def downstream(tasks,tid):
    found=set();changed=True
    while changed:
        changed=False
        for row in tasks:
            key=row['spec']['task_id']
            if key!=tid and key not in found and set(row['spec']['dependencies']) & ({tid}|found):
                found.add(key);changed=True
    return sorted(found)


def install_director_proposal(store,registry,artifacts,pid,artifact_id):
    artifact,path=artifacts.verify(pid,artifact_id)
    if artifact['creator_role']!='chief_director' or artifact['artifact_type']!='director-brief.json':
        raise ValueError('Actual validated director output required')
    decisions=json.loads(path.read_text(encoding='utf-8'))['decisions']
    entries=[s.removeprefix('TASK_PLAN_JSON:') for s in decisions if s.startswith('TASK_PLAN_JSON:')]
    if len(entries)!=1:raise ValueError('Director must supply one structured TASK_PLAN_JSON decision')
    value=json.loads(entries[0]);value['source']='director_proposal' if artifact['evidence_source']=='real' else 'mock'
    signature=install_plan(store,registry,artifacts,pid,TeamPlan.model_validate(value))
    with store.transaction():
        body=store.body(pid);body['director_plan_artifact_id']=artifact_id;store.put(pid,body)
        store.event(pid,'director_plan_proposed','已登记总导演的结构化计划提案；宿主校验及人工确认后才能执行。',artifact_id=artifact_id,
                    evidence_source=artifact['evidence_source'])
    return signature


def skip_task(store,pid,tid,reason):
    if not reason.strip():raise ValueError('Explicit skip reason required')
    with store.transaction():
        row=store.task(pid,tid)
        if row['spec']['essential_review'] or row['spec']['role_id'] in REVIEWERS or row['spec']['role_id']=='asset_researcher':
            raise ValueError('Necessary fact, licensing and independent reviews cannot be skipped')
        if row['status'] in ('completed','running','interrupted'):raise ValueError('Cannot skip an executed or uncertain task')
        affected=downstream(store.tasks(pid),tid)
        store.update_task(pid,tid,status='cancelled',reason='SKIPPED: '+reason,downstream=affected)
        store.event(pid,'task_skipped','用户跳过任务；下游不会把它当作已完成。',tid,row['spec']['role_id'],reason=reason,downstream=affected)
    return affected
