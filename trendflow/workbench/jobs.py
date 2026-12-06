"""One SQLite/CAS lifecycle for launcher, worker and recovery readers."""
import json
import os
from pathlib import Path
import sqlite3
import time
import psutil

ACTIVE={'reserved','running'}
TERMINAL={'completed','failed','blocked','interrupted'}


def load(db,jid):
    row=db.execute('SELECT body FROM jobs WHERE id=?',(jid,)).fetchone()
    return json.loads(row[0]) if row else None


def transition(db,jid,status,**changes):
    """Compare-and-swap protects a final receipt against late launcher writes."""
    for _ in range(20):
        row=db.execute('SELECT body FROM jobs WHERE id=?',(jid,)).fetchone()
        if not row:raise ValueError('Unknown local job')
        before=json.loads(row[0])
        if before['status'] in TERMINAL:return before
        if status not in ACTIVE|TERMINAL:raise ValueError('Invalid job transition')
        if before['status']=='running' and status=='reserved':return before
        after={**before,**changes,'status':status,'updated_at':time.time()}
        if status in TERMINAL:after['finished_at']=time.time()
        changed=db.execute('UPDATE jobs SET body=? WHERE id=? AND body=?',(json.dumps(after),jid,row[0])).rowcount
        if changed:db.commit();return after
    raise RuntimeError('Job update contention exceeded bound')


def identity(pid,request_path):
    process=psutil.Process(pid)
    return {'pid':pid,'process_created':process.create_time(),'request_path':str(Path(request_path).resolve())}


def alive(job):
    if job['status'] not in ACTIVE:return False
    if not job.get('pid'):return job['status']=='reserved' and time.time()-job.get('reserved_at',0)<30
    try:
        p=psutil.Process(job['pid']);cmd=p.cmdline()
        return (job.get('process_created') is not None and abs(p.create_time()-job['process_created'])<.01
                and 'trendflow.workbench.worker' in cmd and any(str(Path(x).resolve())==job.get('request_path') for x in cmd if x.endswith('request.local.json')))
    except (psutil.Error,OSError,ValueError):return False


def recover(db,job):
    if job and job['status'] in ACTIVE and not alive(job):
        return transition(db,job['id'],'interrupted',reason='后台进程身份失效或已退出；没有自动重试。',error_code='WORKER_IDENTITY_LOST')
    return job


def connect(path):
    db=sqlite3.connect(path,timeout=20);db.execute('PRAGMA busy_timeout=20000');return db
