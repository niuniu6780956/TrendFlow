"""Small independent adapters for published feeds and documented public APIs."""
from abc import ABC,abstractmethod
from dataclasses import dataclass,field
from datetime import timedelta
import json
import re
from urllib.parse import urljoin

import feedparser

from .models import ArticleData,SourceConfig,Category
from .cleaning import plain_text,parse_date
from .network import FetchError


@dataclass
class Batch:
    articles:list[ArticleData]=field(default_factory=list)
    state:dict=field(default_factory=dict)
    not_modified:bool=False
    invalid:int=0
    warnings:list[str]=field(default_factory=list)


class NewsSource(ABC):
    def __init__(self,config:SourceConfig):self.config=config
    @abstractmethod
    async def collect(self,http,state,since,limit)->Batch:...

    async def request(self,http,state,*,params=None):
        import httpx
        url=str(httpx.URL(self.config.url,params=params)) if params else self.config.url
        headers={}
        if state.get('cache_url')==url:
            if state.get('etag'):headers['If-None-Match']=state['etag']
            if state.get('last_modified'):headers['If-Modified-Since']=state['last_modified']
        response=await http.get(url,self.config,headers=headers)
        if response.status_code not in (200,304):raise FetchError(f'Source returned HTTP {response.status_code}')
        new_state={'cache_url':url,'etag':response.headers.get('etag') or state.get('etag'),'last_modified':response.headers.get('last-modified') or state.get('last_modified')}
        return response,new_state

    def article(self,*,title,url,published=None,updated=None,summary=None,body=None,body_status='not_available',item_id=None,item_url=None,metadata=None):
        date=parse_date(published)
        return ArticleData(source_id=self.config.id,source_item_id=str(item_id) if item_id is not None else None,
            source_item_url=item_url or url,title=plain_text(title) or '',original_title=str(title),url=url,
            published_at=date,published_raw=str(published) if published is not None else None,
            publication_status='provided' if date else 'unparseable' if published is not None else 'missing',
            source_updated_at=parse_date(updated),summary=plain_text(summary),body=plain_text(body),body_status=body_status,
            categories=self.config.defaults,metadata=metadata or {})


class RSSSource(NewsSource):
    async def collect(self,http,state,since,limit):
        params=None
        if self.config.kind=='arxiv':
            params={'search_query':self.config.params.get('search_query','cat:cs.AI OR cat:cs.LG OR cat:cs.CL'),'start':0,'max_results':limit,'sortBy':'lastUpdatedDate','sortOrder':'descending'}
        previous_since=parse_date(state.get('processed_since'))
        conditional=state if state.get('parser_version')==2 and state.get('processed_limit',0)>=limit and previous_since is not None and previous_since<=since and state.get('body_enabled')==self.config.fetch_body else {}
        response,new_state=await self.request(http,conditional,params=params)
        new_state.update(processed_limit=limit,processed_since=since.isoformat(),body_enabled=self.config.fetch_body,parser_version=2)
        if response.status_code==304:return Batch(state=new_state,not_modified=True)
        parsed=feedparser.parse(response.content)
        if not parsed.entries and (parsed.get('bozo') or not parsed.get('version')):raise FetchError('Response is not a usable RSS/Atom feed')
        result=Batch(state=new_state)
        if parsed.get('bozo'):result.warnings.append('Feed parser reported malformed content; valid entries retained')
        for item in parsed.entries[:limit]:
            try:
                if not item.get('link'):raise ValueError('Missing original article URL')
                link=urljoin(str(response.url),item.get('link',''))
                content=item.get('content') or []
                body=content[0].get('value') if content else None
                meta={'raw_item_id':item.get('id'),'publisher_feed':self.config.url,'publication_context':'publisher feed timestamp'}
                if self.config.kind=='arxiv':
                    identifier=(item.get('id') or link).rsplit('/',1)[-1]
                    base=re.sub(r'v\d+$','',identifier)
                    link='https://arxiv.org/abs/'+base
                    meta.update(arxiv_version=identifier,authors=[author.get('name') for author in item.get('authors',[])],notice='Research preprint metadata; not peer-review verification')
                result.articles.append(self.article(title=item['title'],url=link,published=item.get('published'),updated=dict(item).get('updated'),
                    summary=item.get('summary') or item.get('description'),body=body,body_status='feed_content' if body else 'summary_only' if item.get('summary') else 'not_available',
                    item_id=item.get('id') or link,metadata=meta))
            except (ValueError,KeyError,TypeError):result.invalid+=1
        return result


