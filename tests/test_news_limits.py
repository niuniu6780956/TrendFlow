import asyncio
from datetime import timedelta
import json

import httpx
import pytest

from trendflow.news.models import SourceConfig,utcnow
from trendflow.news.storage import SQLiteNewsRepository
from trendflow.news.network import PublicHTTP,FetchError
from trendflow.news.service import NewsCollector
from trendflow.news.sources import RSSSource,load_sources


def config(**kwargs):return SourceConfig(id='limit',name='limit',kind='rss',url='https://example.com/feed',documentation_url='https://example.com/feed',access_note='Unit fixture only',min_request_interval=.1,**kwargs)


def test_retry_after_host_cooldown_is_persistent_and_does_not_repeat_http(tmp_path):
    repository=SQLiteNewsRepository(tmp_path/'news.sqlite3');calls=[]
    def respond(request):calls.append(request);return httpx.Response(429,headers={'Retry-After':'120'})
    async def check():
        client=httpx.AsyncClient(transport=httpx.MockTransport(respond));http=PublicHTTP(repository,tmp_path/'evidence',client=client,resolve_dns=False)
        for _ in range(2):
            with pytest.raises(FetchError):await http.get('https://example.com/feed',config(),respect_robots=False)
        assert len(calls)==1
        assert repository.limit_state('example.com')['blocked_until']>=utcnow().timestamp()+119
        await client.aclose()
    try:asyncio.run(check())
    finally:repository.close()


def test_response_size_cap_and_invalid_config_values(tmp_path):
    repository=SQLiteNewsRepository(tmp_path/'news.sqlite3')
    async def check():
        client=httpx.AsyncClient(transport=httpx.MockTransport(lambda request:httpx.Response(200,content=b'x'*100)))
        http=PublicHTTP(repository,tmp_path/'evidence',client=client,resolve_dns=False)
        with pytest.raises(FetchError,match='size limit'):await http.get('https://example.com/feed',config(),respect_robots=False,max_bytes=20)
        await client.aclose()
    try:asyncio.run(check())
    finally:repository.close()
    with pytest.raises(ValueError):config(interval_seconds=0)
    with pytest.raises(ValueError):config(timeout_seconds=0)


def test_rss_window_cache_must_cover_requested_window_and_no_invented_update(tmp_path):
    repository=SQLiteNewsRepository(tmp_path/'news.sqlite3');calls=[]
    def respond(request):
        calls.append(request)
        xml='<rss version="2.0"><channel><item><title>GPU research</title><link>https://example.com/story</link><pubDate>Tue, 01 Dec 2026 12:00:00 +0800</pubDate></item></channel></rss>'
        return httpx.Response(200,text=xml,headers={'ETag':'fixture'})
    async def check():
        client=httpx.AsyncClient(transport=httpx.MockTransport(respond));http=PublicHTTP(repository,tmp_path/'evidence',client=client,resolve_dns=False)
        source=config(respect_robots=False);adapter=RSSSource(source);since=utcnow()-timedelta(days=1)
        first=await adapter.collect(http,{},since,1)
        assert first.articles[0].source_updated_at is None
        await adapter.collect(http,first.state,since,1);assert calls[-1].headers.get('if-none-match')=='fixture'
        await adapter.collect(http,first.state,since-timedelta(days=7),1);assert 'if-none-match' not in calls[-1].headers
        await adapter.collect(http,first.state,since,2);assert 'if-none-match' not in calls[-1].headers
        await client.aclose()
    try:asyncio.run(check())
    finally:repository.close()


def test_source_default_frequency_and_cancellation_logs(tmp_path):
    path=tmp_path/'sources.json';path.write_text(json.dumps({'default_interval_seconds':3600,'sources':[config().model_dump(mode='json')|{'interval_seconds':1800}]}),encoding='utf-8')
    data=json.loads(path.read_text());data['sources'][0].pop('interval_seconds');path.write_text(json.dumps(data),encoding='utf-8')
    assert load_sources(path)[0].interval_seconds==3600
    repository=SQLiteNewsRepository(tmp_path/'news.sqlite3');started=asyncio.Event()
    class SlowHTTP:
        def __init__(self,*args):pass
        async def get(self,*args,**kwargs):started.set();await asyncio.Future()
        async def close(self):pass
    async def check():
        collector=NewsCollector(repository,[config()],tmp_path/'logs',http_factory=SlowHTTP)
        task=asyncio.create_task(collector.scan());await started.wait();task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
        assert repository.db.execute('SELECT status FROM collection_runs').fetchone()[0]=='cancelled'
        assert repository.source_state('limit')['last_success_at'] is None
    try:asyncio.run(check())
    finally:repository.close()


def test_sqlite_time_filters_normalize_offsets_before_text_comparison(tmp_path):
    from datetime import datetime
    from trendflow.news.models import ArticleData,Category
    repository=SQLiteNewsRepository(tmp_path/'news.sqlite3');repository.sync_sources([config()]);run=repository.start_run('limit','unit')
    try:
        repository.upsert_article(ArticleData(source_id='limit',source_item_url='https://example.com/story',url='https://example.com/story',title='GPU story',
            published_at=datetime.fromisoformat('2026-12-01T00:00:00+00:00'),categories=[Category.COMPUTE],publication_status='provided'),run)
        assert len(repository.list_articles(since=datetime.fromisoformat('2026-12-01T07:00:00+08:00')))==1
        assert len(repository.list_articles(until=datetime.fromisoformat('2026-12-01T07:00:00+08:00')))==0
    finally:repository.close()
