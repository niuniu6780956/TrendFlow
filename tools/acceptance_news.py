"""Real public-source acceptance. Evidence is retained; no simulated articles."""
import argparse
import asyncio
from datetime import timedelta
import json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.news.models import utcnow,SourceConfig
from trendflow.news.sources import load_sources
from trendflow.news.storage import open_repository
from trendflow.news.service import NewsCollector
from trendflow.news.scheduler import watch

OUT=ROOT/'logs/news/acceptance'


async def main(phase):
    OUT.mkdir(parents=True,exist_ok=True)
    sources=load_sources(ROOT/'config/news-sources.json');repo=open_repository(ROOT/'data/news.sqlite3')
    try:
        collector=NewsCollector(repo,sources,ROOT/'logs/news')
        if phase in ('scan','repeat'):
            window=OUT/'window.json'
            if not window.exists():save(window,{'since':(utcnow()-timedelta(days=14)).isoformat(),'until':(utcnow()+timedelta(minutes=5)).isoformat()})
            from trendflow.news.cleaning import parse_date
            data=json.loads(window.read_text(encoding='utf-8'))
            before=repo.db.execute('SELECT count(*) FROM news_articles').fetchone()[0]
            result=await collector.scan(since=parse_date(data['since']),until=parse_date(data['until']),trigger='acceptance_'+phase)
            after=repo.db.execute('SELECT count(*) FROM news_articles').fetchone()[0]
            result.update(count_before=before,count_after=after,new_unique_rows=after-before)
        elif phase=='scheduler':
            # A real interval job, kept brief for acceptance. Per-source due and
            # HTTP limits remain enforced; repeated ticks are not extra crawls.
            scheduled_repo=open_repository(OUT/'scheduler.sqlite3')
            try:
                scheduled_collector=NewsCollector(scheduled_repo,[next(source for source in sources if source.id=='ithome')],ROOT/'logs/news')
                result=await watch(scheduled_collector,source_ids=['ithome'],interval_seconds=2,duration_seconds=10,limit=40)
                result['validation_database']=str(scheduled_repo.path)
                result['actual_persisted_articles']=scheduled_repo.db.execute('SELECT count(*) FROM news_articles').fetchone()[0]
            finally:scheduled_repo.close()
        elif phase=='failure':
            # Public nonexistent endpoint, not fake news. It must fail while
            # the normal HN adapter still processes real API data.
            broken=SourceConfig(id='acceptance_failure',name='Controlled public HTTP404 failure',kind='rss',url='https://github.blog/trendflow-acceptance-missing-feed',
                documentation_url='https://github.blog/feed/',access_note='Acceptance only: nonexistent public URL; never a production source',min_request_interval=2)
            normal=next(source for source in sources if source.id=='hacker_news').model_copy(update={'limit':5})
            result=await NewsCollector(repo,[broken,normal],ROOT/'logs/news').scan(trigger='acceptance_failure_isolation')
            repo.sync_sources([broken.model_copy(update={'enabled':False})])
        else:raise ValueError('Unknown phase')
        save(OUT/(phase+'.json'),result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:repo.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['scan','repeat','scheduler','failure']);args=parser.parse_args();asyncio.run(main(args.phase))
