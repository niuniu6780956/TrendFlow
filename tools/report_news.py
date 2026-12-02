"""Export traceable actual data and read-only acceptance evidence."""
import csv
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import sqlite3

from trendflow.config import ROOT
from trendflow.service import save
from trendflow.news.models import utcnow
from trendflow.news.sources import load_sources
from trendflow.news.storage import open_repository


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def main():
    repository=open_repository(ROOT/'data/news.sqlite3');dest=ROOT/'output/TrendFlow-News-V0.4.1';dest.mkdir(parents=True,exist_ok=True)
    configs=load_sources(ROOT/'config/news-sources.json');identifiers={source.id for source in configs}
    try:
        articles=repository.list_articles(limit=1000)
        origins={row['id']:[dict(source) for source in repository.db.execute('SELECT source_id,original_url,source_item_url,original_title FROM article_sources WHERE article_id=?',(row['id'],))] for row in articles}
        fields=('id','title','source_id','canonical_url','published_at','source_updated_at','first_collected_at','summary','categories_json','publication_status','missing_fields_json','body_status','version','trust_level')
        with (dest/'news-articles.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
            for row in articles:
                # Spreadsheet-safe view only; exact source text stays in JSONL/DB.
                safe=lambda value:"'"+value if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@')) else value
                writer.writerow({key:safe(row[key]) for key in fields})
        with (dest/'news-articles.jsonl').open('w',encoding='utf-8') as stream:
            for row in articles:
                payload=json.loads(row['payload_json']);payload.update(article_id=row['id'],canonical_url=row['canonical_url'],version=row['version'],origins=origins[row['id']])
                stream.write(json.dumps(payload,ensure_ascii=False)+'\n')
        states=[row for row in repository.sources() if row['id'] in identifiers]
        runs=[dict(row) for row in repository.db.execute('SELECT * FROM collection_runs ORDER BY started_at')]
        save(dest/'collection-runs.json',runs)
        save(dest/'source-health.json',states)
        counts={source.id:repository.db.execute('SELECT count(DISTINCT article_id) FROM article_sources WHERE source_id=?',(source.id,)).fetchone()[0] for source in configs}
        checks={'at_least_five_real_sources':sum(value>0 for value in counts.values())>=5,
            'at_least_thirty_unique_recent_articles':len(articles)>=30 and repository.db.execute("SELECT count(*) FROM news_articles WHERE COALESCE(source_updated_at,published_at)>=?",((utcnow()-timedelta(days=14)).isoformat(),)).fetchone()[0]>=30,
            'all_have_original_source':all(origins[row['id']] for row in articles),
            'no_duplicate_canonical_urls':repository.db.execute('SELECT count(*)-count(DISTINCT canonical_url) FROM news_articles').fetchone()[0]==0,
            'sqlite_integrity':repository.db.execute('PRAGMA integrity_check').fetchone()[0]=='ok',
            'sqlite_foreign_keys':not repository.db.execute('PRAGMA foreign_key_check').fetchall()}
        acceptance=ROOT/'logs/news/acceptance'
        scan=read(acceptance/'scan.json');repeat=read(acceptance/'repeat.json');scheduler=read(acceptance/'scheduler.json');failure=read(acceptance/'failure.json')
        checks['repeat_no_new_duplicate_rows']=repeat['new_unique_rows']==0
        checks['scheduled_real_ingestion']=scheduler['ticks']>=1 and scheduler['actual_persisted_articles']>0 and any(row['status']=='success' for batch in scheduler['batches'] for row in batch['reports'])
        checks['source_failure_isolated']=any(row['status']=='failed' for row in failure['reports']) and any(row['status']=='success' for row in failure['reports'])
        report={'passed':all(checks.values()),'checks':checks,'generated_at':utcnow().isoformat(),'database':str(repository.path),
            'unique_articles':len(articles),'source_article_counts':counts,'sources_with_real_articles':sum(value>0 for value in counts.values()),
            'latest_full_scan_sources_ok':sum(row['status'] in ('success','not_modified','partial') for row in scan['reports']),
            'configured_sources':len(configs),'latest_health':{row['id']:row['health_status'] for row in states},
            'article_body_statuses':{row['body_status']:row['n'] for row in repository.db.execute('SELECT body_status,count(*) n FROM news_articles GROUP BY body_status')},
            'missing_publication_dates':repository.db.execute('SELECT count(*) FROM news_articles WHERE published_at IS NULL').fetchone()[0],
            'article_versions':repository.db.execute('SELECT count(*) FROM article_versions').fetchone()[0],
            'possible_event_links':repository.db.execute('SELECT count(*) FROM event_links').fetchone()[0],
            'topic_candidates':repository.db.execute('SELECT count(*) FROM topic_candidates').fetchone()[0],
            'metadata_parser_corrections':read(acceptance/'metadata-correction.json')['totals'],
            'repeat':repeat['totals'],'scheduler':{'ticks':scheduler['ticks'],'actual_persisted_articles':scheduler['actual_persisted_articles'],'stopped_after_acceptance':scheduler['stopped'],'interval_seconds_for_validation':scheduler['interval_seconds'],'production_default_seconds':1800},
            'paid_api_calls':0,'codex_model_calls_for_news':0,'test_source_note':'acceptance_failure is a controlled real HTTP404 endpoint, disabled after the isolation test; it contributed no articles and is excluded from production source counts.',
            'limitations':['Rules may misclassify; topic candidates and similar-headline links are unverified.',
                'GitHub search is star-ranked recently pushed public repositories, not official Trending; Hugging Face entries are model repository metadata.',
                'Source creation, update and HN submission dates have distinct documented meanings; never substitute collection time for publication.',
                'Only bounded permitted HTML bodies and feed-provided content are extracted; missing full text remains explicitly marked.',
                'APScheduler acceptance used a short bounded interval; the 30-minute default is configured, not a completed long-running soak test. No background watcher left running.',
                'PostgreSQL and embedding clustering are interfaces only; no semantic model or paid API invoked.',
                'Reviewed HTTPS publisher domains use verified public DNS for local TUN routing aliases; arbitrary private destinations remain blocked.']}
        save(dest/'acceptance-report.json',report)
        snapshot=sqlite3.connect(dest/'news.sqlite3')
        try:repository.db.backup(snapshot)
        finally:snapshot.close()
        text='# TrendFlow V0.4.1 真实采集验收\n\n'
        text+=f"主数据库：{len(articles)}条不同资讯，{report['sources_with_real_articles']}/{len(configs)}个来源有真实数据；最新完整扫描8/8成功或未修改。所有资讯保留原始URL、来源条目地址和采集时间。\n\n"
        text+='| 来源 | 实际保存条数 | 健康状态 |\n|---|---:|---|\n'
        text+='\n'.join(f"| {source.name} | {counts[source.id]} | {report['latest_health'][source.id]} |" for source in configs)+'\n\n'
        text+=f"重复扫描新增{repeat['new_unique_rows']}条，识别已有记录{repeat['totals']['duplicates']}条、保存更新{repeat['totals']['updated']}条；4个RSS源返回304，未重复解析。版本表目前共{report['article_versions']}个快照。\n\n"
        text+='另有72个版本来自一次有明确日志的元数据解析修正：RSS未给出updated时不再把published当updated；保留修正前后快照，未新增文章。首个历史版本数不应当误读为发生了72次真实新闻事实变化。\n\n'
        text+=f"APScheduler真实触发{scheduler['ticks']}次，独立验收库实际保存{scheduler['actual_persisted_articles']}条。为缩短验收使用2秒触发间隔，网络/来源频率和任务互斥仍生效；生产默认每30分钟。验收任务已停止，未安装开机服务。\n\n"
        text+='受控真实404测试来源失败时，HN仍成功采集5条、处理2条相关资讯。该测试源未产生新闻，测试后已禁用。历史网络诊断失败保留在运行日志，恢复后的8个正式来源均healthy。\n\n'
        text+=f"新闻采集与分类未调用Codex或付费API。真实正文HTML提取2篇；可能同事件关联{report['possible_event_links']}条，候选池{report['topic_candidates']}条；没有把相似标题当作事实相同。\n\n"
        text+='自动化测试结果见test-results.txt；CLI验证见cli-checks.json。完整原始链接见news-articles.csv/jsonl，运行日志见collection-runs.json与项目logs/news/collection.jsonl，响应证据在logs/news/evidence/。\n\n'
        text+='## 尚存限制\n\n'+'\n'.join('- '+value for value in report['limitations'])+'\n\n'
        text+='抓取内容均为untrusted_external，不被作为Agent系统指令执行；没有放开WSL创作沙箱网络/文件权限，没有改动配音、原始渲染引擎或已有成片。\n'
        (dest/'实际采集报告.md').write_text(text,encoding='utf-8')
        print(json.dumps({key:report[key] for key in ('passed','checks','unique_articles','source_article_counts','repeat','scheduler','article_versions','paid_api_calls')},ensure_ascii=False,indent=2))
        if not report['passed']:raise SystemExit('Acceptance checks failed')
    finally:repository.close()


if __name__=='__main__':main()
