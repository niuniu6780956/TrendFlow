import json
from pathlib import Path
import sqlite3

from ..config import ROOT
from ..service import save,now
from .models import ProductionTask

SCHEMA='''
CREATE TABLE IF NOT EXISTS production_tasks(task_id TEXT PRIMARY KEY,status TEXT NOT NULL,stage TEXT NOT NULL,updated_at TEXT NOT NULL,data_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS production_events(id INTEGER PRIMARY KEY,task_id TEXT NOT NULL,observed_at TEXT NOT NULL,stage TEXT NOT NULL,kind TEXT NOT NULL,payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stage_attempts(id INTEGER PRIMARY KEY,task_id TEXT NOT NULL,stage TEXT NOT NULL,started_at TEXT NOT NULL,finished_at TEXT,status TEXT NOT NULL,metrics_json TEXT,error_json TEXT);
CREATE TABLE IF NOT EXISTS production_sources(task_id TEXT NOT NULL,source_id TEXT NOT NULL,url TEXT NOT NULL,retrieved_at TEXT NOT NULL,sha256 TEXT NOT NULL,path TEXT NOT NULL,metadata_json TEXT NOT NULL,PRIMARY KEY(task_id,source_id));
CREATE TABLE IF NOT EXISTS production_claims(task_id TEXT NOT NULL,claim_id TEXT NOT NULL,statement TEXT NOT NULL,source_id TEXT NOT NULL,quote TEXT NOT NULL,status TEXT NOT NULL,PRIMARY KEY(task_id,claim_id));
'''


class ProductionStore:
    def __init__(self,path=None):
        self.path=Path(path or ROOT/'data/production.sqlite3');self.path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path,timeout=30);self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL');self.db.executescript(SCHEMA)
    def close(self):self.db.close()
    def put(self,task):
        task.updated_at=now();payload=task.model_dump(mode='json')
        with self.db:self.db.execute('INSERT INTO production_tasks VALUES(?,?,?,?,?) ON CONFLICT(task_id) DO UPDATE SET status=excluded.status,stage=excluded.stage,updated_at=excluded.updated_at,data_json=excluded.data_json',
            (task.task_id,task.status,task.stage,task.updated_at,json.dumps(payload,ensure_ascii=False)))
        workspace=Path(task.workspace)
        if workspace.exists():save(workspace/'production-task.json',payload)
    def get(self,identifier):
        row=self.db.execute('SELECT data_json FROM production_tasks WHERE task_id=?',(identifier,)).fetchone()
        if not row:raise KeyError('Unknown production task')
        return ProductionTask.model_validate_json(row[0])
    def event(self,task,kind,payload):
        stamp=now()
        with self.db:self.db.execute('INSERT INTO production_events(task_id,observed_at,stage,kind,payload_json) VALUES(?,?,?,?,?)',
            (task.task_id,stamp,task.stage,kind,json.dumps(payload,ensure_ascii=False)))
        with (Path(task.workspace)/'logs/production-events.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'time':stamp,'stage':task.stage,'kind':kind,**payload},ensure_ascii=False)+'\n')
    def sources(self,task,rows):
        with self.db:
            for row in rows:self.db.execute('INSERT OR REPLACE INTO production_sources VALUES(?,?,?,?,?,?,?)',
                (task.task_id,row['id'],row['url'],row['retrieved_at'],row['sha256'],row['path'],json.dumps({k:v for k,v in row.items() if k!='body'},ensure_ascii=False)))
    def claims(self,task,facts):
        with self.db:
            for fact in facts:self.db.execute('INSERT OR REPLACE INTO production_claims VALUES(?,?,?,?,?,?)',
                (task.task_id,fact['id'],fact['statement'],fact['source_id'],fact['quote'],'attributed_source_claim'))
