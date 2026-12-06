"""Reuse ArtifactStore for immutable files and VectorStore for model-addressed vectors."""
import json
from pathlib import Path
from uuid import uuid4
from ..config import ROOT
from ..collaboration import CollaborationStore
from ..collaboration.artifacts import ArtifactStore
from ..collaboration.store import now,dumps
from ..news.vector_store import VectorStore

SCHEMA='''
CREATE TABLE IF NOT EXISTS creative_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS creative_assets(id TEXT PRIMARY KEY,current_version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS creative_versions(asset_id TEXT,version INTEGER,body TEXT NOT NULL,PRIMARY KEY(asset_id,version));
CREATE TABLE IF NOT EXISTS creative_vectors(asset_id TEXT,version INTEGER,model_key TEXT,input_hash TEXT,PRIMARY KEY(asset_id,version,model_key));
CREATE TABLE IF NOT EXISTS creative_memories(id TEXT PRIMARY KEY,profile TEXT,current_version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS creative_memory_versions(memory_id TEXT,version INTEGER,body TEXT NOT NULL,PRIMARY KEY(memory_id,version));
CREATE TABLE IF NOT EXISTS creative_feedback(id TEXT PRIMARY KEY,body TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS creative_usage(id TEXT PRIMARY KEY,asset_id TEXT,version INTEGER,project TEXT,chapter TEXT,task TEXT,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS creative_audit(id TEXT PRIMARY KEY,kind TEXT,body TEXT NOT NULL,created_at TEXT NOT NULL);
'''


class CreativeStore:
    def __init__(self,root=None):
        self.root=Path(root or ROOT/'data/creative').resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.vectors=VectorStore(self.root/'creative.sqlite3');self.db=self.vectors.db;self.db.executescript(SCHEMA)
        self.objects=CollaborationStore(self.root/'artifacts');self.artifacts=ArtifactStore(self.objects,max_file_bytes=512*1024**2)
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row=self.db.execute("SELECT value FROM creative_meta WHERE key='artifact_production'").fetchone()
            if row:self.pid=row[0]
            else:
                existing=self.objects.db.execute('SELECT id FROM productions LIMIT 1').fetchone()
                self.pid=existing[0] if existing else self.objects.create('Independent Creative Memory immutable assets','manual',1)
                self.db.execute('INSERT INTO creative_meta VALUES(?,?)',('artifact_production',self.pid))
            self.db.commit()
        except BaseException:self.db.rollback();raise
    def close(self):self.vectors.close();self.objects.close()
    def audit(self,kind,body):
        with self.db:self.db.execute('INSERT INTO creative_audit VALUES(?,?,?,?)',(uuid4().hex,kind,dumps(body),now()))
    def asset(self,aid,version=None):
        if version is None:
            row=self.db.execute('SELECT current_version FROM creative_assets WHERE id=?',(aid,)).fetchone()
            if not row:raise ValueError('Unknown creative asset')
            version=row[0]
        row=self.db.execute('SELECT body FROM creative_versions WHERE asset_id=? AND version=?',(aid,version)).fetchone()
        if not row:raise ValueError('Unknown creative asset version')
        return json.loads(row[0])
    def assets(self):return [self.asset(r[0]) for r in self.db.execute('SELECT id FROM creative_assets ORDER BY id')]
    def save_asset(self,body):
        with self.db:
            if not self.db.in_transaction:self.db.execute('BEGIN IMMEDIATE')
            row=self.db.execute('SELECT current_version FROM creative_assets WHERE id=?',(body['id'],)).fetchone()
            version=row[0]+1 if row else 1
            body={**body,'version':version,'updated_at':now()}
            self.db.execute('INSERT INTO creative_versions VALUES(?,?,?)',(body['id'],version,dumps(body)))
            self.db.execute('INSERT INTO creative_assets VALUES(?,?) ON CONFLICT(id) DO UPDATE SET current_version=excluded.current_version',(body['id'],version))
        return body
