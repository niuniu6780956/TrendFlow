"""Host-owned review scopes and append-only, evidence-bound release obligations."""
import json
from .artifacts import ArtifactStore
from .store import digest, now

STAGES={'preproduction_review','production_review','film_review','release_review'}
REVIEW_TYPES={'content-review.json':'content_reviewer','visual-review.json':'visual_reviewer',
    'audiovisual-review.json':'audiovisual_reviewer','audience-review.json':'audience_reviewer',
    'technical-review.json':'qa_engineer','fact-check-report.json':'fact_checker'}


def evidence_ready(artifacts,pid,report,item,stale):
    defaults={'qa_engineer':['audio','speech_timeline'],
        'visual_reviewer':['video','assets','art_direction'],
        'audiovisual_reviewer':['video','speech_timeline','music_analysis'],
        'content_reviewer':['facts','evidence','assets']}
    required=item.get('required_artifact_types',defaults.get(item.get('required_role','content_reviewer'),[]))
    latest={}
    for a in artifacts.store.artifacts(pid):latest[a['slot']]=max(latest.get(a['slot'],0),a['version'])
    kinds=set();pending=list(report['parent_artifact_ids']);seen=set()
    while pending:
        aid=pending.pop()
        if aid in seen:continue
        seen.add(aid);a,_=artifacts.verify(pid,aid)
        if aid not in stale and a['evidence_source']=='real' and a['version']==latest[a['slot']]:kinds.add(a['artifact_type'])
        pending.extend(a['parent_artifact_ids'])
    return set(required)<=kinds


def state(store,pid):
    body=store.body(pid);stale=set(body.get('superseded_artifacts',[]))
    tasks={t['spec']['task_id']:t for t in store.tasks(pid)};artifacts=ArtifactStore(store)
    reports=[];registered=store.artifacts(pid)
    latest={}
    for a in registered:latest[a['slot']]=max(latest.get(a['slot'],0),a['version'])
    for a in registered:
        if a['artifact_type'] not in REVIEW_TYPES or a['artifact_id'] in stale:continue
        task=tasks.get(a['creator_task_id'])
        if (not task or task['status']!='completed' or a['artifact_id'] not in task['artifact_ids']
            or task['spec']['role_id']!=REVIEW_TYPES[a['artifact_type']]):continue
        try:
            _,p=artifacts.verify(pid,a['artifact_id']);doc=json.loads(p.read_text(encoding='utf8'))
            # Direct inputs are current; older revision provenance remains historical.
            for aid in a['parent_artifact_ids']:
                if aid in stale:raise ValueError('Review dependency superseded')
                parent,_=artifacts.verify(pid,aid)
                if parent['version']!=latest[parent['slot']]:raise ValueError('Review input version is no longer current')
            reports.append({'artifact_id':a['artifact_id'],'sha256':a['content_hash'],
                'stage':task['spec']['stage'],'role':task['spec']['role_id'],
                'verdict':doc.get('verdict',doc.get('overall','unknown')),'open_issue_count':len(doc.get('issues',[]))})
        except (ValueError,KeyError,OSError):continue
    pre=[r for r in reports if r['stage']=='preproduction_review' and r['role']=='content_reviewer']
    obligations=body.get('review_obligations',[])
    closures=body.get('review_obligation_closures',[])
    unresolved=[]
    for item in obligations:
        closed=False
        for proof in closures:
            if proof['obligation_id']!=item['id']:continue
            try:
                a,p=artifacts.verify(pid,proof['artifact_id'])
                if a['artifact_id'] in stale or a['evidence_source']!='real' or a['content_hash']!=proof['sha256']:continue
                report=json.loads(p.read_text(encoding='utf8'))
                if report.get('verdict',report.get('overall'))!='pass' or report.get('issues'):continue
                task=tasks.get(a['creator_task_id'])
                if (not task or task['spec']['stage']!=item['stage'] or task['status']!='completed'
                    or task['spec']['role_id']!=item.get('required_role','content_reviewer')
                    or item['id'] not in task['spec']['objective']):continue
                if not any(r['artifact_id']==a['artifact_id'] for r in reports):continue
                if not evidence_ready(artifacts,pid,a,item,stale):continue
                closed=True
            except (ValueError,KeyError,OSError):continue
        if not closed:unresolved.append(item)
    pre_ok=bool(pre) and all(r['verdict']=='pass' and not r['open_issue_count'] for r in pre)
    release=any(r['stage']=='release_review' and r['role']=='content_reviewer' and r['verdict']=='pass' and not r['open_issue_count'] for r in reports)
    film_roles={r['role'] for r in reports if r['stage']=='film_review' and r['verdict']=='pass' and not r['open_issue_count']}
    release=release and {'qa_engineer','visual_reviewer','audiovisual_reviewer','audience_reviewer'}<=film_roles
    return {'preproduction_content_accepted':pre_ok,'scoped_review_reports':reports,
        'unresolved_review_obligations':unresolved,'final_release_accepted':pre_ok and release and not unresolved,
        'review_progress_cn':{'content':'制作前内容审核通过' if pre_ok else '制作前内容审核未完成',
            'preproduction':'前期生产可按输入与独立许可执行' if pre_ok else '前期生产等待内容条件',
            'film':'成片审核待完成' if unresolved else '后置义务已核对',
            'release':'最终发布阻塞' if not (pre_ok and release and not unresolved) else '最终发布审核通过'}}


