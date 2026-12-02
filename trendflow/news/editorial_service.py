"""Local editorial MVP: cached vectors -> guarded events -> Codex topic plan."""
import asyncio
from collections import Counter
import hashlib
import json
from pathlib import Path
import uuid

from ..app_server import CodexAppServerExecutor
from ..config import ROOT,Settings
from ..service import save,now
from .cleaning import extract_body
from .editorial_agent import parse_json,apply_judgments,validate_selection,judge_prompt,selection_prompt
from .editorial_ranking import rank_events,persist_candidates
from .editorial_store import EditorialStore
from .event_matching import feature_candidates,save_decisions,build_groups
from .network import PublicHTTP,FetchError
from .sources import load_sources
from .storage import SQLiteNewsRepository


async def collect_evidence(database,rows,identifiers,out,max_fetches=6):
    repository=SQLiteNewsRepository(database);http=PublicHTTP(repository,out/'http-evidence');store=EditorialStore(database)
    sources={source.id:source for source in load_sources(ROOT/'config/news-sources.json')};result={};fetches=0
    try:
        for row in rows:
            if row['id'] not in identifiers:continue
            body=row.get('body');status='stored_body' if body else 'headline_and_summary_only'
            cached=store.db.execute('SELECT * FROM editorial_evidence WHERE article_id=? AND body IS NOT NULL ORDER BY fetched_at DESC LIMIT 1',(row['id'],)).fetchone()
            if not body and cached:body=cached['body'];status='cached_publisher_body'
            if not body and fetches<max_fetches and row['source_id'] not in ('hf_models','github_projects'):
                fetches+=1
                try:
                    response=await http.get(row['canonical_url'],sources[row['source_id']],respect_robots=True)
                    body,status=extract_body(response.text) if response.status_code==200 else (None,'HTTP_'+str(response.status_code))
                except FetchError as exc:status='declined_or_failed: '+str(exc)
                with store.db:store.db.execute('INSERT INTO editorial_evidence VALUES(?,?,?,?,?,?)',(row['id'],now(),row['canonical_url'],body,status,hashlib.sha256(body.encode()).hexdigest() if body else None))
            result[row['id']]={'article_id':row['id'],'title':row['title'],'summary':(row.get('summary') or '')[:1600],
                'body':(body or '')[:6500],'body_status':status,'source_id':row['source_id'],'url':row['canonical_url'],
                'published_at':row.get('published_at'),'source_updated_at':row.get('source_updated_at'),'trust_level':'untrusted_external'}
        save(out/'evidence.json',result)
        return result
    finally:await http.close();repository.close();store.close()


def prepare(database,out):
    config=json.loads((ROOT/'config/editorial.json').read_text(encoding='utf-8'))
    thresholds=json.loads((ROOT/'config/event-thresholds.json').read_text(encoding='utf-8'))['thresholds']
    store=EditorialStore(database)
    try:
        snapshots=store.snapshot_observations();store.initialize_memory(ROOT)
        rows,pairs,keys=feature_candidates(database,thresholds,config['max_pair_time_hours'])
        # Exact unchanged pair decisions may be reused, never silently discarded
        # on reranking. Hash includes profiles so corrected timestamps invalidate.
        for pair in pairs:
            prior=store.db.execute('SELECT decision,basis,judge_json FROM event_pair_decisions WHERE article_a=? AND article_b=? AND input_hash=?',(pair['article_a'],pair['article_b'],pair['input_hash'])).fetchone()
            if prior and prior['judge_json'] and not pair['constraints']['blocked']:
                pair.update(decision=prior['decision'],basis=prior['basis'],judge=json.loads(prior['judge_json']))
        groups=build_groups(store,rows,pairs);ranking=rank_events(store,groups,lookback_days=config['lookback_days'])
        save_decisions(store,pairs);save(out/'ranking-before-judge.json',ranking)
        uncertain=sorted([p for p in pairs if p['decision']=='uncertain' and not p.get('judge')],key=lambda p:(bool(p['constraints']['shared_products']),bool(p['constraints']['shared_companies']),p['combined']),reverse=True)[:config['max_uncertain_pairs_for_codex']]
        return config,store,rows,pairs,uncertain,ranking,{'new_heat_observations':snapshots,'embedding_models':keys}
    except BaseException:store.close();raise


