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
    try:
        transition(db,jid,'running',**identity(__import__('os').getpid(),request))
        payload=json.loads(request.read_text(encoding='utf8'))
        stage='读取生产配置'
        cfg=ProductionConfig.model_validate(json.loads(Path(payload['config']).read_text(encoding='utf8')))
        if not cfg.import_manifest:raise ValueError('Web worker requires imported local inputs')
        from .preflight import check
        stage='重新核对输入与许可'
        verified=check(cfg,Path(payload['root']),payload.get('creative'),payload['pid'],operation=payload['operation'],patch=payload.get('patch'),chapter=payload.get('chapter'))
        missing=verified['issues']
        if not verified['executable'] or verified['signature']!=payload.get('input_signature'):raise ValueError('WORKER_PREFLIGHT_CHANGED')
        stage='初始化素材库'
        lib=ProjectCreativeLibrary(payload['creative']) if payload['creative'] else None
        stage='初始化生产工程'
        app=open_production(cfg,resume=payload['operation'] in ('resume','revise'),creative_memory=lib,allow_paid=False,allow_tts=False,allow_media=False)
        if lib:lib.engine_pid=app.pid;lib.web_pid=payload['pid']
        if payload['operation']=='revise':app.revise(payload['chapter'],payload['patch'])
        stage='执行本地生产'
        result=asyncio.run(app.run());status='blocked' if result['status'].startswith('blocked') else 'completed'
        if status=='blocked':reason='原生产校验或资源门禁阻止执行；请查看对应工程证据。';code='ENGINE_BLOCKED'
    except BaseException as exc:
        status='failed';reason=stage+'失败：'+type(exc).__name__+'；未自动重试。';code='WORKER_PREFLIGHT_CHANGED' if str(exc)=='WORKER_PREFLIGHT_CHANGED' else type(exc).__name__
    finally:
        for value in (app,lib):
            if value:
                try:value.close()
                except Exception:
                    if status=='completed':status='failed';reason='本地资源关闭失败；保留产物待核对。';code='CLEANUP_FAILED'
        transition(db,jid,status,reason=reason,error_code=code,failure_stage=stage if status=='failed' else None,missing=missing,model_calls=0,tts_calls=0,media_uploads=0)
        db.close()


if __name__=='__main__':main()
