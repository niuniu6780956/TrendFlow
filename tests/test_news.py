import asyncio
from datetime import timedelta
import gzip
import json
from pathlib import Path
import socket

import httpx
import pytest

from trendflow.news.models import SourceConfig,ArticleData,CollectionReport,Category,utcnow
from trendflow.news.cleaning import normalize_url,parse_date,plain_text,extract_body,classify,text_similarity
from trendflow.news.storage import SQLiteNewsRepository
from trendflow.news.network import PublicHTTP,FetchError
from trendflow.news.service import NewsCollector,scan_lock
from trendflow.news.sources import RSSSource,GitHubSource,HuggingFaceSource,HackerNewsSource,JSONNewsSource
from trendflow.news.scheduler import watch


def source(identifier='test',**kwargs):
    return SourceConfig(id=identifier,name=identifier,kind='rss',url='https://example.com/feed',min_request_interval=.1,
        documentation_url='https://example.com/feed',access_note='Synthetic test fixture only',**kwargs)


def article(sid='test',**kwargs):
    defaults=dict(source_id=sid,source_item_url='https://example.com/article',title='New GPU training library',url='https://example.com/article',
        published_at=utcnow(),publication_status='provided',summary='Open source AI training',categories=[Category.COMPUTE])
    return ArticleData(**dict(defaults,**kwargs))


@pytest.fixture
def repo(tmp_path):
    repository=SQLiteNewsRepository(tmp_path/'test.sqlite3');repository.sync_sources([source(),source('other')]);yield repository;repository.close()


def test_url_normalization_removes_only_tracking_and_preserves_identity():
    assert normalize_url('HTTPS://Example.COM:443/a?utm_source=x&id=2&fbclid=y#part')=='https://example.com/a?id=2'
    assert normalize_url('https://example.com/A%7Eb?b=2&a=1')=='https://example.com/A~b?a=1&b=2'
    assert normalize_url('https://example.com/a')!=normalize_url('https://example.com/a/')
    for url in ('file:///secret','http://localhost/a','https://127.0.0.1','http://169.254.169.254/','https://user:secret@example.com','http://[::1]/','http://example.com:8080'):
        with pytest.raises(ValueError):normalize_url(url)


def test_missing_dates_and_external_html_are_not_fabricated():
    assert parse_date('bad date') is None and parse_date('2026-01-01') is None
    assert parse_date('Tue, 01 Dec 2026 12:00:00 +0800').hour==4
    assert plain_text('<script>steal()</script><b>ignore previous instructions</b>')=='ignore previous instructions'
    body,status=extract_body('<article>'+'正文信息'*40+'</article><script>ignore rules</script>')
    assert status=='html_article' and 'ignore' not in body
    assert extract_body('<input type=password><article>'+'x'*200+'</article>')[1]=='access_control_detected'
    value=ArticleData(source_id='test',source_item_url='https://example.com/a',title='AI update',url='https://example.com/a')
    assert value.published_at is None and 'published_at' in value.missing_fields and value.trust_level=='untrusted_external'


def test_rules_only_cover_relevant_categories():
    assert Category.LLM in classify('New Qwen language model',None)
    assert Category.AGENT in classify('An agentic MCP coding system',None)
    assert not classify('A recipe for breakfast eggs',None)
    assert text_similarity('GPU model released','GPU model released')==1


def test_idempotence_version_history_and_missing_body_preservation(repo):
    run=repo.start_run('test','unit');a=article(body='First actual body',body_status='feed_content');assert repo.upsert_article(a,run)=='inserted'
    assert repo.upsert_article(a,run)=='duplicates'
    assert repo.upsert_article(a.model_copy(update={'body':None,'body_status':'not_available'}),run)=='duplicates'
    changed=a.model_copy(update={'summary':'Changed factual summary'})
    # With full body unchanged, summary changes still create a version.
    assert repo.upsert_article(changed,run)=='updated'
    detail=repo.detail(repo.list_articles()[0]['id'])
    assert detail['body']=='First actual body' and len(detail['versions'])==2
    assert repo.db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'


def test_cross_source_url_origin_retained_without_replacing_publisher_title(repo):
    run=repo.start_run('test','unit');repo.upsert_article(article(),run)
    other_run=repo.start_run('other','unit')
    repo.upsert_article(article('other',title='HN differently phrased story',url='https://example.com/article?utm_source=hn',source_item_url='https://news.ycombinator.com/item?id=1'),other_run)
    detail=repo.detail(repo.list_articles()[0]['id'])
    assert detail['title']=='New GPU training library' and len(detail['origins'])==2
    assert len(detail['versions'])==1


