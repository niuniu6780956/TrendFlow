"""One separately approved attribution correction; ordinary revision limits stay unchanged."""
import json
from .models import ProductionTask,TeamPlan
from .planning import install_plan
from .store import digest,dumps
from .revisions import closure


def propose(scheduler,pid,report_id):
    store=scheduler.store;body=store.body(pid)
    if body.get('special_revisions'):raise ValueError('Attribution exception already installed')
    if len(body.get('revision_cycles',[]))!=2:raise ValueError('Expected two preserved ordinary revisions')
    report,path=scheduler.artifacts.verify(pid,report_id);review=json.loads(path.read_text(encoding='utf8'))
    reviewer=store.task(pid,report['creator_task_id'])
    if (report['artifact_type']!='content-review.json' or report_id in body.get('superseded_artifacts',[])
        or reviewer['status']!='completed' or review['verdict']!='partial'
        or report_id not in reviewer['artifact_ids']):raise ValueError('Current partial review required')
    scripts=[store.artifact(pid,a) for a in report['parent_artifact_ids'] if store.artifact(pid,a)['artifact_type']=='script.json']
    if len(scripts)!=1:raise ValueError('Unique current manuscript required')
    script=scripts[0];writer=store.task(pid,script['creator_task_id'])
    narration=next(store.artifact(pid,a) for a in writer['artifact_ids'] if store.artifact(pid,a)['artifact_type']=='narration.md')
    original=json.loads(scheduler.artifacts.verify(pid,script['artifact_id'])[1].read_text(encoding='utf8'))
    boards=[store.task(pid,d) for d in reviewer['spec']['dependencies'] if store.task(pid,d)['spec']['role_id']=='storyboard_director']
    if len(boards)!=1 or boards[0]['status']!='completed':raise ValueError('Formal storyboard required')
    board=boards[0];baseline=next(store.artifact(pid,a) for a in board['artifact_ids'] if store.artifact(pid,a)['artifact_type']=='storyboard.json')
    board_data=json.loads(scheduler.artifacts.verify(pid,baseline['artifact_id'])[1].read_text(encoding='utf8'))
    ids=['attribution_head_writer','attribution_storyboard_director','attribution_content_reviewer']
    editable=['S1','S2']
    if not set(editable)<=set(s['id'] for s in original['segments']):raise ValueError('Expected attribution segments')
    instructions={'editable_segment_ids':editable,'original_script':original,'approved_issue':review['issues'][0]}
    writer_spec=dict(writer['spec'],task_id=ids[0],gates=[],stage='attribution_revision',
        dependencies=list(dict.fromkeys([*writer['spec']['dependencies'],writer['spec']['task_id'],reviewer['spec']['task_id']])),
        output_budget=4096,objective='用户C.10专项授权来源限定修订。仅在必要处为首次1843/翻译陈述加“据IET资料”等明确来源限定；'
        '保护S3及所有范围外字段，保持段落顺序、ID、fact_ids，F1/F2仍为source_claim。不增加新事实。'
        '双稿逐字一致，完整输出双稿。范围：'+dumps(instructions))
    replacements={writer['spec']['task_id']:ids[0],board['spec']['task_id']:ids[1]}
    tasks=[ProductionTask.model_validate(writer_spec)]
    for old,tid in ((board,ids[1]),(reviewer,ids[2])):
        spec=json.loads(dumps(old['spec']));spec.update(task_id=tid,
            dependencies=list(dict.fromkeys(replacements.get(d,d) for d in spec['dependencies'])))
        for b in spec['required_artifacts']:
            if b.get('producer_task') in replacements:b['producer_task']=replacements[b['producer_task']]
            if b.get('artifact_id')==script['artifact_id']:b.update(artifact_id=None,producer_task=ids[0],output_name='script.json')
        if tid==ids[1]:
            spec.update(gates=['script'],stage='attribution_storyboard',objective='按新版实际双稿更新完整五镜。S01/S02首次出现1843/翻译陈述时，画面同步明确“据IET资料”，保持原事实ID与source_claim。参考完整基线，保留合法镜头ID、顺序及时间轴。未提供媒体的时长属于估算，不宣称实测。不得编造素材、参考图或授权。')
        else:
            spec.update(gates=[],stage='preproduction_review',objective='制作前独立内容审核。核对实际新版双稿和五镜的首次来源限定、事实覆盖、逐字证据引用、source_claim确定性、双稿一致性、分镜结构及估算时间轴合法性。所有事实与证据标准保持原样。'
                '本次不审核尚未制作的配音实测时长、音乐卡点、成片、字体音乐授权或视觉参考适配，这些已由宿主登记为后置审核义务并持续阻断最终发布；不得宣称它们已通过。'
                '只有制作前内容项目全部符合时才报告pass；任何内容不完整或误导仍需partial/revise，issues只记录本阶段实际问题，其他明确记入limitations。')
        tasks.append(ProductionTask.model_validate(spec))
    sources=[script,narration,baseline,report]
    affected=[a['artifact_id'] for a in store.artifacts(pid) if script['artifact_id'] in closure(scheduler.artifacts,pid,[a['artifact_id']])]
    record={'kind':'attribution_special','round':1,'max_rounds':1,'report_id':report_id,'segments':editable,
        'original_script':original,'task_ids':ids,'source_task_ids':[writer['spec']['task_id'],board['spec']['task_id'],reviewer['spec']['task_id']],
        'sources':[{'id':a['artifact_id'],'sha256':a['content_hash'],'version':a['version']} for a in sources],
        'affected_artifacts':affected,'affected_tasks':[board['spec']['task_id'],reviewer['spec']['task_id']],
        'preserve_timeline':True,'baseline_storyboard':baseline['artifact_id'],
        'baseline_timeline':[{k:s[k] for k in ('id','start','end')} for s in board_data['shots']]}
    plan=TeamPlan(source='user_approved',tasks=[*[ProductionTask.model_validate(t['spec']) for t in store.tasks(pid)],*tasks],note='C.10单独批准来源限定专项，普通两轮不变，最多3次独立许可。')
    value={'production_id':pid,'record':record,'base_plan_hash':body['plan_hash'],'plan':plan.model_dump(),
        'models':[scheduler.binding(t.model_dump()) for t in tasks],'max_calls':3}
    return dict(value,signature=digest(value))


def confirm(scheduler,pid,proposal):
    with scheduler.store.transaction():
        if propose(scheduler,pid,proposal['record']['report_id'])!=proposal:raise ValueError('Attribution scope changed')
        install_plan(scheduler.store,scheduler.registry,scheduler.artifacts,pid,proposal['plan'])
        body=scheduler.store.body(pid);body['special_revisions']=[dict(proposal['record'],signature=proposal['signature'])]
        scheduler.store.put(pid,body)
        scheduler.store.event(pid,'special_revision_confirmed','用户C.10单独批准来源限定修订，普通两轮限制不变。',signature=proposal['signature'])
    return proposal['record']
