"""MVP event/heat/history persistence; original articles are never rewritten."""
import json
import sqlite3
from pathlib import Path
import uuid

from .models import utcnow

SCHEMA='''
CREATE TABLE IF NOT EXISTS event_pair_decisions(
 id TEXT PRIMARY KEY,article_a TEXT NOT NULL REFERENCES news_articles(id),article_b TEXT NOT NULL REFERENCES news_articles(id),
 input_hash TEXT NOT NULL,e5 REAL,tfidf REAL,combined REAL,constraints_json TEXT NOT NULL,decision TEXT NOT NULL,
 basis TEXT NOT NULL,judge_json TEXT,created_at TEXT NOT NULL,UNIQUE(article_a,article_b,input_hash));
CREATE TABLE IF NOT EXISTS event_memberships(article_id TEXT PRIMARY KEY REFERENCES news_articles(id),event_id TEXT NOT NULL REFERENCES news_events(id),updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS heat_snapshots(
 article_id TEXT NOT NULL REFERENCES news_articles(id),source_id TEXT NOT NULL,observed_at TEXT NOT NULL,metrics_json TEXT NOT NULL,
 source_run_id TEXT,evidence_url TEXT NOT NULL,PRIMARY KEY(article_id,source_id,observed_at));
CREATE TABLE IF NOT EXISTS event_heat_snapshots(
 event_id TEXT NOT NULL REFERENCES news_events(id),observed_at TEXT NOT NULL,score REAL NOT NULL,components_json TEXT NOT NULL,
 PRIMARY KEY(event_id,observed_at));
CREATE TABLE IF NOT EXISTS topic_memory(
 id TEXT PRIMARY KEY,title TEXT NOT NULL,event_id TEXT,event_key TEXT NOT NULL,status TEXT NOT NULL,
 topic_angle TEXT,created_at TEXT NOT NULL,evidence_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS topic_selection_runs(
 id TEXT PRIMARY KEY,created_at TEXT NOT NULL,state TEXT NOT NULL,top10_json TEXT,analysis_json TEXT,selected_event_id TEXT,
 output_path TEXT,model_log_json TEXT);
CREATE TABLE IF NOT EXISTS editorial_evidence(
 article_id TEXT NOT NULL REFERENCES news_articles(id),fetched_at TEXT NOT NULL,url TEXT NOT NULL,body TEXT,
 status TEXT NOT NULL,sha256 TEXT,PRIMARY KEY(article_id,fetched_at));
'''


class EditorialStore:
    def __init__(self,database):
        self.path=Path(database);self.db=sqlite3.connect(database,timeout=30);self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON');self.db.execute('PRAGMA journal_mode=WAL');self.db.executescript(SCHEMA)
    def close(self):self.db.close()
    def rows(self):return [dict(row) for row in self.db.execute('SELECT * FROM news_articles ORDER BY id')]
    def snapshot_observations(self):
        count=0
        for row in self.db.execute('SELECT * FROM article_sources').fetchall():
            payload=json.loads(row['payload_json']);metrics={key:payload.get('metadata',{}).get(key) for key in ('score','comments','stars','likes','downloads')}
            observed=payload.get('collected_at')
            if not observed:continue
            with self.db:
                cursor=self.db.execute('INSERT OR IGNORE INTO heat_snapshots VALUES(?,?,?,?,?,?)',
                    (row['article_id'],row['source_id'],observed,json.dumps(metrics),row['run_id'],row['source_item_url']))
                count+=cursor.rowcount
        return count
    def initialize_memory(self,root):
        """Import only known existing workspaces, not every arbitrary text file."""
        for state_path in (root/'workspaces').glob('*/task.json'):
            try:
                state=json.loads(state_path.read_text(encoding='utf-8'));request=state_path.parent/'requirements/request.json'
                if state.get('state')!='succeeded' or not request.exists() or not (state_path.parent/'out/final.mp4').exists():continue
                spec=json.loads(request.read_text(encoding='utf-8'));title=spec.get('topic')
                if not title:continue
                identity='video:'+state_path.parent.name
                with self.db:self.db.execute('INSERT OR IGNORE INTO topic_memory VALUES(?,?,?,?,?,?,?,?)',
                    (identity,title,None,title.casefold(),'produced',None,state.get('updated_at') or state.get('created_at') or utcnow().isoformat(),json.dumps({'workspace':str(state_path.parent),'video':str(state_path.parent/'out/final.mp4')})))
            except (OSError,ValueError,TypeError):continue
    def memories(self):return [dict(row) for row in self.db.execute('SELECT * FROM topic_memory ORDER BY created_at DESC')]
    def remember_selection(self,event,title,angle,evidence,run_id):
        with self.db:self.db.execute('INSERT OR IGNORE INTO topic_memory VALUES(?,?,?,?,?,?,?,?)',
            ('selection:'+run_id,title,event,event,'selected',angle,utcnow().isoformat(),json.dumps(evidence,ensure_ascii=False)))
