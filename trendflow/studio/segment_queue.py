"""Persistent segment selection/control consumed by the existing host Worker."""
import asyncio
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from ..collaboration.store import digest,now


class SegmentCancelled(Exception):pass


class SegmentQueue:
    def __init__(self,root):
        self.path=Path(root)/'registry/segment-reviews.sqlite3';self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS segment_queue(id TEXT PRIMARY KEY,body TEXT);
                CREATE TABLE IF NOT EXISTS queue_requests(request_key TEXT PRIMARY KEY,signature TEXT,result TEXT);''')
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=20)
        try:db.execute('PRAGMA busy_timeout=20000');yield db;db.commit()
        except BaseException:db.rollback();raise
        finally:db.close()
    def items(self):
        with self.db() as db:return sorted([json.loads(r[0]) for r in db.execute('SELECT body FROM segment_queue')],key=lambda x:(-x['priority'],x['at']))
    def state(self,sid):return next((x['state'] for x in self.items() if x['segment']==sid),None)
    def enqueue(self,segments,request_key,*,priorities=None):
        if not segments or len(set(segments))!=len(segments) or len(segments)>200:raise ValueError('请选择不重复的实际片段')
        if not 12<=len(request_key)<=100:raise ValueError('队列幂等键无效')
        signature=digest([segments,priorities or {}])
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');old=db.execute('SELECT signature,result FROM queue_requests WHERE request_key=?',(request_key,)).fetchone()
            if old:
                if old[0]!=signature:raise ValueError('队列幂等键范围变化')
                return json.loads(old[1])
            rows=[]
            for sid in segments:
                prior=db.execute('SELECT body FROM segment_queue WHERE id=?',(sid,)).fetchone()
                if prior and json.loads(prior[0])['state'] in ('running','paused','cancel_requested'):raise ValueError('片段已执行或暂停，先核对后恢复')
                row={'segment':sid,'state':'queued','priority':(priorities or {}).get(sid,0),'at':now(),'history':json.loads(prior[0]).get('history',[]) if prior else []}
                db.execute('INSERT OR REPLACE INTO segment_queue VALUES(?,?)',(sid,json.dumps(row)))
                rows.append(row)
            result={'items':rows,'renderer':'existing_worker','paid_calls':0};db.execute('INSERT INTO queue_requests VALUES(?,?,?)',(request_key,signature,json.dumps(result)))
        return result
    def update(self,sid,state,reason=''):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');old=db.execute('SELECT body FROM segment_queue WHERE id=?',(sid,)).fetchone()
            if not old:return
            row=json.loads(old[0]);row['history'].append({'state':state,'at':now(),'reason':reason})
            if row['state'] not in ('paused','cancel_requested','cancelled') or state in ('cancelled','failed'):row['state']=state
            db.execute('UPDATE segment_queue SET body=? WHERE id=?',(json.dumps(row),sid))
    def control(self,sid,action):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');old=db.execute('SELECT body FROM segment_queue WHERE id=?',(sid,)).fetchone()
            if not old:raise ValueError('片段未进入队列')
            row=json.loads(old[0]);state=row['state']
            if action=='pause' and state in ('queued','running'):row['state']='paused'
            elif action=='resume' and state=='paused':row['state']='queued'
            elif action=='cancel' and state not in ('completed','cancelled'):row['state']='cancel_requested' if state=='running' else 'cancelled'
            elif (action,state) not in (('pause','paused'),('resume','queued'),('cancel','cancelled'),('cancel','cancel_requested')):raise ValueError('当前片段状态不能执行此控制操作')
            row['history'].append({'action':action,'at':now()});db.execute('UPDATE segment_queue SET body=? WHERE id=?',(json.dumps(row),sid))
            return row
    async def checkpoint(self,sid):
        state=self.state(sid)
        if state in ('cancel_requested','cancelled'):
            self.update(sid,'cancelled');raise SegmentCancelled('该片段已在安全边界取消，其他片段可继续')
        # Pauses do not occupy the render engine before dispatch. Once a render
        # has started it completes to the original safe boundary, no broad kill.
        if state=='paused':return False
        return True
