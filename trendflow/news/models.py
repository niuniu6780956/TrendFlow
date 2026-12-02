from datetime import datetime,timezone
from enum import Enum
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator


def utcnow():return datetime.now(timezone.utc)


class Category(str,Enum):
    LLM='大模型'
    AGENT='AI Agent'
    OPEN_SOURCE='开源项目'
    APPLICATION='AI应用'
    PROGRAMMING='编程技术'
    RESEARCH='AI学术研究'
    COMPUTE='芯片与算力'
    INDUSTRY='科技产业'


class SourceConfig(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id:str=Field(pattern=r'^[a-z0-9_-]{1,64}$')
    name:str
    kind:Literal['rss','official_blog','json_api','github','hacker_news','arxiv','huggingface']
    url:str
    enabled:bool=True
    interval_seconds:int=Field(default=1800,ge=60)
    timeout_seconds:float=Field(default=25,gt=0,le=120)
    min_request_interval:float=Field(default=2,ge=.1,le=60)
    limit:int=Field(default=40,ge=1,le=200)
    respect_robots:bool=True
    fetch_body:bool=False
    max_body_fetches:int=Field(default=2,ge=0,le=10)
    backoff_initial_seconds:int=Field(default=60,ge=1)
    max_backoff_seconds:int=Field(default=3600,ge=60)
    documentation_url:str
    access_note:str
    defaults:list[Category]=Field(default_factory=list)
    params:dict=Field(default_factory=dict)

    @field_validator('url','documentation_url')
    @classmethod
    def public_http_url(cls,value):
        from .cleaning import normalize_url
        return normalize_url(value)


class ArticleData(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source_id:str
    source_item_id:str|None=None
    source_item_url:str
    title:str=Field(min_length=1,max_length=2000)
    original_title:str|None=None
    url:str
    published_at:datetime|None=None
    published_raw:str|None=None
    source_updated_at:datetime|None=None
    publication_status:Literal['provided','missing','unparseable']='missing'
    collected_at:datetime=Field(default_factory=utcnow)
    summary:str|None=None
    body:str|None=None
    body_status:str='not_available'
    categories:list[Category]=Field(default_factory=list)
    metadata:dict=Field(default_factory=dict)
    missing_fields:list[str]=Field(default_factory=list)
    trust_level:Literal['untrusted_external']='untrusted_external'

    @field_validator('url','source_item_url')
    @classmethod
    def valid_url(cls,value):
        from .cleaning import normalize_url
        normalize_url(value)
        return value

    @field_validator('published_at','source_updated_at','collected_at')
    @classmethod
    def timezone_required(cls,value):
        if value is not None and value.tzinfo is None:raise ValueError('Datetime must include an explicit timezone')
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode='after')
    def label_missing(self):
        if self.original_title is None:self.original_title=self.title
        self.missing_fields=sorted((set(self.missing_fields)-{'published_at','summary','body'})|{key for key in ('published_at','summary','body') if getattr(self,key) is None})
        return self


class CollectionReport(BaseModel):
    run_id:str
    source_id:str
    trigger:str='manual'
    status:str
    fetched:int=0
    relevant:int=0
    inserted:int=0
    updated:int=0
    duplicates:int=0
    filtered:int=0
    invalid:int=0
    warnings:list[str]=Field(default_factory=list)
    error:str|None=None


class NewsEvent(BaseModel):
    id:str
    representative_article_id:str
    representative_title:str
    status:Literal['unverified']='unverified'
    created_at:datetime=Field(default_factory=utcnow)


class TopicCandidate(BaseModel):
    id:str
    event_id:str
    article_id:str
    score:float=Field(ge=0,le=1)
    reason:str
    status:Literal['needs_agent_review']='needs_agent_review'
    created_at:datetime=Field(default_factory=utcnow)
