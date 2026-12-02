"""SQLite repository. Its interface is the PostgreSQL extension boundary."""
from datetime import timedelta,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Protocol
import uuid

from .models import utcnow,ArticleData
from .cleaning import normalize_url,normalize_title,content_hash,text_similarity


def encode(value):return json.dumps(value,ensure_ascii=False,sort_keys=True)
def iso(value):return value.astimezone(timezone.utc).isoformat() if value is not None else None


class NewsRepository(Protocol):
    def sync_sources(self,sources):...
    def source_state(self,source_id):...
    def upsert_article(self,article:ArticleData,run_id:str)->str:...
    def list_articles(self,**filters):...
    def detail(self,article_id):...


SCHEMA='''
CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY);
INSERT OR IGNORE INTO schema_version VALUES(1);
CREATE TABLE IF NOT EXISTS news_sources(
 id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,url TEXT NOT NULL,enabled INTEGER NOT NULL,
 config_json TEXT NOT NULL,health_status TEXT NOT NULL DEFAULT 'never_collected',state_json TEXT NOT NULL DEFAULT '{}',
 last_attempt_at TEXT,last_success_at TEXT,next_due_at TEXT,next_retry_at TEXT,consecutive_failures INTEGER NOT NULL DEFAULT 0,last_error TEXT);
CREATE TABLE IF NOT EXISTS collection_runs(
 id TEXT PRIMARY KEY,source_id TEXT NOT NULL REFERENCES news_sources(id),trigger TEXT NOT NULL,status TEXT NOT NULL,
 started_at TEXT NOT NULL,finished_at TEXT,report_json TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS runs_source_time ON collection_runs(source_id,started_at);
CREATE TABLE IF NOT EXISTS news_articles(
 id TEXT PRIMARY KEY,source_id TEXT NOT NULL REFERENCES news_sources(id),canonical_url TEXT NOT NULL UNIQUE,
 title TEXT NOT NULL,original_title TEXT NOT NULL,normalized_title TEXT NOT NULL,published_at TEXT,source_updated_at TEXT,
 first_collected_at TEXT NOT NULL,last_seen_at TEXT NOT NULL,summary TEXT,body TEXT,body_status TEXT NOT NULL,
 categories_json TEXT NOT NULL,content_hash TEXT NOT NULL,version INTEGER NOT NULL,publication_status TEXT NOT NULL,
 missing_fields_json TEXT NOT NULL,payload_json TEXT NOT NULL,trust_level TEXT NOT NULL CHECK(trust_level='untrusted_external'));
CREATE INDEX IF NOT EXISTS articles_recency ON news_articles(source_updated_at,published_at,last_seen_at);
CREATE INDEX IF NOT EXISTS articles_hash ON news_articles(content_hash);
CREATE TABLE IF NOT EXISTS article_versions(
 id INTEGER PRIMARY KEY,article_id TEXT NOT NULL REFERENCES news_articles(id),version INTEGER NOT NULL,
 run_id TEXT NOT NULL REFERENCES collection_runs(id),observed_at TEXT NOT NULL,content_hash TEXT NOT NULL,snapshot_json TEXT NOT NULL,
 UNIQUE(article_id,version));
CREATE TABLE IF NOT EXISTS article_sources(
 article_id TEXT NOT NULL REFERENCES news_articles(id),source_id TEXT NOT NULL REFERENCES news_sources(id),
 item_key TEXT NOT NULL,original_url TEXT NOT NULL,source_item_url TEXT NOT NULL,original_title TEXT NOT NULL,
 first_seen_at TEXT NOT NULL,last_seen_at TEXT NOT NULL,run_id TEXT NOT NULL REFERENCES collection_runs(id),payload_json TEXT NOT NULL,
 PRIMARY KEY(article_id,source_id,item_key));
CREATE TABLE IF NOT EXISTS news_events(
 id TEXT PRIMARY KEY,representative_article_id TEXT NOT NULL UNIQUE REFERENCES news_articles(id),
 representative_title TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'unverified',created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS event_links(
 from_event_id TEXT NOT NULL REFERENCES news_events(id),to_event_id TEXT NOT NULL REFERENCES news_events(id),
 similarity REAL NOT NULL,reason TEXT NOT NULL,relation TEXT NOT NULL DEFAULT 'possible_same_event',verified INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(from_event_id,to_event_id));
CREATE TABLE IF NOT EXISTS topic_candidates(
 id TEXT PRIMARY KEY,event_id TEXT NOT NULL REFERENCES news_events(id),article_id TEXT NOT NULL UNIQUE REFERENCES news_articles(id),
 score REAL NOT NULL,reason TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'needs_agent_review',created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS request_limits(bucket TEXT PRIMARY KEY,last_request_at REAL NOT NULL DEFAULT 0,blocked_until REAL NOT NULL DEFAULT 0);
'''


