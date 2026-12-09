"""Detached local renderer: survives browser refresh; cannot call remote models."""
import asyncio
import json
import sqlite3
import sys
from pathlib import Path
from ..studio.config import ProductionConfig
from ..studio.service import open_production
from ..creative_memory import CreativeLibrary


class ProjectCreativeLibrary(CreativeLibrary):
    """Web project identity remains stable before the engine creates its own ID."""
    def search(self,query,**kwargs):
        if kwargs.get('project_id')==getattr(self,'engine_pid',None) and getattr(self,'web_pid',None):kwargs['project_id']=self.web_pid
        return super().search(query,**kwargs)


def main():
    from .jobs import connect,transition,identity
    request=Path(sys.argv[1]).resolve();db=connect(request.parents[2]/'studio.sqlite3');jid=request.parent.name
    lib=None;app=None;status='failed';reason=None;code=None;stage='读取任务';missing=[]
    from .control import JobControl,Cancelled
    control=JobControl(request.parents[2]/'studio.sqlite3',jid);control.__enter__()
    calls={'model_calls':0,'tts_calls':0,'media_uploads':0}
    try:
        transition(db,jid,'running',**identity(__import__('os').getpid(),request))
        payload=json.loads(request.read_text(encoding='utf8'))
        stage='读取生产配置'
        cfg=ProductionConfig.model_validate(json.loads(Path(payload['config']).read_text(encoding='utf8')))
        formal=payload.get('operation') in ('produce','produce_resume')
        if not cfg.import_manifest and not formal:raise ValueError('Web worker requires imported local inputs')
        from .preflight import check
        stage='重新核对输入与许可'
        authorizer=None;scope={}
        if formal:
            from .authorization import Authorizer
            authorizer=Authorizer(request.parents[2]/'studio.sqlite3',payload['authorization_id'],payload['pid'])
            consent=authorizer.record(db);scope=consent['scope']
            authorizer.verify(cfg)
            if consent['request']['plan']!=payload['input_signature']:raise ValueError('Production authorization changed')
            verified={'executable':True,'signature':payload['input_signature'],'issues':[]}
        else:verified=check(cfg,Path(payload['root']),payload.get('creative'),payload['pid'],operation=payload['operation'],patch=payload.get('patch'),chapter=payload.get('chapter'))
        missing=verified['issues']
        if not verified['executable'] or verified['signature']!=payload.get('input_signature'):raise ValueError('WORKER_PREFLIGHT_CHANGED')
        stage='初始化素材库'
        lib=ProjectCreativeLibrary(payload['creative']) if payload['creative'] else None
        stage='初始化生产工程'
        app=open_production(cfg,resume=payload['operation'] in ('resume','revise','compose','produce_resume'),creative_memory=lib,allow_paid=bool(formal and scope.get('roles')),allow_tts=bool(formal and scope.get('tts')),allow_media=bool(formal and scope.get('media')),**({'authorizer':authorizer} if formal else {}))
        control.app=app
        control.checkpoint()
        if lib:lib.engine_pid=app.pid;lib.web_pid=payload['pid']
        if payload['operation']=='revise':app.revise(payload['chapter'],payload['patch'])
        stage='执行本地生产'
        if payload['operation']=='compose':
            from ..studio.segments import SegmentStudio
            gate=SegmentStudio(app).gate()
            if not gate['allowed'] or gate['signature']!=payload.get('segment_signature'):raise ValueError('分段认可或输入在启动后变化')
            asyncio.run(app.compose());result=app.state()
        else:result=asyncio.run(app.run(chapter_id=payload.get('chapter'),chapter_ids=payload.get('chapters'))) if cfg.production_mode=='manual_segments' else asyncio.run(app.run())
        control.checkpoint();status='blocked' if result['status'].startswith('blocked') else 'completed'
        if status=='blocked':reason='原生产校验或资源门禁阻止执行；请查看对应工程证据。';code='ENGINE_BLOCKED'
    except Cancelled:
        status='cancelled';reason='已在安全边界停止本轮任务，已完成产物与原收据保留。';code='USER_CANCELLED'
        if app and hasattr(app,'authorizer') and app.authorizer:
            reason+='在途远程请求按原截止时间收尾，供应商执行/实际费用可能未知，未自动重发。'
        if app:app.update(status='cancelled',reason=reason);app.event('production_cancelled',reason)
    except BaseException as exc:
        status='failed';reason=stage+'失败：'+type(exc).__name__+'；未自动重试。';code='WORKER_PREFLIGHT_CHANGED' if str(exc)=='WORKER_PREFLIGHT_CHANGED' else type(exc).__name__
    finally:
        if app and getattr(app.config,'production_mode','automatic')=='manual_segments' and status in ('cancelled','failed'):
            try:
                from ..studio.segments import SegmentStudio
                studio=SegmentStudio(app)
                sid=app.state().get('current_chapter')
                if sid and studio.get(sid)['state'] in ('producing','queued','revising','technical_review','professional_review'):
                    studio.phase(sid,'cancelled' if status=='cancelled' else 'failed',reason or code or status)
            except (ValueError,OSError,sqlite3.Error):pass
        if app and hasattr(app,'authorizer') and app.authorizer:
            try:
                units=app.body()['studio']['units'];calls={'model_calls':sum(u['group']!='tts' for u in units.values()),'tts_calls':sum(u['group']=='tts' for u in units.values()),'media_uploads':sum(bool(u['preview'].get('media_ids')) for u in units.values())}
            except Exception: calls={'model_calls':None,'tts_calls':None,'media_uploads':None}
        for value in (app,lib):
            if value:
                try:value.close()
                except Exception:
                    if status=='completed':status='failed';reason='本地资源关闭失败；保留产物待核对。';code='CLEANUP_FAILED'
        transition(db,jid,status,reason=reason,error_code=code,failure_stage=stage if status=='failed' else None,missing=missing,**calls)
        control.__exit__(None,None,None)
        db.close()


if __name__=='__main__':main()