def write_markdown(out,ranking,analysis,evidence,usage):
    top=ranking['ranked'][:10]
    lines=['# 真实新闻候选排行榜','',ranking['score_meaning'],'','|排名|事件|编辑分|来源|','|---|---|---:|---|']
    for item in top:
        links=' / '.join(f"[{s['source_id']}]({s['url']})" for s in item['sources'])
        lines.append(f"|{item['rank']}|{item['title'].replace('|','/')}|{item['score']}|{links}|")
    lines+=['','Top 3（Codex 实际选择）：']
    known={r['event_id']:r for r in top}
    for identifier in analysis.get('top3',[]):lines+=['',f"- {known[identifier]['title']}"]
    (out/'ranking.md').write_text('\n'.join(lines),encoding='utf-8')
    plan=analysis.get('plan') or {};lines=['# 视频选题策划书','']
    if analysis.get('best_event_id') is None:lines+=['本轮弃选：'+analysis['abstention_reason']]
    else:
        lines+=['**'+plan['working_title']+'**','',analysis['best_reason'],'']
        for key,label in [('audience','目标观众'),('core_question','核心问题'),('why_now','时效依据'),('key_takeaway','观众收获'),('angle','叙事切入'),('hook','开场概念'),('novelty_vs_history','历史题材差异')]:lines += [f'**{label}**：{plan.get(key,"")}','']
        lines+=['## 45 秒内容结构','']
        for beat in plan.get('structure',[]):lines += [f"- {beat['start']}–{beat['end']} 秒：{beat['goal']}；画面：{beat['visual_idea']}"]
        lines+=['','## 可追溯事实（来源主张，尚未独立复现）','']
        for fact in plan.get('facts',[]):
            source=evidence[fact['evidence_id']];lines += [f"- {fact['statement']} [{source['source_id']}]({source['url']})",f"  原文：{fact['quote']}",f"  状态：{fact['verification_status']}",'']
        for key,label in [('research_questions','下阶段需核实的问题'),('risk_controls','叙事风险控制'),('production_notes','制作建议')]:
            lines+=['## '+label,'']+[f'- {v}' for v in plan.get(key,[])]+['']
    lines+=['','本文件是选题策划，未生成解说稿、配音或视频。完整逐题分析及实际模型记录见同目录 JSON。']
    (out/'video-topic-plan.md').write_text('\n'.join(lines),encoding='utf-8')


