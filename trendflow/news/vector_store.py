"""Content- and model-addressed SQLite vector cache, not an in-memory index."""
import hashlib
import json
import sqlite3
from .models import utcnow

SCHEMA='''
CREATE TABLE IF NOT EXISTS vector_models(model_key TEXT PRIMARY KEY,backend TEXT NOT NULL,manifest_json TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vector_cache(model_key TEXT NOT NULL REFERENCES vector_models(model_key),input_hash TEXT NOT NULL,dimensions INTEGER NOT NULL,
 dtype TEXT NOT NULL,vector BLOB NOT NULL,sha256 TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(model_key,input_hash));
CREATE TABLE IF NOT EXISTS article_vectors(article_id TEXT NOT NULL REFERENCES news_articles(id),model_key TEXT NOT NULL,input_hash TEXT NOT NULL,
 article_content_hash TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(article_id,model_key),FOREIGN KEY(model_key,input_hash) REFERENCES vector_cache(model_key,input_hash));
CREATE TABLE IF NOT EXISTS vector_runs(id TEXT PRIMARY KEY,backend TEXT NOT NULL,started_at TEXT NOT NULL,finished_at TEXT,report_json TEXT);
CREATE TABLE IF NOT EXISTS tfidf_models(name TEXT PRIMARY KEY,state_json TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS semantic_pairs(article_a TEXT NOT NULL REFERENCES news_articles(id),article_b TEXT NOT NULL REFERENCES news_articles(id),
 model_key TEXT NOT NULL,similarity REAL NOT NULL,relation TEXT NOT NULL DEFAULT 'topic_similarity_candidate',verified INTEGER NOT NULL DEFAULT 0,
 updated_at TEXT NOT NULL,PRIMARY KEY(article_a,article_b,model_key));
'''


def vector_text(row):
    # Headlines repeated once ensure the model sees the subject before a long
    # feed footer; factual bodies remain untouched in the original article.
    return row['title'].strip()+'\n'+(row['summary'] or row['body'] or '').strip()[:1800]


def input_hash(row):
    return hashlib.sha256((row['content_hash']+'\n'+vector_text(row)).encode()).hexdigest()


class VectorStore:
    def __init__(self,database):
        self.db=sqlite3.connect(database,timeout=30);self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON');self.db.execute('PRAGMA journal_mode=WAL');self.db.executescript(SCHEMA)
    def close(self):self.db.close()
    def articles(self):return [dict(row) for row in self.db.execute('SELECT id,title,summary,body,content_hash,source_id,published_at,source_updated_at,canonical_url FROM news_articles ORDER BY id')]
    def register(self,key,backend,manifest):
        with self.db:self.db.execute('INSERT OR IGNORE INTO vector_models VALUES(?,?,?,?)',(key,backend,json.dumps(manifest,sort_keys=True),utcnow().isoformat()))
    def lookup(self,key,hash_value):
        row=self.db.execute('SELECT * FROM vector_cache WHERE model_key=? AND input_hash=?',(key,hash_value)).fetchone()
        if not row:return None
        if hashlib.sha256(row['vector']).hexdigest()!=row['sha256']:raise ValueError('Vector cache checksum mismatch; explicit repair required')
        return dict(row)
    def put(self,key,hash_value,vector):
        import numpy as np
        value=np.asarray(vector,dtype='<f4')
        if value.ndim!=1 or not np.isfinite(value).all() or not .99<=float(np.linalg.norm(value))<=1.01:raise ValueError('Invalid normalized vector')
        data=value.tobytes()
        with self.db:self.db.execute('INSERT OR IGNORE INTO vector_cache VALUES(?,?,?,?,?,?,?)',(key,hash_value,len(value),'float32-le',data,hashlib.sha256(data).hexdigest(),utcnow().isoformat()))
    def bind(self,row,key,hash_value):
        with self.db:self.db.execute('INSERT INTO article_vectors VALUES(?,?,?,?,?) ON CONFLICT(article_id,model_key) DO UPDATE SET input_hash=excluded.input_hash,article_content_hash=excluded.article_content_hash,updated_at=excluded.updated_at',
            (row['id'],key,hash_value,row['content_hash'],utcnow().isoformat()))
    def vectors(self,key,rows):
        import numpy as np
        result=[]
        for row in rows:
            value=self.lookup(key,input_hash(row))
            if value is None:raise ValueError('Missing current article embedding')
            vector=np.frombuffer(value['vector'],dtype='<f4').copy()
            if len(vector)!=value['dimensions'] or not np.isfinite(vector).all():raise ValueError('Invalid persisted vector')
            result.append(vector)
        return np.stack(result) if result else np.zeros((0,0),dtype=np.float32)
