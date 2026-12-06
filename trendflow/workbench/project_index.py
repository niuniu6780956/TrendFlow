"""Bounded discovery + stat-invalidated per-project records, isolated failures."""
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
from .security import bounded_path,identity

_lock=threading.RLock()
_scans={}
_records={}


def descend(path):
    try:return not path.is_symlink() and not (getattr(path.lstat(),'st_file_attributes',0)&0x400)
    except OSError:return False


def stamp(path):
    try:s=Path(path).stat();return [s.st_size,s.st_mtime_ns,s.st_ctime_ns]
    except OSError:return None


def discover(catalog,force=False):
    root=catalog.root;key=str(root);now=time.monotonic()
    catalog.db.execute('CREATE TABLE IF NOT EXISTS project_index(id TEXT PRIMARY KEY,path TEXT UNIQUE)')
    with _lock:
        if not force and now-_scans.get(key,-100)<30:return
        paths=[];count=0
        for folder in ('reports/production','reports/studio','reports/collaboration/c12','reports/collaboration/c13'):
            base=root/folder
            if not base.is_dir():continue
            for current,dirs,files in os.walk(base,followlinks=False):
                count+=1
                if count>12000:break
                dirs[:]=[d for d in dirs if d not in ('node_modules','artifacts','chapters','compositions','render-history','creative','web-data','uploads','logs','qa')
                         and descend(Path(current)/d)]
                if 'status.local.json' in files:
                    try:paths.append(bounded_path(Path(current)/'status.local.json',catalog.roots))
                    except (ValueError,OSError):pass
        for p in paths:catalog.db.execute('INSERT OR IGNORE INTO project_index VALUES(?,?)',(identity(p.parent),str(p)))
        catalog.db.commit()
        if len(_scans)>=64:_scans.pop(next(iter(_scans)))
        _scans[key]=now


def record(catalog,root,pid,title=None,kind=None,request=None):
    root=Path(root);p=root/'status.local.json';registry=root/'registry/collaboration.sqlite3'
    signature=[stamp(p),stamp(registry),stamp(str(registry)+'-wal'),title,kind]
    key=(str(catalog.root),str(root));cached=_records.get(key)
    if cached and cached[0]==signature:return {**cached[1],'id':pid,'request':request} if request else {**cached[1],'id':pid}
    row={'id':pid,'root':str(root),'title':title or root.name,'kind':kind or 'production','state':{},'status':'planned'}
    try:
        state=json.loads(bounded_path(p,catalog.roots).read_text(encoding='utf8')) if p.is_file() else {}
        if not isinstance(state,dict):raise ValueError('Invalid state object')
        if registry.is_file():
            r=bounded_path(registry,catalog.roots);con=sqlite3.connect(r.as_uri()+'?mode=ro',uri=True,timeout=1)
            try:
                first=con.execute('SELECT body FROM productions LIMIT 1').fetchone()
                if first:
                    body=json.loads(first[0]);title=title or body.get('user_objective')
                    if kind=='studio':state=body.get('chapter_engine',body.get('studio',state))
            finally:con.close()
        row.update(title=title or state.get('topic') or state.get('objective') or root.name,state=state,status=state.get('status','planned'),kind=kind or ('chapter' if 'chapters' in state else 'production'))
    except (ValueError,OSError,sqlite3.Error,TypeError):row.update(status='corrupt',error='项目状态或注册库损坏；其他项目仍可访问。')
    with _lock:
        if len(_records)>=4096:_records.pop(next(iter(_records)))
        _records[key]=(signature,row)
    return {**row,'request':request} if request else row


def rows(catalog,force=False):
    discover(catalog,force);result={}
    for pid,path in catalog.db.execute('SELECT id,path FROM project_index').fetchall():
        if Path(path).is_file():result[str(Path(path).parent)]=record(catalog,Path(path).parent,pid)
    for folder,label in [('reports/collaboration/c12/host-preview','C.12 · Ada 初版'),('reports/collaboration/c13/v2_host-candidate','C.13 · Ada V2'),('reports/collaboration/c13/v3_host-candidate','C.13 · Ada V3')]:
        p=catalog.root/folder
        if str(p) not in result and (p/'out/final.mp4').is_file():result[str(p)]={'id':identity(p),'root':str(p),'title':label,'kind':'historical','status':'historical_candidate','state':{}}
    for pid,raw in catalog.db.execute('SELECT id,body FROM projects').fetchall():
        try:
            body=json.loads(raw);p=body['config']['output_dir'];result[p]=record(catalog,p,pid,body['config']['topic'],'studio',body)
        except (ValueError,KeyError,TypeError):result['corrupt-'+pid]={'id':pid,'root':str(catalog.root/'reports/studio'/pid),'title':'损坏的项目记录','kind':'studio','state':{},'status':'corrupt','error':'项目请求损坏'}
    return sorted(result.values(),key=lambda r:(stamp(Path(r['root'])/'status.local.json') or [0,0])[1],reverse=True)
