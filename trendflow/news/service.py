import asyncio
from contextlib import contextmanager
from datetime import timedelta
import json
from pathlib import Path
import sqlite3
import uuid

from .models import CollectionReport,utcnow
from .cleaning import classify,extract_body,parse_date
from .network import PublicHTTP,FetchError
from .sources import ADAPTERS


@contextmanager
def scan_lock(database_path):
    """OS-held file lock, released after crashes; only one collector per DB."""
    lock=Path(str(database_path)+'.collector.lock');lock.parent.mkdir(parents=True,exist_ok=True)
    stream=lock.open('a+b');stream.seek(0,2)
    if stream.tell()==0:stream.write(b'0');stream.flush()
    stream.seek(0)
    try:
        try:
            import os
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError,IOError):raise RuntimeError('Another news collection process is active') from None
        yield
    finally:stream.close()


class NewsCollector:
    def __init__(self,repository,sources,log_dir,*,http_factory=PublicHTTP,concurrency=4):
        self.repo=repository;self.sources=sources;self.log_dir=Path(log_dir);self.log_dir.mkdir(parents=True,exist_ok=True)
        self.http_factory=http_factory;self.concurrency=concurrency
        self.repo.sync_sources(sources)

    def log(self,value):
        with (self.log_dir/'collection.jsonl').open('a',encoding='utf-8') as stream:
            stream.write(json.dumps({'time':utcnow().isoformat(),**value},ensure_ascii=False)+'\n')

    async def scan(self,*,source_ids=None,since=None,until=None,limit=None,category=None,due_only=False,trigger='manual',enrich_body=False):
        since=since or utcnow()-timedelta(days=14);until=until or utcnow()+timedelta(minutes=5)
        if since>until:raise ValueError('since must be before until')
        if limit is not None and not 1<=limit<=200:raise ValueError('Per-source limit must be 1–200')
        if source_ids and not set(source_ids)<={source.id for source in self.sources}:raise ValueError('Unknown source ID')
        selected=[source for source in self.sources if not source_ids or source.id in source_ids]
        batch_id=uuid.uuid4().hex
        with scan_lock(self.repo.path):
            http=self.http_factory(self.repo,self.log_dir/'evidence'/batch_id)
            semaphore=asyncio.Semaphore(self.concurrency)
            async def collect(source):
                async with semaphore:
                    state=self.repo.source_state(source.id);now=utcnow()
                    reason=None
                    if not source.enabled:reason='disabled'
                    elif parse_date(state.get('next_retry_at')) and parse_date(state['next_retry_at'])>now:reason='backoff'
                    elif due_only and parse_date(state.get('next_due_at')) and parse_date(state['next_due_at'])>now:reason='not_due'
                    run_id=self.repo.start_run(source.id,trigger)
                    if reason:
                        report=CollectionReport(run_id=run_id,source_id=source.id,trigger=trigger,status='skipped_'+reason)
                        self.repo.finish_run(source,report);self.log(report.model_dump(mode='json'));return report
                    report=CollectionReport(run_id=run_id,source_id=source.id,trigger=trigger,status='running')
                    try:
                        config=source.model_copy(update={'fetch_body':True}) if enrich_body and source.kind in ('rss','official_blog','hacker_news') else source
                        requested_limit=min(limit or source.limit,source.limit)
                        async with asyncio.timeout(max(60,source.timeout_seconds*4)):
                            result=await ADAPTERS[source.kind](config).collect(http,json.loads(state['state_json']),since,requested_limit)
                            report.fetched=len(result.articles);report.invalid=result.invalid;report.warnings=result.warnings[:20]
                            enriched=0
                            for article in result.articles:
                                recency=article.source_updated_at or article.published_at
                                if recency and not since<=recency<=until:report.filtered+=1;continue
                                article.categories=classify(article.title,article.summary,article.categories)
                                if not article.categories:report.filtered+=1;continue
                                if category and category not in {value.value for value in article.categories}:report.filtered+=1;continue
                                report.relevant+=1
                                existing=self.repo.find_url(article.url)
                                if config.fetch_body and not article.body and not (existing and existing['body']) and enriched<config.max_body_fetches:
                                    enriched+=1
                                    try:
                                        body_response=await http.get(article.url,config,respect_robots=True)
                                        if body_response.status_code==200:
                                            article.body,article.body_status=extract_body(body_response.text)
                                        else:article.body_status='body_http_'+str(body_response.status_code)
                                    except (FetchError,ValueError) as exc:
                                        article.body_status='body_fetch_declined_or_failed';article.metadata['body_fetch_error']=str(exc)
                                try:
                                    outcome=self.repo.upsert_article(article,run_id)
                                    setattr(report,outcome,getattr(report,outcome)+1)
                                except (ValueError,TypeError,sqlite3.Error) as exc:
                                    report.invalid+=1;report.warnings.append('Article persistence failed: '+type(exc).__name__)
                        if report.relevant and report.inserted+report.updated+report.duplicates==0:raise RuntimeError('All relevant article persistence operations failed')
                        report.status='not_modified' if result.not_modified else 'partial' if report.invalid or report.warnings else 'success'
                        # A category-filtered scan cannot mark unrelated feed
                        # entries as processed for a later unfiltered scan.
                        self.repo.finish_run(source,report,{} if category else result.state)
                    except asyncio.CancelledError:
                        report.status='cancelled';report.error='Collection cancelled before completion'
                        self.repo.finish_run(source,report);self.log(report.model_dump(mode='json'));raise
                    except Exception as exc:
                        report.status='failed'
                        report.error=str(exc) if isinstance(exc,FetchError) else type(exc).__name__+': collection failed; see source evidence'
                        self.repo.finish_run(source,report,retry_after=getattr(exc,'retry_at',None))
                    self.log(report.model_dump(mode='json'))
                    return report
            try:reports=await asyncio.gather(*(collect(source) for source in selected))
            finally:await http.close()
        from .editorial_store import EditorialStore
        snapshots=EditorialStore(self.repo.path)
        try:snapshots.snapshot_observations()
        finally:snapshots.close()
        return {'batch_id':batch_id,'trigger':trigger,'since':since.isoformat(),'until':until.isoformat(),'reports':[report.model_dump(mode='json') for report in reports],
            'totals':{key:sum(getattr(report,key) for report in reports) for key in ('fetched','relevant','inserted','updated','duplicates','filtered','invalid')}}
