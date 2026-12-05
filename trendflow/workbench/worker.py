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
    payload=json.loads(Path(sys.argv[1]).read_text(encoding='utf8'));cfg=ProductionConfig.model_validate(json.loads(Path(payload['config']).read_text(encoding='utf8')))
    if not cfg.import_manifest:raise ValueError('Web worker only executes imported local projects')
    lib=ProjectCreativeLibrary(payload['creative']) if payload['creative'] else None;app=None
    try:
        app=open_production(cfg,resume=payload['operation'] in ('resume','revise'),creative_memory=lib,allow_paid=False,allow_tts=False,allow_media=False)
        if lib:lib.engine_pid=app.pid;lib.web_pid=payload['pid']
        if payload['operation']=='revise':app.revise(payload['chapter'],payload['patch'])
        result=asyncio.run(app.run());status='blocked' if result['status'].startswith('blocked') else 'completed'
    except Exception as exc:status='failed'
    finally:
        if app:app.close()
        if lib:lib.close()
        db=sqlite3.connect(payload['db']);row=db.execute('SELECT body FROM jobs WHERE id=?',(payload['job'],)).fetchone()
        if row:
            body=json.loads(row[0]);body.update(status=status,model_calls=0,tts_calls=0,media_uploads=0)
            db.execute('UPDATE jobs SET body=? WHERE id=?',(json.dumps(body),payload['job']));db.commit()
        db.close()


if __name__=='__main__':main()
