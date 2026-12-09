"""E.2.1 application endpoints; all actual work uses original runner adapters."""
import json
from pathlib import Path
from fastapi import HTTPException
from ..collaboration.store import digest
from ..studio.chapters import ImportManifest
from ..studio.segment_planning import EditableSegmentPlan,PlanConflict
from ..studio.segment_queue import SegmentQueue


def install(app,database,cfg_for,validate_config,opened,local_plan,launch):
    def config(pid):
        with database() as db:body=cfg_for(pid,db)
        cfg=validate_config(body['config'],pid)
        if cfg.production_mode!='manual_segments':raise ValueError('请使用独立分段项目，不修改历史自动项目')
        manifest=ImportManifest.model_validate_json(Path(cfg.import_manifest).read_text(encoding='utf8')) if cfg.import_manifest else None
        return body,cfg,manifest
    def planner(pid):
        _,cfg,manifest=config(pid);return EditableSegmentPlan(cfg.output_dir,cfg,manifest)
    def project_context(engine,studio,sid):
        plan=EditableSegmentPlan(engine.root,getattr(engine,'source_config',engine.config),getattr(engine,'source_manifest',engine.manifest)).read(active=True)
        chosen=next((s for s in plan['segments'] if s['id']==sid),{}) if plan else {}
        feedback=[];experiences=[]
        with studio.db() as db:
            for other,raw in db.execute('SELECT id,body FROM segments'):
                row=json.loads(raw)
                feedback.extend({'segment':other,**r} for r in row.get('project_requirements',[]) if r.get('confirmed') and r.get('actor')=='user')
                if row.get('successful_rework') and (row.get('approval') or {}).get('actor')=='user':experiences.append(row['successful_rework'])
        result={'requirements':chosen.get('requirements',[]),'priority':chosen.get('priority',0),
                'review_priority':chosen.get('review_priority','normal'),'plan_version':plan['version'] if plan else None,
                'feedback':feedback[-5:],'experiences':experiences[-5:],'source':'explicit project-only requirements and evidenced feedback; never inferred global preference'}
        result['signature']=digest(result);return result

    @app.get('/api/projects/{pid}/editable-segment-plan')
    def read(pid:str):return planner(pid).read()

    @app.post('/api/projects/{pid}/editable-segment-plan')
    def edit(pid:str,value:dict):
        if set(value)-{'version','request_key','action','segment','patch','segments','at','formal_input'} or not {'version','request_key','action'}<=set(value):raise ValueError('计划编辑字段不符合契约')
        if value.get('formal_input'):
            from .security import bounded_path,storage_roots
            from ..studio.chapters import ChapterInput
            from ..config import ROOT
            ch=ChapterInput.model_validate(value['formal_input'])
            for ref in [*ch.files.values(),*ch.source_files.values()]:
                bounded_path(ref.path,storage_roots(ROOT))
                if ref.registry:bounded_path(Path(ref.registry)/'collaboration.sqlite3',storage_roots(ROOT))
        try:return planner(pid).mutate(**value)
        except PlanConflict as exc:raise HTTPException(409,str(exc)) from exc

    @app.get('/api/projects/{pid}/segment-queue')
    def queue(pid:str):
        _,cfg,_=config(pid)
        return {'items':SegmentQueue(cfg.output_dir).items(),'concurrency':{'global':2,'provider':1,'host_render':1},'paid_calls':0}

    @app.post('/api/projects/{pid}/segment-queue')
    def enqueue(pid:str,value:dict):
        if set(value)!={'request_key','segments'}:raise ValueError('请选择实际片段及独立队列请求键')
        body,cfg,manifest=config(pid);p=planner(pid).read()
        if not p['confirmed'] or not p['executable']:raise ValueError('先确认可执行的语义计划并补齐正式输入')
        ids=value['segments'];known={s['id'] for s in p['segments']}
        if not isinstance(ids,list) or not ids or not set(ids)<=known or len(set(ids))!=len(ids):raise ValueError('队列包含无效片段')
        if set(ids)&set(p['frozen_segments']):raise ValueError('冻结片段不可重新排队制作，请先明确解冻')
        preview=local_plan(body,pid)
        if not preview['executable']:raise ValueError('本地预检未通过：'+'；'.join(preview.get('missing',[]) or ['缺少正式输入或资源']))
        result=SegmentQueue(cfg.output_dir).enqueue(ids,value['request_key'],priorities={s['id']:s['priority'] for s in p['segments']})
        from .api import Launch
        result['job']=launch(pid,Launch(preview_signature=preview['signature'],idempotency_key=value['request_key'],
            operation='resume' if (Path(cfg.output_dir)/'chapter-project.local.json').is_file() else 'run',chapters=ids))
        return result

    @app.post('/api/projects/{pid}/segment-queue/{sid}/{action}')
    def control(pid:str,sid:str,action:str):
        if action not in ('pause','resume','cancel'):raise ValueError('未知队列控制')
        body,cfg,_=config(pid);queue=SegmentQueue(cfg.output_dir);result=queue.control(sid,action)
        if action=='resume':
            from .jobs import ACTIVE,recover
            with database() as db:active=any(recover(db,json.loads(r[0]))['status'] in ACTIVE for r in db.execute('SELECT body FROM jobs').fetchall())
            if not active:
                preview=local_plan(body,pid)
                if not preview['executable']:result['blocked']='恢复预检未通过；队列保留，未发送任何付费请求'
                else:
                    from .api import Launch
                    from uuid import uuid4
                    result['job']=launch(pid,Launch(preview_signature=preview['signature'],idempotency_key=uuid4().hex,operation='resume',chapters=[sid]))
        return result

    @app.post('/api/projects/{pid}/segments/{sid}/rework-preview')
    def rework(pid:str,sid:str,value:dict):
        if set(value)!={'text','start','end','signature'}:raise ValueError('返工必须绑定当前视频签名、区间及要求')
        with opened(pid) as (engine,studio):
            snap=studio.snapshot(sid)
            if digest(snap)!=value['signature']:raise HTTPException(409,'片段视频已变化，请重选实际版本')
            ch=next(c for c in engine.manifest.chapters if c.id==sid)
            from .dialogue import plan
            context={'version':snap['version'],'duration':ch.duration,'files':{k:{'sha256':v} for k,v in snap['files'].items()},'documents':{'src/data.js':{'chapters':[engine.chapter_plan(ch)]}}}
            creative=plan(value['text'],context,value['start'],value['end'])
            from ..studio.segment_tasks import SegmentTaskAdapter
            return SegmentTaskAdapter(engine).prepare(sid,purpose='rework',text=value['text'],creative_plan=creative,context=project_context(engine,studio,sid))

    @app.get('/api/projects/{pid}/segments/{sid}/agent-preview')
    def agent_preview(pid:str,sid:str,role:str='audiovisual_reviewer'):
        if role not in ('visual_reviewer','audiovisual_reviewer','audience_reviewer'):raise ValueError('只预览原专业审片岗位')
        with opened(pid) as (engine,studio):
            from ..studio.segment_tasks import SegmentTaskAdapter
            result=SegmentTaskAdapter(engine).prepare(sid,purpose='professional',context=project_context(engine,studio,sid))
            result['units']=[u for u in result['units'] if u['role_id']==role]
            return result

    @app.get('/api/projects/{pid}/topic-segment-preview')
    def topic(pid:str):
        _,cfg,_=config(pid)
        from ..studio.segment_tasks import topic_preview
        return topic_preview(cfg)

    @app.get('/api/projects/{pid}/segment-agent-tasks/{tid}/preview')
    def task_preview(pid:str,tid:str):
        with opened(pid) as (engine,studio):
            from ..studio.segment_tasks import SegmentTaskAdapter
            return SegmentTaskAdapter(engine).preview(tid)

    @app.get('/api/projects/{pid}/segment-agent-tasks/{tid}/handoff')
    def task_handoff(pid:str,tid:str):
        with opened(pid) as (engine,_):
            from ..studio.segment_tasks import SegmentTaskAdapter
            return SegmentTaskAdapter(engine).handoff(tid)

    @app.post('/api/projects/{pid}/segment-agent-tasks/{tid}/execute')
    async def task_execute(pid:str,tid:str,value:dict):
        if not getattr(app.state,'allow_worker',False):raise HTTPException(409,'当前服务禁止任务执行')
        if set(value)!={'preview'}:raise ValueError('必须提交已核对的精确单任务预览')
        with opened(pid) as (engine,studio):
            from ..studio.segment_tasks import SegmentTaskAdapter
            adapter=SegmentTaskAdapter(engine)
            task_record=engine.body().get('segment_agent_tasks',{}).get(tid)
            if not task_record:raise ValueError('未知片段任务')
            await adapter.run_one(tid,value['preview'],current_context=project_context(engine,studio,task_record['segment_id']))
            row=engine.store.task(engine.pid,tid)
            return {'task_id':tid,'status':row['status'],'attempts':len(engine.store.attempts(engine.pid,tid)),
                    'artifact_ids':row.get('artifact_ids',[]),'automatic_retry':False,'fee':'see original receipt; unknown if not reported'}

    @app.get('/api/projects/{pid}/e1-segment-preview')
    def e1(pid:str):
        with database() as db:body=cfg_for(pid,db)
        cfg=validate_config(body['config'],pid)
        from ..studio.segment_tasks import e1_preview
        return e1_preview(cfg)