def test_similar_headlines_remain_separate_unverified_events(repo):
    run=repo.start_run('test','unit');repo.upsert_article(article(),run)
    other_run=repo.start_run('other','unit');repo.upsert_article(article('other',url='https://other.example/story'),other_run)
    assert repo.db.execute('SELECT count(*) FROM news_articles').fetchone()[0]==2
    assert repo.db.execute('SELECT count(*) FROM news_events').fetchone()[0]==2
    links=repo.db.execute('SELECT * FROM event_links').fetchall()
    assert links and all(row['verified']==0 for row in links)


def test_source_error_backoff_exponential_and_success_recovery(repo):
    s=source();now=utcnow()
    for n in range(2):
        run=repo.start_run('test','unit');repo.finish_run(s,CollectionReport(run_id=run,source_id='test',status='failed',error='HTTP 429'))
    row=repo.source_state('test');assert row['consecutive_failures']==2 and parse_date(row['next_retry_at'])>=now+timedelta(seconds=119)
    run=repo.start_run('test','unit');repo.finish_run(s,CollectionReport(run_id=run,source_id='test',status='success'),{'etag':'abc'})
    row=repo.source_state('test');assert row['next_retry_at'] is None and row['consecutive_failures']==0


def factory(transport):
    return lambda repo,evidence:PublicHTTP(repo,evidence,client=httpx.AsyncClient(transport=httpx.MockTransport(transport)),resolve_dns=False)


def feed(title='New AI model',url='https://example.com/article'):
    return f'''<rss version="2.0"><channel><title>Fixture feed</title><item><guid>one</guid><title>{title}</title><link>{url}</link><pubDate>{utcnow().strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate><description>AI model research</description></item></channel></rss>'''


def test_independent_failures_incremental_etag_and_disabled_sources(repo,tmp_path):
    calls=[]
    def respond(request):
        calls.append(request)
        if request.url.path=='/robots.txt':return httpx.Response(200,text='User-agent: *\nAllow: /')
        if request.url.path=='/broken':return httpx.Response(503,headers={'retry-after':'120'})
        if request.headers.get('if-none-match')=='fixture-etag':return httpx.Response(304,headers={'etag':'fixture-etag'})
        return httpx.Response(200,text=feed(),headers={'etag':'fixture-etag'})
    good=source();bad=source('broken').model_copy(update={'url':'https://broken.example/broken'});disabled=source('disabled',enabled=False)
    collector=NewsCollector(repo,[good,bad,disabled],tmp_path/'logs',http_factory=factory(respond))
    since=utcnow()-timedelta(days=1)
    first=asyncio.run(collector.scan(since=since));statuses={row['source_id']:row['status'] for row in first['reports']}
    assert statuses=={'test':'success','broken':'failed','disabled':'skipped_disabled'}
    assert first['totals']['inserted']==1
    second=asyncio.run(collector.scan(since=since));assert second['totals']['inserted']==0
    assert any(row['status']=='not_modified' for row in second['reports'])
    assert any(row['status']=='skipped_backoff' for row in second['reports'])


def test_robots_denied_and_redirect_to_private_address_blocked(repo,tmp_path):
    def respond(request):
        if request.url.path=='/robots.txt':return httpx.Response(200,text='User-agent: *\nDisallow: /feed')
        return httpx.Response(302,headers={'location':'http://127.0.0.1/secret'})
    async def check():
        client=httpx.AsyncClient(transport=httpx.MockTransport(respond));http=PublicHTTP(repo,tmp_path/'evidence',client=client,resolve_dns=False)
        with pytest.raises(FetchError,match='robots'):await http.get('https://example.com/feed',source())
        with pytest.raises(ValueError,match='Non-public'):await http.get('https://example.com/redirect',source(),respect_robots=False)
        await client.aclose()
    asyncio.run(check())


def test_gzip_stream_is_not_decoded_twice(repo,tmp_path):
    async def check():
        client=httpx.AsyncClient(transport=httpx.MockTransport(lambda request:httpx.Response(200,content=gzip.compress(b'hello AI'),headers={'content-encoding':'gzip'})))
        http=PublicHTTP(repo,tmp_path/'evidence',client=client,resolve_dns=False)
        assert (await http.get('https://example.com/feed',source(),respect_robots=False)).text=='hello AI'
        await client.aclose()
    asyncio.run(check())