class SQLiteNewsRepository:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path,timeout=20)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON');self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA busy_timeout=20000')
        self.db.executescript(SCHEMA)

    def close(self):self.db.close()

    def sync_sources(self,sources):
        with self.db:
            for source in sources:
                self.db.execute('''INSERT INTO news_sources(id,name,kind,url,enabled,config_json) VALUES(?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET name=excluded.name,kind=excluded.kind,url=excluded.url,enabled=excluded.enabled,config_json=excluded.config_json''',
                    (source.id,source.name,source.kind,source.url,int(source.enabled),encode(source.model_dump(mode='json'))))

    def source_state(self,source_id):
        row=self.db.execute('SELECT * FROM news_sources WHERE id=?',(source_id,)).fetchone()
        return dict(row) if row else None

    def sources(self):return [dict(row) for row in self.db.execute('SELECT * FROM news_sources ORDER BY id')]

    def start_run(self,source_id,trigger):
        run_id=uuid.uuid4().hex
        with self.db:self.db.execute('INSERT INTO collection_runs(id,source_id,trigger,status,started_at) VALUES(?,?,?,?,?)',(run_id,source_id,trigger,'running',iso(utcnow())))
        return run_id

    def finish_run(self,source,report,state=None,retry_after=None):
        now=utcnow();previous=self.source_state(source.id)
        with self.db:
            self.db.execute('UPDATE collection_runs SET status=?,finished_at=?,report_json=? WHERE id=?',(report.status,iso(now),encode(report.model_dump(mode='json')),report.run_id))
            if report.status.startswith('skipped') or report.status=='cancelled':return
            if report.status=='failed':
                count=previous['consecutive_failures']+1
                delay=min(source.max_backoff_seconds,source.backoff_initial_seconds*2**min(count-1,10))
                retry=max(now+timedelta(seconds=delay),retry_after or now)
                self.db.execute('UPDATE news_sources SET health_status=?,last_attempt_at=?,consecutive_failures=?,next_retry_at=?,last_error=? WHERE id=?',('failing',iso(now),count,iso(retry),report.error,source.id))
            else:
                self.db.execute('''UPDATE news_sources SET health_status=?,last_attempt_at=?,last_success_at=?,next_due_at=?,next_retry_at=NULL,
                    consecutive_failures=0,last_error=NULL,state_json=? WHERE id=?''',('degraded' if report.invalid or report.warnings else 'healthy',iso(now),iso(now),iso(now+timedelta(seconds=source.interval_seconds)),encode(state or {}),source.id))

    def limit_state(self,bucket):
        row=self.db.execute('SELECT * FROM request_limits WHERE bucket=?',(bucket,)).fetchone()
        return dict(row) if row else {'last_request_at':0,'blocked_until':0}

    def set_limit(self,bucket,*,last_request_at=None,blocked_until=None):
        old=self.limit_state(bucket)
        with self.db:self.db.execute('INSERT INTO request_limits VALUES(?,?,?) ON CONFLICT(bucket) DO UPDATE SET last_request_at=excluded.last_request_at,blocked_until=excluded.blocked_until',
            (bucket,last_request_at if last_request_at is not None else old['last_request_at'],max(old['blocked_until'],blocked_until or 0)))

    def find_url(self,url):return self.db.execute('SELECT * FROM news_articles WHERE canonical_url=?',(normalize_url(url),)).fetchone()

    def upsert_article(self,article,run_id):
        article=ArticleData.model_validate(article.model_dump(mode='json'))
        original_payload=article.model_dump(mode='json');canonical=normalize_url(article.url)
        old=self.find_url(canonical);now=iso(article.collected_at)
        if old:
            previous=json.loads(old['payload_json']);updates={}
            for field in ('body','summary','published_at','published_raw'):
                if getattr(article,field) is None and previous.get(field) is not None:updates[field]=previous[field]
            if 'body' in updates:updates['body_status']=previous['body_status']
            if 'published_at' in updates:updates['publication_status']=previous['publication_status']
            updates['categories']=sorted(set(previous.get('categories',[]))|{category.value for category in article.categories})
            if old['source_id']!=article.source_id:
                for field in ('title','original_title','summary','body','body_status','published_at','published_raw','publication_status','source_updated_at'):
                    if previous.get(field) is not None:updates[field]=previous[field]
            if updates:article=ArticleData.model_validate(dict(article.model_dump(mode='json'),**updates))
        payload=article.model_dump(mode='json');payload['missing_fields']=[key for key in ('published_at','summary','body') if payload.get(key) is None]
        if old:payload['source_id']=old['source_id']
        digest=content_hash(article.title,article.summary,article.body)
        fingerprint_fields=('title','original_title','published_at','source_updated_at','summary','body','body_status','categories')
        fingerprint=hashlib.sha256(encode({key:payload.get(key) for key in fingerprint_fields}).encode()).hexdigest()
        previous_fingerprint=None
        if old:previous_fingerprint=hashlib.sha256(encode({key:json.loads(old['payload_json']).get(key) for key in fingerprint_fields}).encode()).hexdigest()
        article_id=old['id'] if old else uuid.uuid4().hex
        changed=old is None or fingerprint!=previous_fingerprint
        version=1 if old is None else old['version']+int(changed)
        with self.db:
            self.db.execute('''INSERT INTO news_articles VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(canonical_url) DO UPDATE SET title=excluded.title,original_title=excluded.original_title,normalized_title=excluded.normalized_title,
                published_at=excluded.published_at,source_updated_at=excluded.source_updated_at,last_seen_at=excluded.last_seen_at,
                summary=excluded.summary,body=excluded.body,body_status=excluded.body_status,categories_json=excluded.categories_json,content_hash=excluded.content_hash,
                version=excluded.version,publication_status=excluded.publication_status,missing_fields_json=excluded.missing_fields_json,payload_json=excluded.payload_json''',
                (article_id,old['source_id'] if old else article.source_id,canonical,article.title,article.original_title,normalize_title(article.title),iso(article.published_at),iso(article.source_updated_at),
                old['first_collected_at'] if old else now,now,article.summary,article.body,article.body_status,encode(payload['categories']),digest,version,article.publication_status,encode(payload['missing_fields']),encode(payload),'untrusted_external'))
            key=article.source_item_id or canonical
            self.db.execute('''INSERT INTO article_sources VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(article_id,source_id,item_key)
                DO UPDATE SET last_seen_at=excluded.last_seen_at,run_id=excluded.run_id,payload_json=excluded.payload_json,original_title=excluded.original_title''',
                (article_id,article.source_id,key,article.url,article.source_item_url,article.original_title,now,now,run_id,encode(original_payload)))
            if changed:self.db.execute('INSERT INTO article_versions(article_id,version,run_id,observed_at,content_hash,snapshot_json) VALUES(?,?,?,?,?,?)',(article_id,version,run_id,now,digest,encode(payload)))
            if old is None:
                event_id=uuid.uuid4().hex
                self.db.execute('INSERT INTO news_events VALUES(?,?,?,?,?)',(event_id,article_id,article.title,'unverified',now))
                score=min(1,.25+.12*len(article.categories)+(.18 if article.metadata.get('score',0)>=50 else 0))
                if score>=.48:self.db.execute('INSERT INTO topic_candidates VALUES(?,?,?,?,?,?,?)',(uuid.uuid4().hex,event_id,article_id,score,'Rule-based relevance/engagement priority; not factual verification','needs_agent_review',now))
                candidates=self.db.execute('''SELECT a.id,a.title,a.content_hash,e.id AS event_id FROM news_articles a JOIN news_events e ON e.representative_article_id=a.id
                    WHERE a.id<>? AND a.source_id<>? AND a.last_seen_at>=? ORDER BY a.last_seen_at DESC LIMIT 400''',
                    (article_id,article.source_id,iso(article.collected_at-timedelta(days=7)))).fetchall()
                for candidate in candidates:
                    similarity=text_similarity(article.title,candidate['title'])
                    if similarity>=.78 or digest==candidate['content_hash']:
                        self.db.execute('INSERT OR IGNORE INTO event_links VALUES(?,?,?,?,?,?)',(event_id,candidate['event_id'],similarity,'Similar headline/content hash; possible relation only, independent articles preserved','possible_same_event',0))
            elif changed:self.db.execute('UPDATE news_events SET representative_title=? WHERE representative_article_id=?',(article.title,article_id))
        return 'inserted' if old is None else 'updated' if changed else 'duplicates'

    def list_articles(self,*,since=None,until=None,category=None,source=None,limit=30):
        clauses=[];args=[]
        if since:clauses.append('COALESCE(a.source_updated_at,a.published_at)>=?');args.append(iso(since))
        if until:clauses.append('COALESCE(a.source_updated_at,a.published_at)<=?');args.append(iso(until))
        if category:clauses.append('EXISTS(SELECT 1 FROM json_each(a.categories_json) WHERE value=?)');args.append(category)
        if source:clauses.append('EXISTS(SELECT 1 FROM article_sources s WHERE s.article_id=a.id AND s.source_id=?)');args.append(source)
        where=' WHERE '+' AND '.join(clauses) if clauses else ''
        rows=self.db.execute('SELECT a.* FROM news_articles a'+where+' ORDER BY COALESCE(a.source_updated_at,a.published_at,a.first_collected_at) DESC LIMIT ?',args+[max(1,min(limit,1000))]).fetchall()
        return [dict(row) for row in rows]

    def detail(self,article_id):
        rows=self.db.execute('SELECT * FROM news_articles WHERE id LIKE ? LIMIT 2',(article_id+'%',)).fetchall()
        if len(rows)!=1:raise ValueError('Article ID missing or ambiguous')
        result=dict(rows[0]);identifier=result['id']
        result['origins']=[dict(row) for row in self.db.execute('SELECT * FROM article_sources WHERE article_id=?',(identifier,))]
        result['versions']=[dict(row) for row in self.db.execute('SELECT * FROM article_versions WHERE article_id=? ORDER BY version',(identifier,))]
        result['possible_event_links']=[dict(row) for row in self.db.execute('''SELECT l.* FROM event_links l JOIN news_events e ON e.representative_article_id=? WHERE l.from_event_id=e.id OR l.to_event_id=e.id''',(identifier,))]
        return result


def open_repository(url):
    if str(url).startswith(('postgresql:','postgres:')):raise NotImplementedError('PostgreSQL adapter is reserved behind NewsRepository; V0.4.1 implements SQLite only')
    return SQLiteNewsRepository(str(url).removeprefix('sqlite:///'))
