"""Local Segment Studio adapter. No arbitrary paths, commands or paid dispatch."""
import json
from contextlib import contextmanager
from pathlib import Path
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from ..studio.segments import SegmentStudio, ReviewConflict
from ..studio.service import open_production
from ..studio.chapters import ImportManifest
from ..collaboration.store import digest
from .catalog import Catalog


class Review(BaseModel):
    model_config=ConfigDict(extra='forbid')
    revision:int=Field(ge=0)
    action:Literal['approve','reject','unfreeze']
    signature:str=Field(min_length=64,max_length=64)
    request_key:str=Field(min_length=12,max_length=100)
    text:str=Field(default='',max_length=4000)
    start:float|None=None
    end:float|None=None


def install(app,root,database,library,cfg_for,validate_config):
    @contextmanager
    def opened(pid):
        with database() as db:body=cfg_for(pid,db)
        cfg=validate_config(body['config'],pid)
        if cfg.production_mode!='manual_segments':raise ValueError('历史自动项目未转换；请复制为独立人工审核项目')
        if not cfg.import_manifest or not (Path(cfg.output_dir)/'chapter-project.local.json').is_file():
            raise ValueError('尚未生成独立片段；先检查导入清单并制作本地工程')
        with library() as lib:
            engine=open_production(cfg,resume=True,creative_memory=lib if body['use_memory'] else None)
            try:yield engine,SegmentStudio(engine,feedback_memory=lib)
            finally:engine.close()

    @app.get('/api/projects/{pid}/segments')
    def segments(pid:str):
        with database() as db:
            saved=db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()
            if not saved:
                Catalog(root,db).get(pid)
                return {'mode':'automatic','segments':[],'historical_read_only':True}
            body=json.loads(saved[0])
        cfg=validate_config(body['config'],pid)
        if cfg.production_mode!='manual_segments':return {'mode':'automatic','segments':[]}
        if not (Path(cfg.output_dir)/'chapter-project.local.json').is_file():
            manifest=ImportManifest.model_validate_json(Path(cfg.import_manifest).read_text(encoding='utf8')) if cfg.import_manifest else None
            return {'mode':'manual_segments','segments':[{'id':c.id,'name':c.title,'order':i,'target_duration':c.duration,'state':'planned','revision':0} for i,c in enumerate(manifest.chapters)] if manifest else [],
                    'gate':{'allowed':False,'blockers':['尚未生成真实片段；主题项目需要先完成内容阶段及独立授权']}}
        with opened(pid) as (engine,studio):
            rows=studio.list()
            with database() as db:
                cat=Catalog(root,db)
                for row in rows:
                    if not row.get('current') and row.get('approval'):row['signature']=row['approval']['signature']
                    if row.get('current'):
                        row['continuity']=studio.continuity(row['id'])
                        contract=row['continuity']
                        try:row['continuity_signature']=digest({'contract':contract,'neighbours':{other:studio.snapshot(other)['video_sha256'] for other in (contract['previous'],contract['next']) if other}})
                        except (ValueError,OSError):row['continuity_signature']=None
                        item=engine.state()['chapters'][row['id']];workspace=Path(item['workspace'])
                        row['signature']=digest(row['current'])
                        row['video_url']=cat.file_handle(workspace/'out/final.mp4',{'project':pid,'segment':row['id'],'version':item['version']})
                        row['versions']=[]
                        for artifact in engine.store.artifacts(engine.pid):
                            if artifact['slot']==row['id']+'/video':
                                _,path=engine.artifacts.verify(engine.pid,artifact['artifact_id'])
                                row['versions'].append({'label':'V'+str(artifact['version']), 'url':cat.file_handle(path,{'project':pid,'segment':row['id'],'version':artifact['version']})})
                        row['versions'].append({'label':'当前 V'+str(item['version']),'url':row['video_url']})
                        row['subtitles']=json.loads((workspace/'narration/captions.json').read_text(encoding='utf8')) if (workspace/'narration/captions.json').is_file() else None
            return {'mode':'manual_segments','brief':studio.brief(),'segments':rows,'gate':studio.gate(),
                    'cost':{'new_model_calls':0,'new_tts_calls':0,'new_uploads':0,'actual_fees':'unknown'},
                    'limitations':['专业审片未登记时禁止正式合成','自然语言意见生成修改计划，须提交明确的受控视觉补丁','拆分合并需要新的双稿、时间轴及审核输入，不能伪造']}

    @app.post('/api/projects/{pid}/segments/{sid}/review')
    def review(pid:str,sid:str,value:Review):
        try:
            with opened(pid) as (_,studio):return studio.review(sid,**value.model_dump(),isolated_test=bool(getattr(app.state,'segment_test_mode',False)))
        except ReviewConflict as exc:raise HTTPException(409,str(exc)) from exc

    @app.get('/api/projects/{pid}/segment-composition-preview')
    def composition(pid:str):
        with opened(pid) as (_,studio):return studio.gate()

    @app.get('/api/projects/{pid}/segment-plan')
    def plan(pid:str):
        from ..studio.segment_contracts import plan_imports
        with database() as db:body=cfg_for(pid,db)
        cfg=validate_config(body['config'],pid)
        if not cfg.import_manifest:return {'segments':[],'blocked':['需要正式章节输入，不将估算语音当作实测时间'],'paid_calls':0}
        manifest=ImportManifest.model_validate_json(Path(cfg.import_manifest).read_text(encoding='utf8'))
        return {'segments':[p.model_dump() for p in plan_imports(manifest)],'paid_calls':0,
                'timing':'declared targets; original measured voice contracts retained',
                'split_merge':'requires new formally validated manuscript/voice/caption dependencies; no silent audio cuts'}

    @app.post('/api/projects/{pid}/segments/{sid}/plan')
    def edit_plan(pid:str,sid:str,value:dict):
        if set(value)-{'revision','name','requirements'} or 'revision' not in value:raise ValueError('仅允许修改片段名称和设计要求；不伪造新的正式输入')
        with opened(pid) as (_,studio):return studio.edit_plan(sid,**value)

    @app.post('/api/projects/{pid}/segment-compose')
    def compose(pid:str):
        # A plan is required even after gate approval; launch remains the existing
        # worker endpoint with operation=compose and its usual idempotency guard.
        with opened(pid) as (_,studio):gate=studio.gate()
        if not gate['allowed']:raise HTTPException(409,{'message':'正式合成尚未获准','blockers':gate['blockers']})
        return {'allowed':True,'execution_endpoint':f'/api/projects/{pid}/execute','operation':'compose','requires':'current project preview signature and unique idempotency key'}

    @app.post('/api/projects/{pid}/segments/{sid}/evidence')
    def evidence(pid:str,sid:str,value:dict):
        if set(value)-{'revision','signature','reports','continuity_signature'} or not {'revision','signature'}<=set(value):raise ValueError('审核证据字段无效')
        from ..studio.imports import ImportedFile
        from .security import bounded_path,storage_roots
        for ref in (value.get('reports') or {}).values():
            r=ImportedFile.model_validate(ref);bounded_path(r.path,storage_roots(root))
            if r.registry:bounded_path(Path(r.registry)/'collaboration.sqlite3',storage_roots(root))
        with opened(pid) as (_,studio):return studio.evidence(sid,**value)

    @app.get('/api/projects/{pid}/segment-conversion-preview')
    def conversion(pid:str):
        with database() as db:body=cfg_for(pid,db)
        return {'source_project':pid,'source_signature':digest(body),'mutated':False,
                'target_mode':'manual_segments','copy_required':True,'paid_calls':0,
                'blockers':['需独立工程导入清单及各片段真实输入；原收费授权不复制'],
                'config':{**body['config'],'production_mode':'manual_segments','output_dir':'new independent workspace required'}}
