"""Named trusted-host operations; no execution of arbitrary model-returned calls."""
import inspect
import sqlite3
import json
import hashlib
import jsonschema
from .base import AgentBlocked


class HostTools:
    def __init__(self):self.bindings={}

    def register(self,name,schema,callback,*,network=False):
        self.bindings[name]=(schema,callback,network)

    async def execute(self,call,*,allow_network=False):
        if call.name not in self.bindings:raise AgentBlocked('capability_missing','HOST_TOOL_NOT_BOUND')
        schema,callback,network=self.bindings[call.name]
        try:jsonschema.validate(call.arguments,schema)
        except jsonschema.ValidationError:raise AgentBlocked('failed','TOOL_ARGUMENTS_INVALID') from None
        if network and not allow_network:raise AgentBlocked('awaiting_authorization','NETWORK_RETRIEVAL_AUTHORIZATION_REQUIRED')
        value=callback(**call.arguments)
        return await value if inspect.isawaitable(value) else value


def default_tools(project_root,workspace):
    from pathlib import Path
    tools=HostTools();dbpath=Path(project_root)/'data/news.sqlite3'
    query_schema={'type':'object','properties':{'query':{'type':'string','minLength':1,'maxLength':200},'limit':{'type':'integer','minimum':1,'maximum':10}},'required':['query'],'additionalProperties':False}
    def news_lookup(query,limit=5):
        if not dbpath.is_file():raise AgentBlocked('capability_missing','NEWS_DATABASE_UNAVAILABLE')
        db=sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
        try:
            memberships=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_memberships'").fetchone()
            join='LEFT JOIN event_memberships em ON em.article_id=a.id LEFT JOIN news_events e ON e.id=em.event_id' if memberships else 'LEFT JOIN news_events e ON e.representative_article_id=a.id'
            rows=db.execute('SELECT a.id,a.title,a.source_id,a.canonical_url,a.last_seen_at,a.body,e.id AS event_id FROM news_articles a '+join+' WHERE a.title LIKE ? ORDER BY a.last_seen_at DESC LIMIT ?',('%'+query+'%',limit)).fetchall()
            news=[{'id':x['id'],'title':x['title'],'source_id':x['source_id'],'url':x['canonical_url'],'event_id':x['event_id'] or 'unclustered:'+x['id'],'observed_at':x['last_seen_at'],'body':(x['body'] or '')[:6000]} for x in rows]
            return {'tool':'news_lookup','artifacts':{'news':news}}
        finally:db.close()
    tools.register('news_lookup',query_schema,news_lookup)
    def controlled_search(query,limit=5):
        result=news_lookup(query,limit)
        return {'tool':'controlled_search','artifacts':{'evidence':[{'id':x['id'],'url':x['url'],'body':x['body'],'retrieved_at':x['observed_at']} for x in result['artifacts']['news'] if x['body']]}}
    tools.register('controlled_search',query_schema,controlled_search)
    async def source_fetch(article_id):
        from ..production.research import fetch_primary
        if not dbpath.is_file():raise AgentBlocked('capability_missing','NEWS_DATABASE_UNAVAILABLE')
        db=sqlite3.connect(dbpath.resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
        try:row=db.execute('SELECT id,title,source_id,canonical_url,published_at FROM news_articles WHERE id=?',(article_id,)).fetchone()
        finally:db.close()
        if row is None:raise AgentBlocked('failed','UNKNOWN_NEWS_ARTICLE')
        # The existing fetcher enforces source rules, public-network and robots policies.
        retrieval=Path(workspace)/'.retrieval'/hashlib.sha256(article_id.encode()).hexdigest()[:24]
        retrieval.mkdir(parents=True,exist_ok=True)
        sources=await fetch_primary(retrieval,dict(row))
        return {'tool':'source_fetch','artifacts':{'evidence':[{'id':article_id+'_'+s['id'],'url':s['url'],'body':s['body'],'retrieved_at':s['retrieved_at']} for s in sources]}}
    tools.register('source_fetch',{'type':'object','properties':{'article_id':{'type':'string','maxLength':100}},'required':['article_id'],'additionalProperties':False},source_fetch,network=True)
    def catalog(query,limit=5,*,music=False):
        path=Path(project_root)/'media-library/catalog.sqlite3'
        if not path.is_file():raise AgentBlocked('capability_missing','ASSET_CATALOG_UNAVAILABLE')
        db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
        try:rows=db.execute('SELECT id,kind,sha256,metadata_json FROM assets WHERE metadata_json LIKE ? LIMIT ?',('%'+query+'%',limit)).fetchall()
        finally:db.close()
        assets=[];tracks=[]
        for row in rows:
            meta=json.loads(row['metadata_json'])
            assets.append({'id':row['id'],'url':meta.get('source_url') or 'local-user-owned','author':meta['author'],
                           'license':meta['license_name'],'event':meta.get('name','unspecified'),
                           'sha256':row['sha256'],'permission_status':'declared_allowed' if meta.get('commercial_use_allowed') else 'unknown'})
            if row['kind']=='music' and meta.get('bpm') is not None and meta.get('beats'):
                tracks.append({'id':row['id'],'bpm':meta['bpm'],'beats':meta['beats'],
                               'energy':[x['energy'] if 'energy' in x else x['rms'] for x in meta.get('energy_curve',[]) if 'energy' in x or 'rms' in x],
                               'sections':[json.dumps(x,ensure_ascii=False) for x in meta.get('sections',[])], 'license':meta['license_name']})
        return {'tool':'music_lookup' if music else 'asset_lookup','artifacts':{'music_analysis':{'tracks':tracks}} if music else {'assets':assets}}
    tools.register('asset_lookup',query_schema,lambda query,limit=5:catalog(query,limit))
    tools.register('music_lookup',query_schema,lambda query,limit=5:catalog(query,limit,music=True))
    return tools
