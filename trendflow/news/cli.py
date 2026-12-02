import asyncio
from datetime import datetime,timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from ..config import ROOT
from .models import Category,utcnow
from .sources import load_sources
from .storage import open_repository
from .service import NewsCollector
from .scheduler import watch


def add_parser(subparsers):
    parser=subparsers.add_parser('news',help='Trusted public AI/technology news collector')
    parser.add_argument('--db',default=str(ROOT/'data/news.sqlite3'))
    parser.add_argument('--config',type=Path,default=ROOT/'config/news-sources.json')
    commands=parser.add_subparsers(dest='news_action',required=True)
    for name in ('scan','list','sources','detail','watch','embed','cluster','vectors','rank','select-topic','memory','heat'):
        command=commands.add_parser(name)
        if name in ('scan','list','watch'):command.add_argument('--source',action='append')
        if name in ('scan','list'):
            command.add_argument('--since');command.add_argument('--until')
        if name in ('scan','list','watch'):command.add_argument('--limit',type=int,default=None)
        if name in ('scan','list'):command.add_argument('--category',choices=[category.value for category in Category])
        if name=='detail':command.add_argument('article_id')
        if name=='scan':command.add_argument('--enrich-body',action='store_true')
        if name in ('scan','watch'):command.add_argument('--embed',choices=['e5-onnx-int8','tfidf'],help='Optional local incremental vectors after collection; serialized against rendering')
        if name=='watch':
            command.add_argument('--interval-seconds',type=float)
            command.add_argument('--duration-seconds',type=float)
        if name=='sources':
            command.add_argument('--enable');command.add_argument('--disable')
        if name in ('embed','cluster'):
            command.add_argument('--backend',choices=['e5-onnx-int8','tfidf'],default='e5-onnx-int8')
            command.add_argument('--semantic-config',type=Path,default=ROOT/'config/semantic.json')


def parse_filter(value):
    if not value:return None
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.tzinfo is None:parsed=parsed.replace(tzinfo=ZoneInfo('Asia/Shanghai'))
    return parsed


def main(args):
    if args.news_action in ('rank','select-topic','memory','heat'):
        from .editorial_service import local_rank,select_topic
        from .editorial_store import EditorialStore
        if args.news_action=='rank':result=local_rank(args.db)
        elif args.news_action=='select-topic':result=asyncio.run(select_topic(args.db))
        else:
            store=EditorialStore(args.db)
            try:
                if args.news_action=='memory':result=store.memories()
                else:result=[dict(row) for row in store.db.execute('SELECT * FROM event_heat_snapshots ORDER BY observed_at DESC LIMIT 30')]
            finally:store.close()
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    if args.news_action in ('embed','cluster','vectors'):
        from .semantic_service import update_embeddings,cluster_cached
        from .semantic_config import load_semantic_settings
        from .vector_store import VectorStore
        if args.news_action=='embed':result=update_embeddings(args.db,backend=args.backend,settings=load_semantic_settings(args.semantic_config))
        else:
            store=VectorStore(args.db)
            try:
                if args.news_action=='vectors':
                    result={'models':[dict(row) for row in store.db.execute('SELECT model_key,backend,created_at FROM vector_models')],
                            'cache_entries':store.db.execute('SELECT count(*) FROM vector_cache').fetchone()[0],
                            'current_article_bindings':store.db.execute('SELECT count(*) FROM article_vectors').fetchone()[0]}
                else:
                    row=store.db.execute('SELECT model_key FROM vector_models WHERE backend=? ORDER BY created_at DESC LIMIT 1',(args.backend,)).fetchone()
                    if not row:raise ValueError('Run news embed for this backend first')
                    key=row['model_key']
            finally:store.close()
            if args.news_action=='cluster':
                cfg=load_semantic_settings(args.semantic_config)
                result=cluster_cached(args.db,key,threshold=cfg.e5_similarity_threshold if args.backend=='e5-onnx-int8' else cfg.tfidf_similarity_threshold,max_articles=cfg.max_cluster_articles)
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    sources=load_sources(args.config)
    if args.news_action=='sources' and (args.enable or args.disable):
        if args.enable and args.disable:raise ValueError('Enable or disable one source at a time')
        identifier=args.enable or args.disable
        if identifier not in {source.id for source in sources}:raise ValueError('Unknown source ID')
        raw=json.loads(args.config.read_text(encoding='utf-8'))
        for source in raw['sources']:
            if source['id']==identifier:source['enabled']=bool(args.enable)
        from ..service import save
        save(args.config,raw);sources=load_sources(args.config)
    repository=open_repository(args.db)
    try:
        collector=NewsCollector(repository,sources,ROOT/'logs/news')
        if args.news_action=='sources':
            fields=('id','name','kind','enabled','health_status','last_attempt_at','last_success_at','next_due_at','next_retry_at','consecutive_failures','last_error')
            result=[{key:row[key] for key in fields} for row in repository.sources() if row['id'] in {source.id for source in sources}]
        elif args.news_action=='list':
            if args.source and len(args.source)>1:raise ValueError('list currently accepts one source filter')
            rows=repository.list_articles(since=parse_filter(args.since),until=parse_filter(args.until),category=args.category,source=args.source[0] if args.source else None,limit=args.limit or 30)
            fields=('id','source_id','title','canonical_url','published_at','source_updated_at','categories_json','publication_status','missing_fields_json')
            result=[{key:row[key] for key in fields} for row in rows]
        elif args.news_action=='detail':result=repository.detail(args.article_id)
        elif args.news_action=='scan':
            result=asyncio.run(collector.scan(source_ids=args.source,since=parse_filter(args.since),until=parse_filter(args.until),category=args.category,limit=args.limit,enrich_body=args.enrich_body))
            if args.embed:
                from .semantic_service import update_embeddings
                try:result['embeddings']=update_embeddings(args.db,backend=args.embed)
                except Exception as exc:result['embeddings']={'status':'deferred_or_failed','error_type':type(exc).__name__,'no_silent_backend_fallback':True}
        else:result=asyncio.run(watch(collector,source_ids=args.source,interval_seconds=args.interval_seconds,duration_seconds=args.duration_seconds,limit=args.limit,embed_backend=args.embed))
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:repository.close()