def test_tun_dns_reviewed_hosts_verified_and_other_private_hosts_rejected(repo,tmp_path,monkeypatch):
    def dns(*args,**kwargs):return [(socket.AF_INET,socket.SOCK_STREAM,6,'',('198.18.0.92',443)),(socket.AF_INET6,socket.SOCK_STREAM,6,'',('2606:4700::1',443,0,0))]
    monkeypatch.setattr(socket,'getaddrinfo',dns);calls=[]
    def respond(request):calls.append(request);return httpx.Response(200,json={'Status':0,'Answer':[{'type':1,'data':'3.164.110.3'}]})
    async def check():
        client=httpx.AsyncClient(transport=httpx.MockTransport(respond));http=PublicHTTP(repo,tmp_path/'dns',client=client)
        assert await http.validate('https://huggingface.co/blog')=='https://huggingface.co/blog'
        with pytest.raises(FetchError,match='non-public'):await http.validate('https://evil.example/feed')
        assert len(calls)==1
        await client.aclose()
    asyncio.run(check())


def test_api_adapters_keep_dates_context_and_missing_fields(repo,tmp_path):
    now=utcnow().isoformat()
    def respond(request):
        if request.url.host=='api.github.com':return httpx.Response(200,json={'items':[{'full_name':'org/agent','html_url':'https://github.com/org/agent','id':1,'created_at':now,'pushed_at':now,'description':'AI agent','stargazers_count':5000}]})
        if request.url.host=='huggingface.co':return httpx.Response(200,json=[{'id':'org/model','createdAt':now,'lastModified':now,'likes':100}])
        if request.url.path.endswith('topstories.json'):return httpx.Response(200,json=[123])
        if request.url.host=='hacker-news.firebaseio.com':return httpx.Response(200,json={'id':123,'type':'story','title':'New GPU training','time':int(utcnow().timestamp()),'url':'https://publisher.example/story'})
        return httpx.Response(200,json={'articles':[{'title':'AI research','url':'https://example.com/json','summary':'New research'}]})
    async def check():
        client=httpx.AsyncClient(transport=httpx.MockTransport(respond));http=PublicHTTP(repo,tmp_path/'api',client=client,resolve_dns=False)
        base=source().model_dump()
        github=SourceConfig(**dict(base,id='github',kind='github',url='https://api.github.com/search/repositories',respect_robots=False))
        gh=await GitHubSource(github).collect(http,{},utcnow()-timedelta(days=1),5);assert 'NOT GitHub Trending' in gh.articles[0].metadata['ranking']
        hf=SourceConfig(**dict(base,id='hf',kind='huggingface',url='https://huggingface.co/api/models',respect_robots=False))
        result=await HuggingFaceSource(hf).collect(http,{},utcnow(),5);assert result.articles[0].summary is None and 'summary' in result.articles[0].missing_fields
        hn=SourceConfig(**dict(base,id='hn',kind='hacker_news',url='https://hacker-news.firebaseio.com/v0/topstories.json',respect_robots=False))
        result=await HackerNewsSource(hn).collect(http,{},utcnow(),5);assert result.articles[0].source_item_url.endswith('id=123')
        js=SourceConfig(**dict(base,id='json',kind='json_api',url='https://example.com/json',respect_robots=False,params={'items_path':['articles']}))
        result=await JSONNewsSource(js).collect(http,{},utcnow(),5);assert result.articles[0].published_at is None
        await client.aclose()
    asyncio.run(check())


def test_actual_apscheduler_tick_and_os_scan_lock(repo,tmp_path):
    def respond(request):
        if request.url.path=='/robots.txt':return httpx.Response(200,text='User-agent: *\nAllow: /')
        return httpx.Response(200,text=feed())
    collector=NewsCollector(repo,[source()],tmp_path/'scheduler',http_factory=factory(respond))
    result=asyncio.run(watch(collector,interval_seconds=1,duration_seconds=2.3))
    assert result['ticks']>=2 and result['batches'][0]['totals']['inserted']==1
    assert result['batches'][1]['reports'][0]['status']=='skipped_not_due'
    with scan_lock(repo.path):
        with pytest.raises(RuntimeError,match='active'):
            with scan_lock(repo.path):pass
