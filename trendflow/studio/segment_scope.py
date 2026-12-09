"""Host segment scopes supplement, never replace, original project runner leases."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
import psutil

class ScopeBusy(ValueError):pass


class SegmentScopes:
    def __init__(self,root):
        self.path=Path(root)/'registry/segment-reviews.sqlite3';self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS segment_scopes(scope TEXT PRIMARY KEY,token TEXT,owner INTEGER,created REAL,kind TEXT)')
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=20)
        try:db.execute('PRAGMA busy_timeout=20000');yield db;db.commit()
        except BaseException:db.rollback();raise
        finally:db.close()
    def rows(self,db):
        rows=[]
        for scope,token,owner,created,kind in db.execute('SELECT * FROM segment_scopes').fetchall():
            try:live=abs(psutil.Process(owner).create_time()-created)<.1
            except psutil.Error:live=False
            if not live:db.execute('DELETE FROM segment_scopes WHERE scope=? AND token=?',(scope,token))
            else:rows.append({'scope':scope,'token':token,'owner':owner,'created':created,'kind':kind})
        return rows
    @contextmanager
    def hold(self,scope,kind,*,app=None,dependencies=()):
        token=uuid4().hex
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');rows=self.rows(db)
            reserved={scope,*dependencies}
            if any(r['scope'] in reserved|{'@compose','@plan-activate'} for r in rows):raise ScopeBusy('片段或直接依赖正在执行；请等待安全边界')
            if app is not None and kind=='review':
                lease=app.store.db.execute('SELECT owner,created FROM leases WHERE pid=?',(app.pid,)).fetchone()
                if lease:
                    try:live=abs(psutil.Process(lease[0]).create_time()-lease[1])<.1
                    except psutil.Error:live=False
                    host=next((r for r in rows if r['scope'] in ('@host-run','@agent-run') and (r['owner'],r['created'])==(lease[0],lease[1])),None)
                    if live and not host:raise ValueError('Production runner is already active; 非片段宿主任务持有工程锁')
            if scope in ('@compose','@plan-activate') and rows:raise ScopeBusy('仍有片段或人工审核在执行')
            for name in reserved:db.execute('INSERT INTO segment_scopes VALUES(?,?,?,?,?)',(name,token,os.getpid(),psutil.Process().create_time(),kind))
        try:yield token
        finally:
            with self.db() as db:db.execute('DELETE FROM segment_scopes WHERE token=?',(token,))
