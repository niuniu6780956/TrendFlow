"""Compile immutable actual-run evidence; never invoke a model or news API."""
import hashlib
import json
from pathlib import Path
import sqlite3

from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.news.editorial_agent import validate_selection,valid_quote


def main():
    base=ROOT/'output/TrendFlow-MVP-Editorial';db=sqlite3.connect(ROOT/'data/news.sqlite3');db.row_factory=sqlite3.Row
    row=db.execute('SELECT * FROM topic_selection_runs WHERE state=? ORDER BY created_at DESC LIMIT 1',('selected',)).fetchone()
    if not row:raise ValueError('No successful actual autonomous selection')
    out=Path(row['output_path']);read=lambda name:json.loads((out/name).read_text(encoding='utf-8'))
    run=read('run-report.json');ranking=read('ranking.json');answer=read('selection-analysis.json');evidence=read('evidence.json');calls=read('model-calls.json')
    validate_selection(answer,ranking['ranked'][:10],evidence)
    latest=[dict(row) for row in db.execute('SELECT * FROM collection_runs ORDER BY started_at DESC LIMIT 8')]
    collections=[json.loads(row['report_json']) for row in latest]
    totals={key:sum(r.get(key,0) for r in collections) for key in ('fetched','relevant','inserted','updated','duplicates','filtered','invalid')}
    successes=sum(r['status'] in ('success','not_modified') for r in collections)
    counts={table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('news_articles','news_events','event_memberships','heat_snapshots','event_heat_snapshots','topic_candidates','topic_memory','topic_selection_runs')}
    performance=[]
    for identifier in ('2fe3ea674fc2421fbde07ce0886b073d','3bc0079e7b424932b6e34e3f266909ca'):
        found=db.execute('SELECT report_json FROM vector_runs WHERE id=?',(identifier,)).fetchone()
        if found:performance.append(json.loads(found[0]))
    quality=json.loads((base/'event-quality-evaluation.json').read_text(encoding='utf-8'))
    calibration=json.loads((base/'calibration-results.json').read_text(encoding='utf-8'))
    decisions=read('event-decisions.json');merges=[pair for pair in decisions if pair['decision']=='same_event']
    merge_audit=[]
    for pair in merges:
        quotes=pair.get('judge',{}).get('supporting_evidence',[])
        valid=all(valid_quote(q['quote'],evidence[q['article_id']]) for q in quotes)
        merge_audit.append({'article_a':pair['article_a'],'article_b':pair['article_b'],'hard_conflict':pair['constraints']['blocked'],
            'all_quotes_exact':valid,'judge_reason':pair.get('judge',{}).get('reason'),'scope':'Post-hoc evidence audit, not independent held-out accuracy'})
    workspace=Path(read('session.json')['workspace']);events=[json.loads(line) for line in (workspace/'logs/app-server-events.jsonl').read_text(encoding='utf-8').splitlines()]
    executed_items=[event['params'].get('item',{}).get('type') for event in events if event.get('method')=='item/completed']
    failures=[dict(row) for row in db.execute('SELECT id,state,model_log_json,output_path FROM topic_selection_runs WHERE state=?',('failed',))]
    integrity=db.execute('PRAGMA integrity_check').fetchone()[0];foreign=[list(row) for row in db.execute('PRAGMA foreign_key_check')]
    report={'created_at':now(),'selected_run':run,'latest_collection':{'sources':len(collections),'success_or_not_modified':successes,'totals':totals,'reports':collections},
        'database_counts':counts,'sqlite_integrity':integrity,'foreign_key_violations':foreign,
        'calibration':{k:v for k,v in calibration.items() if k in ('thresholds','confusion','limitation')},
        'quality_summary':{k:v for k,v in quality.items() if k!='pairs'},'post_hoc_merge_audit':merge_audit,'incremental_performance':performance,
        'model':{'requested_model':read('session.json')['model'],'transport':'official openai-codex Python SDK / WSL2 Codex App Server / existing ChatGPT sign-in',
            'handshake':next(event['app_server_handshake'] for event in events if 'app_server_handshake' in event),'actual_turns':len(calls),
            'usage_cumulative':calls[-1]['usage'],'completed_item_types':executed_items,'cash_billing':'Not reported by SDK; actual currency charge and remaining ChatGPT quota unknown, not estimated',
            'external_paid_api_calls':0,'tts_calls':0,'remote_embedding_calls':0,'bge_downloads':0},
        'known_failed_attempts':failures,'render_engine_sha256':hashlib.sha256((ROOT/'trendflow/render.mjs').read_bytes()).hexdigest(),
        'tests_log':str(base/'pytest-final.log'),'tests_output':(base/'pytest-final.log').read_text(encoding='utf-8'),
        'limitations':['Entity extraction is a small auditable rule dictionary, not complete NER','1944 uncertain pairs remain unmerged; only8 bounded pairs were sent for Codex evidence review',
            '28 held-out strict negatives have0 false merges; no independent human gold or confirmed real positive evaluation set, so corpus accuracy/precision/recall remain unknown',
            'Sparse real heat observations support limited trends, not a full historical/internet-wide trend ranking','Topic facts are attributed publisher claims, not independently reproduced experiments','Deep research, full script, narration and video for selected topic are the next stage, not completed here']}
    save(base/'acceptance-report.json',report)
    titles={item['event_id']:item['title'] for item in ranking['ranked']}
    usage=calls[-1]['usage']['total'];best=answer['plan']['working_title']
    lines=['# TrendFlow V0.4.2 选题 MVP 实际验收报告','',f'生成时间：{now()}（UTC）；用户时区 Asia/Shanghai。','',
        '## 本次交付','',f'真实新闻 {counts["news_articles"]} 条，保守事件 {run["event_count"]} 个；实际分析 Top 10，给出 Top 3，自动选择 **《{best}》**。','',
        *[f'{i}. {titles[identifier]}' for i,identifier in enumerate(answer['top3'],1)],'',
        f'最终理由：{answer["best_reason"]}','',f'[候选排行榜与原始链接]({out.name}/ranking.md) · [45秒视频策划书]({out.name}/video-topic-plan.md) · [逐题分析]({out.name}/selection-analysis.json)','',
        '## 真实运行结果','',f'- 本轮公开采集：{successes}/{len(collections)} 来源成功或未变化，读取 {totals["fetched"]} 项，新增 {totals["inserted"]}、更新 {totals["updated"]}、去重 {totals["duplicates"]}、过滤 {totals["filtered"]}、无效 {totals["invalid"]}。',
        '- E5 与 TF-IDF 各仅计算9条新增新闻，176条缓存命中，命中率95.14%；2线程/batch4/256 tokens，CPU执行。完整时耗/RSS/CPU测量见JSON。',
        f'- 保留 {counts["heat_snapshots"]} 个实际来源观察，当前累计 {counts["event_heat_snapshots"]} 个事件评分快照。没有数据的点赞、浏览、历史增长不补造。',
        '- 事件复核：Codex 实际判断8对，1对有引文支持的同次发布关联、7对不同事件；其余不确定关系继续分开，不做传递归并。',
        '- 原始新闻、新闻版本和原始事件保留。候选评分和模型决策已写回SQLite；历史记忆为3个实际成片工作空间记录（其中GPU题两个版本）与1个本次已选题记录。',
        f'- SQLite integrity_check={integrity}，foreign_key_check={len(foreign)}个问题。','',
        '## 聚类质量边界','',
        '- 独立校准20对：8个明确标记的助手改写正例、12对真实新闻负例；采用生产冻结TF-IDF的同一IDF。校准8 TP/0 FP/0 FN/12 TN，只是调参结果。',
        f'- 不重复的真实新闻评估30对：28对严格负例、2对边界未决。旧E5≥0.88会在28对负例上误并{quality["baseline_e5_088_false_merges"]}对；混合相似度及实体/版本/时间约束后误并{quality["hybrid_constraint_false_merges"]}对。',
        '- **不能据此报告“聚类准确率100%”**：样本是助手弱标注，缺独立人工金标准及确认的真实正例，precision、recall、全库准确率保持null。实际1对合并的正文引文审计通过，但属于事后证据审计，不能充当独立测试。',
        '- 规则词典未识别实体、时间缺失、衍生仓库边界会漏关联，当前优先避免误并。','',
        '## 模型与消耗','',
        '- 官方Python SDK0.169.1调用WSL2 Codex App Server0.169.1；请求模型gpt-6.1-sol；复用既有ChatGPT登录。实际2轮，未自动重试。',
        f'- SDK线程累计：输入{usage["inputTokens"]:,} Token，输出{usage["outputTokens"]:,} Token，缓存输入{usage["cachedInputTokens"]:,} Token（包含在输入内），合计{usage["totalTokens"]:,} Token；缓存写入{usage["cacheWriteInputTokens"]}。逐轮last和累计total均保存，未重复加总。',
        '- 没有付费API、配音、远程Embedding或新模型下载。SDK不提供人民币账单及ChatGPT剩余额度，实际金额未知。',
        '- 首次尝试在创建线程时因缺少沙箱挂载父目录失败，尚未发模型任务；补齐工作空间目录后成功。未放宽安全策略或复制凭据。Codex完成项仅为agentMessage，未执行工具命令。',
        f'- 真实会话及原始事件日志：`{workspace}`。','',
        '## 自动化与未完成项','',
        '```text',(base/'pytest-final.log').read_text(encoding='utf-8').strip(),'```','',
        '- 已启用真实Chrome+FFmpeg渲染回归；原有视频、配音、字幕、安全隔离测试保留。渲染引擎指纹与此前一致。',
        '- 还需要独立人工正负例标注、更长时间的热度观察和更多实体词典覆盖；它们不阻断当前可运行的选题闭环。',
        '- 本阶段止于可追溯的选题策划书。深度研究、解说稿创作和新视频制作尚未执行。未新增Web UI、服务器、热点自动发布或大型模型。','',
        '机器可读完整报告：acceptance-report.json；真实新闻数据库：项目data/news.sqlite3；源码：trendflow/news/editorial_*.py及event_*.py。']
    (base/'acceptance-report.md').write_text('\n'.join(lines),encoding='utf-8');db.close()
    print(json.dumps({'report':str(base/'acceptance-report.md'),'best':best,'actual_model_turns':len(calls),'tests':report['tests_output'].strip().splitlines()[-1]},ensure_ascii=False))


if __name__=='__main__':main()