def register_obligations(scheduler,pid,source_id,items):
    """Explicit user-approved classifications; no model can close an obligation."""
    a,p=scheduler.artifacts.verify(pid,source_id)
    if a['artifact_type']!='content-review.json':raise ValueError('Review source required')
    doc=json.loads(p.read_text(encoding='utf8'))
    with scheduler.store.transaction():
        body=scheduler.store.body(pid);existing=body.setdefault('review_obligations',[])
        for item in items:
            if item['stage'] not in STAGES-{'preproduction_review'}:raise ValueError('Postproduction stage required')
            if item.get('required_role','content_reviewer') not in REVIEW_TYPES.values():raise ValueError('Independent review role required')
            if item['source_field'] not in ('issues','limitations'):raise ValueError('Review field required')
            if type(item['source_index']) is not int or not 0<=item['source_index']<len(doc[item['source_field']]):raise ValueError('Explicit source item required')
            original=doc[item['source_field']][item['source_index']]
            value=dict(item,source_artifact_id=source_id,source_sha256=a['content_hash'],source_value=original)
            value['id']=digest(value)
            if not any(x['id']==value['id'] for x in existing):existing.append(value)
        scheduler.store.put(pid,body)
        scheduler.store.event(pid,'review_obligations_registered','后置事项已登记，未解决前持续阻断最终发布。',source_artifact_id=source_id)
    return existing


def close_obligation(scheduler,pid,obligation_id,report_id):
    """Only a current, real independent review at the required stage can close it."""
    body=scheduler.store.body(pid)
    item=next(x for x in body.get('review_obligations',[]) if x['id']==obligation_id)
    a,p=scheduler.artifacts.verify(pid,report_id);task=scheduler.store.task(pid,a['creator_task_id'])
    current=state(scheduler.store,pid)['scoped_review_reports']
    doc=json.loads(p.read_text(encoding='utf8'))
    if (a['evidence_source']!='real' or task['spec']['stage']!=item['stage']
        or task['spec']['role_id']!=item.get('required_role','content_reviewer')
        or not any(r['artifact_id']==report_id for r in current) or doc.get('verdict',doc.get('overall'))!='pass' or doc.get('issues')):
        raise ValueError('Current real pass at obligation stage required')
    # A concrete obligation must be explicitly addressed, not merely associated with a pass.
    if obligation_id not in task['spec']['objective']:raise ValueError('Review must explicitly cover obligation')
    if not evidence_ready(scheduler.artifacts,pid,a,item,set(body.get('superseded_artifacts',[]))):
        raise ValueError('Actual registered obligation evidence is missing')
    with scheduler.store.transaction():
        body=scheduler.store.body(pid);records=body.setdefault('review_obligation_closures',[])
        value={'obligation_id':obligation_id,'artifact_id':report_id,'sha256':a['content_hash'],'at':now()}
        if not any(x['obligation_id']==obligation_id and x['artifact_id']==report_id for x in records):records.append(value)
        scheduler.store.put(pid,body)
        scheduler.store.event(pid,'review_obligation_closed','后置义务已由实际独立审核及具体证据关闭。',obligation_id=obligation_id,report_id=report_id)