class GitHubSource(NewsSource):
    async def collect(self,http,state,since,limit):
        query=self.config.params.get('query','topic:artificial-intelligence stars:>500 archived:false')+' pushed:>='+since.date().isoformat()
        response,new_state=await self.request(http,state,params={'q':query,'sort':'stars','order':'desc','per_page':min(100,limit)})
        if response.status_code==304:return Batch(state=new_state,not_modified=True)
        data=response.json();result=Batch(state=new_state)
        if data.get('incomplete_results'):result.warnings.append('GitHub reported incomplete search results')
        for item in data.get('items',[])[:limit]:
            try:result.articles.append(self.article(title=item['full_name'],url=item['html_url'],published=item.get('created_at'),updated=item.get('pushed_at'),summary=item.get('description'),
                body_status='api_description',item_id=item['id'],metadata={'stars':item.get('stargazers_count'),'language':item.get('language'),'license':item.get('license'),
                'publication_context':'repository creation; recency uses last pushed time','ranking':'star-ranked public repository search; NOT GitHub Trending'}))
            except (ValueError,KeyError,TypeError):result.invalid+=1
        return result


class HuggingFaceSource(NewsSource):
    async def collect(self,http,state,since,limit):
        response,new_state=await self.request(http,state,params={'sort':'trendingScore','direction':-1,'limit':limit,'full':'true','pipeline_tag':'text-generation'})
        if response.status_code==304:return Batch(state=new_state,not_modified=True)
        data=response.json()
        if not isinstance(data,list):raise FetchError('Hugging Face returned no model list')
        result=Batch(state=new_state)
        for item in data[:limit]:
            try:
                identifier=item['id'];url='https://huggingface.co/'+identifier
                result.articles.append(self.article(title=identifier,url=url,published=item.get('createdAt'),updated=item.get('lastModified'),
                    summary=None,body_status='metadata_only',item_id=identifier,
                    metadata={'pipeline_tag':item.get('pipeline_tag'),'likes':item.get('likes'),'downloads':item.get('downloads'),
                    'tags':item.get('tags',[]),'sha':item.get('sha'),'publication_context':'model repository creation; recency uses lastModified','license_notice':'Public metadata does not imply an open-source model license'}))
            except (ValueError,KeyError,TypeError):result.invalid+=1
        return result


class HackerNewsSource(NewsSource):
    async def collect(self,http,state,since,limit):
        response,_=await self.request(http,{},params=None)
        ids=response.json()
        if not isinstance(ids,list):raise FetchError('HN story list is invalid')
        result=Batch(state={})
        for identifier in ids[:limit]:
            if not isinstance(identifier,int):result.invalid+=1;continue
            try:
                item_response=await http.get(f'https://hacker-news.firebaseio.com/v0/item/{identifier}.json',self.config)
                if item_response.status_code!=200:raise FetchError('HN item request failed')
                item=item_response.json()
                if not item or item.get('deleted') or item.get('dead') or item.get('type')!='story':continue
                discussion=f'https://news.ycombinator.com/item?id={identifier}'
                result.articles.append(self.article(title=item['title'],url=item.get('url') or discussion,published=item.get('time'),summary=item.get('text'),
                    body=item.get('text'),body_status='hn_post_text' if item.get('text') else 'link_only',item_id=identifier,item_url=discussion,
                    metadata={'score':item.get('score'),'comments':item.get('descendants'),'publication_context':'HN submission timestamp, not the linked publisher publication time'}))
            except (ValueError,KeyError,TypeError):result.invalid+=1
            except FetchError:
                result.warnings.append(f'HN item {identifier} unavailable; no substitution')
        if not result.articles and result.warnings:raise FetchError('All HN item requests failed')
        return result


class JSONNewsSource(NewsSource):
    """Configurable anonymous public JSON endpoint; no API keys or paid endpoints."""
    async def collect(self,http,state,since,limit):
        response,new_state=await self.request(http,state)
        if response.status_code==304:return Batch(state=new_state,not_modified=True)
        data=response.json();mapping=self.config.params.get('fields',{})
        for key in self.config.params.get('items_path',[]):data=data[key]
        if not isinstance(data,list):raise FetchError('Configured JSON article path is not a list')
        result=Batch(state=new_state)
        for item in data[:limit]:
            try:
                get=lambda key:item.get(mapping.get(key,key))
                result.articles.append(self.article(title=get('title'),url=get('url'),published=get('published_at'),updated=get('updated_at'),summary=get('summary'),body=get('body'),
                    body_status='api_content' if get('body') else 'api_description',item_id=get('id')))
            except (ValueError,KeyError,TypeError,AttributeError):result.invalid+=1
        return result


ADAPTERS={'rss':RSSSource,'official_blog':RSSSource,'arxiv':RSSSource,'github':GitHubSource,'huggingface':HuggingFaceSource,'hacker_news':HackerNewsSource,'json_api':JSONNewsSource}


def load_sources(path):
    raw=json.loads(path.read_text(encoding='utf-8'))
    sources=[SourceConfig.model_validate({'interval_seconds':raw.get('default_interval_seconds',1800),**value}) for value in raw['sources']]
    if len({source.id for source in sources})!=len(sources):raise ValueError('Duplicate source IDs')
    return sources
