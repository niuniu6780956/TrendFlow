"""SQLite is authoritative. Checkpoints contain execution cursors, never task truth."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4
import psutil
from .models import ProductionState


def now(): return datetime.now(timezone.utc).isoformat()
def dumps(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x): return hashlib.sha256(dumps(x).encode()).hexdigest()


class CollaborationStore:
    def __init__(self, root):
        self.root=Path(root).resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.root/'collaboration.sqlite3',timeout=15,isolation_level=None)
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''
            PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS productions(id TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS tasks(pid TEXT, id TEXT, spec TEXT NOT NULL, state TEXT NOT NULL,
                PRIMARY KEY(pid,id), FOREIGN KEY(pid) REFERENCES productions(id));
            CREATE TABLE IF NOT EXISTS artifacts(pid TEXT,id TEXT,slot TEXT,version INTEGER,body TEXT NOT NULL,
                PRIMARY KEY(pid,id), UNIQUE(pid,slot,version), FOREIGN KEY(pid) REFERENCES productions(id));
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,event_id TEXT UNIQUE,
                pid TEXT NOT NULL,body TEXT NOT NULL, FOREIGN KEY(pid) REFERENCES productions(id));
            CREATE TABLE IF NOT EXISTS attempts(pid TEXT,task TEXT,number INTEGER,id TEXT,body TEXT NOT NULL,
                PRIMARY KEY(pid,task,number), UNIQUE(id));
            CREATE TABLE IF NOT EXISTS grants(pid TEXT,task TEXT,number INTEGER,body TEXT NOT NULL,
                PRIMARY KEY(pid,task,number));
            CREATE TABLE IF NOT EXISTS approvals(pid TEXT,gate TEXT,subject TEXT,signature TEXT,body TEXT,
                PRIMARY KEY(pid,gate,subject,signature));
            CREATE TABLE IF NOT EXISTS leases(pid TEXT PRIMARY KEY,token TEXT,owner INTEGER,created REAL);
        ''')

    def close(self): self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK'); raise

    def body(self,pid):
        row=self.db.execute('SELECT body FROM productions WHERE id=?',(pid,)).fetchone()
        if row is None: raise ValueError('Unknown production')
        return json.loads(row[0])

    def put(self,pid,body):
        body['updated_at']=now()
        self.db.execute('UPDATE productions SET body=? WHERE id=?',(dumps(body),pid))

    def create(self,objective,mode='staged',duration=20):
        state=ProductionState(production_id=uuid4().hex,user_objective=objective,
            production_mode=mode,target_duration=duration,created_at=now(),updated_at=now())
        with self.transaction():
            self.db.execute('INSERT INTO productions VALUES(?,?)',(state.production_id,dumps(state.model_dump())))
            self.event(state.production_id,'production_created','创建制作项目；尚未授权付费调用。')
        return state.production_id

    def event(self,pid,kind,summary,task=None,role=None,**detail):
        self.body(pid)
        value={'event_id':uuid4().hex,'production_id':pid,'task_id':task,'role_id':role,
            'event_type':kind,'timestamp':now(),'summary':summary,**detail}
        cursor=self.db.execute('INSERT INTO events(event_id,pid,body) VALUES(?,?,?)',
            (value['event_id'],pid,dumps(value)))
        return cursor.lastrowid

    def events(self,pid,after=0,task=None,role=None,limit=1000):
        self.body(pid); result=[]
        for row in self.db.execute('SELECT seq,body FROM events WHERE pid=? AND seq>? ORDER BY seq LIMIT ?',
                                   (pid,after,min(max(limit,1),10000))):
            value=dict(json.loads(row['body']),position=row['seq'])
            if (task is None or value['task_id']==task) and (role is None or value['role_id']==role):result.append(value)
        return result

    def tasks(self,pid):
        self.body(pid)
        return [dict(spec=json.loads(r['spec']),**json.loads(r['state'])) for r in
            self.db.execute('SELECT spec,state FROM tasks WHERE pid=? ORDER BY rowid',(pid,))]

    def task(self,pid,tid):
        row=self.db.execute('SELECT spec,state FROM tasks WHERE pid=? AND id=?',(pid,tid)).fetchone()
        if row is None:raise ValueError('Unknown task in this production')
        return dict(spec=json.loads(row['spec']),**json.loads(row['state']))

    def update_task(self,pid,tid,**changes):
        old=self.task(pid,tid);state={k:v for k,v in old.items() if k!='spec'}
        if old['status']=='completed' and changes.get('status','completed')!='completed':
            raise ValueError('Completed tasks are immutable; create an explicitly authorized revision')
        state.update(changes)
        self.db.execute('UPDATE tasks SET state=? WHERE pid=? AND id=?',(dumps(state),pid,tid))

    def artifacts(self,pid):
        self.body(pid)
        return [json.loads(r[0]) for r in self.db.execute('SELECT body FROM artifacts WHERE pid=? ORDER BY rowid',(pid,))]

    def artifact(self,pid,aid):
        row=self.db.execute('SELECT body FROM artifacts WHERE pid=? AND id=?',(pid,aid)).fetchone()
        if row is None:raise ValueError('Unknown artifact in this production')
        return json.loads(row[0])

    def attempts(self,pid,tid=None):
        self.body(pid)
        sql='SELECT body FROM attempts WHERE pid=?'+(' AND task=?' if tid else '')+' ORDER BY rowid'
        return [json.loads(r[0]) for r in self.db.execute(sql,(pid,tid) if tid else (pid,))]

    def set_status(self,pid,status):
        with self.transaction():
            body=self.body(pid)
            if body['status'] in ('completed','cancelled'):raise ValueError('Terminal production')
            body['status']=status;self.put(pid,body)
            self.event(pid,{'paused':'production_paused','active':'production_resumed','cancelled':'production_cancelled'}[status],
                {'paused':'暂停：不再启动新任务；进行中的任务可完成。','active':'继续项目，保留已完成任务与执行收据。','cancelled':'取消项目，保留已发生的用量及收据。'}[status])
            if status=='cancelled':
                for row in self.tasks(pid):
                    if row['status'] not in ('completed','running','failed','interrupted'):
                        self.update_task(pid,row['spec']['task_id'],status='cancelled',reason='PRODUCTION_CANCELLED')

    def snapshot(self,pid):
        body=self.body(pid);tasks=self.tasks(pid);artifacts=self.artifacts(pid);attempts=self.attempts(pid)
        usage={'calls_reserved':len(attempts),'calls_started':0,'attempts_with_unknown_request_outcome':0,
               'reported_input_tokens':0,'reported_output_tokens':0,'attempts_missing_usage':0,'cost':None}
        for attempt in attempts:
            usage['calls_started']+=attempt.get('calls_started') or 0
            if attempt.get('calls_started') is None:usage['attempts_with_unknown_request_outcome']+=1
            u=attempt.get('result',{}).get('usage',{})
            for key in ('input_tokens','output_tokens'):usage['reported_'+key]+=u.get(key) or 0
            if attempt.get('calls_started')!=0 and (u.get('input_tokens') is None or u.get('output_tokens') is None):usage['attempts_missing_usage']+=1
        from collections import Counter
        from .artifacts import ArtifactStore
        status_labels={'pending':'等待调度','waiting_dependencies':'等待上游产物','ready':'可执行',
            'running':'正在执行','awaiting_authorization':'等待单次授权','blocked_model':'模型阻塞',
            'blocked_capability':'能力阻塞','blocked_input':'输入阻塞','completed':'任务已完成',
            'failed':'任务失败','cancelled':'任务已取消','interrupted':'结果或计费待核查'}
        retired=set(body.get('superseded_tasks',[]))
        task_map={t['spec']['task_id']:t for t in tasks}
        stale=set(body.get('superseded_artifacts',[]))
        review_outcomes=[]
        for artifact in artifacts:
            if artifact['artifact_type']!='content-review.json' or artifact['artifact_id'] in stale:
                continue
            try:
                _,path=ArtifactStore(self).verify(pid,artifact['artifact_id'])
                verdict=json.loads(path.read_text(encoding='utf-8'))['verdict']
            except (ValueError,KeyError,OSError):
                verdict='unknown'
            review_outcomes.append({'artifact_id':artifact['artifact_id'],'version':artifact['version'],'verdict':verdict})
        body.update(task_status_counts=dict(Counter(t['status'] for t in tasks)),
            active_task_status_counts=dict(Counter(t['status'] for t in tasks if t['spec']['task_id'] not in retired)),
            waiting_tasks=[t['spec']['task_id'] for t in tasks if t['status'] in ('pending','waiting_dependencies','awaiting_authorization') and t['spec']['task_id'] not in retired],
            task_status_details=[{'task_id':t['spec']['task_id'],'role_id':t['spec']['role_id'],
                'task_historical':t['spec']['task_id'] in retired,
                'status':t['status'],'label':status_labels.get(t['status'],'状态待核查'),
                'waiting_for':[d for d in t['spec']['dependencies'] if task_map[d]['status']!='completed'],
                'blocked_by':[d for d in t['spec']['dependencies'] if task_map[d]['status'] in ('failed','interrupted','cancelled') or task_map[d]['status'].startswith('blocked')],
                'outputs_historical':bool(t.get('artifact_ids')) and all(a in stale for a in t['artifact_ids'])} for t in tasks],
            current_review_outcomes=review_outcomes,
            content_review_accepted=bool(review_outcomes) and all(r['verdict']=='pass' for r in review_outcomes),
            content_revision_required=any(r['verdict'] in ('revise','partial') for r in review_outcomes))
        body.update(task_ids=[x['spec']['task_id'] for x in tasks],
            task_dependencies={x['spec']['task_id']:x['spec']['dependencies'] for x in tasks},
            artifact_ids=[a['artifact_id'] for a in artifacts],
            completed_tasks=[x['spec']['task_id'] for x in tasks if x['status']=='completed'],
            blocked_tasks=[x['spec']['task_id'] for x in tasks if x['status'].startswith('blocked') or x['status'] in ('failed','interrupted','awaiting_authorization')],
            usage_summary=usage,
            approval_state={f"{r['gate']}:{r['subject']}:{r['signature']}":json.loads(r['body']) for r in
                self.db.execute('SELECT * FROM approvals WHERE pid=?',(pid,))})
        from .review_stages import state
        staged=state(self,pid)
        if any(r['stage']=='preproduction_review' for r in staged['scoped_review_reports']):
            body['content_review_accepted']=False
        body.update(staged)
        return body

    @contextmanager
    def runner_lease(self,pid):
        token=uuid4().hex
        with self.transaction():
            self.body(pid);row=self.db.execute('SELECT * FROM leases WHERE pid=?',(pid,)).fetchone()
            if row:
                try:alive=abs(psutil.Process(row['owner']).create_time()-row['created'])<.1
                except psutil.Error:alive=False
                if alive:raise ValueError('Production runner is already active')
                self.db.execute('DELETE FROM leases WHERE pid=?',(pid,))
            self.db.execute('INSERT INTO leases VALUES(?,?,?,?)',(pid,token,os.getpid(),psutil.Process().create_time()))
            for task in self.tasks(pid):
                if task['status']=='running':
                    self.update_task(pid,task['spec']['task_id'],status='interrupted',reason='REQUEST_OUTCOME_OR_BILLING_UNKNOWN')
                    self.event(pid,'task_interrupted','上次运行意外中断；调用结果或计费未知，等待人工核查。',task['spec']['task_id'],task['spec']['role_id'])
                    for attempt in self.attempts(pid,task['spec']['task_id']):
                        if attempt['status']=='running':
                            attempt.update(status='interrupted',recovered_at=now(),billing_status='unknown')
                            self.db.execute('UPDATE attempts SET body=? WHERE pid=? AND task=? AND number=?',
                                (dumps(attempt),pid,task['spec']['task_id'],attempt['number']))
        try:yield token
        finally:
            self.db.execute('DELETE FROM leases WHERE pid=? AND token=?',(pid,token))