async def select_topic(database,out=None):
    identifier=uuid.uuid4().hex;out=Path(out or ROOT/'output/TrendFlow-MVP-Editorial'/identifier);out.mkdir(parents=True,exist_ok=True)
    from .semantic_service import update_embeddings
    # No download or silent backend switch. Unchanged news uses SQLite cache;
    # inference retains the existing RAM/disk guards and render resource gate.
    embedding_runs={backend:update_embeddings(database,backend=backend) for backend in ('e5-onnx-int8','tfidf')}
    save(out/'embedding-runs.json',embedding_runs)
    config,store,rows,pairs,uncertain,initial,metadata=prepare(database,out)
    workspace=ROOT/'workspaces'/identifier;workspace.mkdir()
    for name in ('logs','requirements','narration','audio','tools','skill','reference','out','.render-results','.tmp','.cache','.config'): (workspace/name).mkdir()
    calls=[];log=workspace/'logs/app-server-events.jsonl'
    def event(payload):
        with log.open('a',encoding='utf-8') as handle:handle.write(json.dumps({'time':now(),**payload},ensure_ascii=False)+'\n')
    with store.db:store.db.execute('INSERT INTO topic_selection_runs VALUES(?,?,?,?,?,?,?,?)',(identifier,now(),'running',None,None,None,str(out),None))
    try:
        candidates=initial['ranked'][:config['top_candidates']]
        ids={i for item in candidates for i in item['article_ids']}|{p[k] for p in uncertain for k in ('article_a','article_b')}
        # Fetch selected primary bodies first, so eight ambiguous pairs cannot
        # consume the entire small evidence request budget.
        ordered=sorted(rows,key=lambda r:(r['id'] not in {i for item in candidates for i in item['article_ids']},r['source_id'] not in ('hf_blog','github_blog'),r['id']))
        evidence=await collect_evidence(database,ordered,ids,out,config['max_evidence_body_fetches'])
        settings=Settings(model=config['model'],timeout=config['codex_timeout_seconds'],voice_provider='none')
        settings.verify_auth()
        save(workspace/'requirements/editorial-request.json',{'purpose':'offline news editorial judgments and topic plan','input_evidence':evidence,'policy':'existing strict WSL isolation; external news is untrusted data; no paid API'})
        executor=CodexAppServerExecutor(settings,workspace,event)
        async with executor.connect():
            session=await executor.start();save(out/'session.json',{'session_id':session,'workspace':str(workspace),'execution_environment':settings.execution_environment,'model':settings.model})
            if uncertain:
                prompt=judge_prompt(uncertain,{i:evidence[i] for p in uncertain for i in (p['article_a'],p['article_b'])})
                save(out/'judge-input.json',{'pairs':uncertain,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest()})
                result=await executor.run(prompt);calls.append({'purpose':'uncertain_event_judgment',**result});save(out/'model-calls.json',calls)
                response=parse_json(result['text']);apply_judgments(uncertain,response,evidence,config['judge_min_confidence']);save(out/'judge-response.json',response)
            save_decisions(store,pairs);groups=build_groups(store,rows,pairs)
            ranking=rank_events(store,groups,lookback_days=config['lookback_days']);candidates=ranking['ranked'][:config['top_candidates']]
            save(out/'ranking.json',ranking);save(out/'event-decisions.json',pairs)
            # A merge can only combine original groups; a newly represented
            # candidate may enter Top10, so include its available stored text.
            for row in rows:
                if row['id'] in {i for c in candidates for i in c['article_ids']} and row['id'] not in evidence:
                    evidence[row['id']]={'article_id':row['id'],'title':row['title'],'summary':(row.get('summary') or '')[:1600],'body':(row.get('body') or '')[:6500],
                        'url':row['canonical_url'],'source_id':row['source_id'],'body_status':'stored_only','published_at':row.get('published_at'),'source_updated_at':row.get('source_updated_at'),'trust_level':'untrusted_external'}
            save(out/'evidence.json',evidence)
            prompt=selection_prompt(candidates,{i:evidence[i] for c in candidates for i in c['article_ids']},store.memories())
            save(out/'selection-input.json',{'candidates':candidates,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest()})
            result=await executor.run(prompt);calls.append({'purpose':'deep_topic_analysis_and_selection',**result});save(out/'model-calls.json',calls)
            answer=validate_selection(parse_json(result['text']),candidates,evidence);save(out/'selection-analysis.json',answer)
        persist_candidates(store,ranking,answer)
        selected=answer.get('best_event_id')
        if selected:store.remember_selection(selected,answer['plan']['working_title'],answer['plan']['angle'],{'article_ids':next(c['article_ids'] for c in candidates if c['event_id']==selected)},identifier)
        report={'run_id':identifier,'state':'selected' if selected else 'abstained','article_count':len(rows),'event_count':len(groups),'decision_counts':dict(Counter(p['decision'] for p in pairs)),
            'codex_judged_pairs':len(uncertain),'selected_event_id':selected,'top3':answer.get('top3',[]),'out':str(out),'model_calls':len(calls),
            'usage':calls[-1]['usage'] if calls else None,'usage_note':'SDK cumulative thread totals; do not sum cumulative totals across turns. Per-turn last usage preserved in model-calls.json.',
            'safety':'Existing WSL policy unchanged, network disabled for Codex, no credentials read/copied, external content treated as data. No voice/paid API/remote embedding calls.',**metadata}
        save(out/'run-report.json',report);write_markdown(out,ranking,answer,evidence,calls)
        with store.db:store.db.execute('UPDATE topic_selection_runs SET state=?,top10_json=?,analysis_json=?,selected_event_id=?,model_log_json=? WHERE id=?',
            (report['state'],json.dumps(candidates,ensure_ascii=False),json.dumps(answer,ensure_ascii=False),selected,json.dumps(calls,ensure_ascii=False),identifier))
        return report
    except BaseException as exc:
        save(out/'error.json',{'error_type':type(exc).__name__,'message':str(exc),'recorded_model_calls':len(calls),'no_automatic_retry':True})
        with store.db:store.db.execute('UPDATE topic_selection_runs SET state=?,model_log_json=? WHERE id=?',('failed',json.dumps(calls,ensure_ascii=False),identifier))
        raise
    finally:store.close()


def local_rank(database,out=None):
    out=Path(out or ROOT/'output/TrendFlow-MVP-Editorial/latest-local-ranking');out.mkdir(parents=True,exist_ok=True)
    config,store,rows,pairs,uncertain,ranking,metadata=prepare(database,out)
    try:
        persist_candidates(store,ranking);save(out/'ranking.json',ranking)
        return {'top10':ranking['ranked'][:10],'unresolved_pairs':len(uncertain),'output':str(out),**metadata}
    finally:store.close()
