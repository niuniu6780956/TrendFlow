"""Transparent editorial interest scores, not fabricated audience measurements."""
from datetime import timedelta
import json
import math
import re
import hashlib
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from .cleaning import parse_date
from .models import utcnow


def metric_trend(observations):
    observations=sorted(observations,key=lambda row:row['observed_at'])
    if len(observations)<2:return {'status':'insufficient_history','deltas':{},'hours':None}
    a,b=observations[0],observations[-1]
    hours=(parse_date(b['observed_at'])-parse_date(a['observed_at'])).total_seconds()/3600
    old,new=json.loads(a['metrics_json']),json.loads(b['metrics_json'])
    deltas={key:new[key]-old[key] for key in old.keys()&new.keys() if isinstance(old[key],(int,float)) and isinstance(new[key],(int,float))}
    return {'status':'observed_change' if deltas and hours>0 else 'no_comparable_metrics','deltas':deltas,'hours':hours if hours>0 else None}


def duplicate_memory(title,event_id,memories,clock):
    normalized=re.sub(r'\W','',title.casefold())
    matches=[]
    for memory in memories:
        when=parse_date(memory['created_at'])
        if not when or clock-when>timedelta(days=30):continue
        other=re.sub(r'\W','',memory['title'].casefold())
        ratio=SequenceMatcher(None,normalized,other).ratio()
        if event_id==memory.get('event_id') or ratio>=.8:matches.append({'id':memory['id'],'status':memory['status'],'similarity':round(ratio,3)})
    return matches


def rank_events(store,groups,*,lookback_days=14,clock=None):
    clock=clock or utcnow();memories=store.memories();ranked=[];excluded=[]
    for group in groups:
        representative=next((row for row in group if row['source_id'] in ('hf_blog','github_blog','arxiv')),group[0])
        row=representative;title=row['title'];source=row['source_id']
        event_id=store.db.execute('SELECT event_id FROM event_memberships WHERE article_id=?',(row['id'],)).fetchone()['event_id']
        times=[parse_date(r.get('published_at') or r.get('source_updated_at')) for r in group];times=[t for t in times if t]
        latest=max(times) if times else None
        age=max(0,(clock-latest).total_seconds()/86400) if latest else None
        technical=bool(re.search(r'\bAI\b|\bLLM\b|agent|模型|智能体|推理|训练|GPU|CPU|chip|芯片|算力|开源|编程|代码|transformer|inference|neural|language model|copilot',title,re.I))
        primary=source in ('hf_blog','github_blog','arxiv','github_projects','hf_models')
        if (age is not None and age>lookback_days) or not (technical or primary):
            excluded.append({'event_id':event_id,'title':title,'reason':'outside_time_window' if age is not None and age>lookback_days else 'outside_AI_technology_focus'});continue
        observations=[];trends=[]
        for member in group:
            samples=[dict(r) for r in store.db.execute('SELECT * FROM heat_snapshots WHERE article_id=? ORDER BY observed_at',(member['id'],))]
            if samples:observations.append(samples[-1])
            trends.append(dict(article_id=member['id'],**metric_trend(samples)))
        engagement=0
        for observation in observations:
            metrics=json.loads(observation['metrics_json'])
            # Each unlike metric is independently log-scaled and capped. They
            # are never added as if downloads, votes and stars had equal units.
            values=[min(1,math.log1p(max(0,v))/math.log1p(cap)) for key,cap in [('score',500),('comments',200),('stars',50000),('likes',500),('downloads',100000)] if isinstance((v:=metrics.get(key)),(int,float))]
            engagement=max(engagement,max(values,default=0))
        growth=max([min(1,max(0,delta)/max(1,trend['hours'])/10) for trend in trends if trend['hours'] for delta in trend['deltas'].values()]+[0])
        body=any(bool(r.get('body') or r.get('summary')) for r in group)
        domains=sorted({urlsplit(r['canonical_url']).hostname for r in group})
        risks=[]
        if re.search(r'消息称|据传|曝光|有望|暗示|rumou?r|reportedly',title,re.I):risks.append('rumor_or_unconfirmed')
        if source in ('hf_models','github_projects'):risks.append('repository_update_is_not_a_release_date')
        if source=='arxiv':risks.append('preprint_claims_not_independently_reproduced')
        if not body:risks.append('headline_or_metadata_only')
        if not any(t['status']=='observed_change' for t in trends):risks.append('no_measured_growth_history')
        history=duplicate_memory(title,event_id,memories,clock)
        reliability=.9 if primary else .55
        if 'rumor_or_unconfirmed' in risks:reliability*=.4
        explainability=.95 if source in ('hf_blog','github_blog') else .75 if source=='arxiv' else .55
        recency=math.exp(-(age or 0)/7) if latest else .2
        components={'recency':recency,'source_reliability':reliability,'explainability':explainability,
            'evidence_completeness':1.0 if body else .25,'measured_engagement':engagement,'observed_growth':growth,
            'coverage_breadth':min(1,len(domains)/3),'history_penalty':.6 if history else 0}
        weights={'recency':.2,'source_reliability':.22,'explainability':.2,'evidence_completeness':.16,'measured_engagement':.1,'observed_growth':.07,'coverage_breadth':.05}
        score=round(100*max(0,sum(components[k]*v for k,v in weights.items())-components['history_penalty']),3)
        item={'event_id':event_id,'title':title,'score':score,'components':components,'article_ids':[r['id'] for r in group],
            'source_domains':domains,'published_or_updated_at':latest.isoformat() if latest else None,'risks':risks,'trends':trends,'history_matches':history,
            'sources':[{'article_id':r['id'],'source_id':r['source_id'],'title':r['title'],'url':r['canonical_url'],'published_at':r.get('published_at'),'source_updated_at':r.get('source_updated_at')} for r in group]}
        ranked.append(item)
        with store.db:store.db.execute('INSERT INTO event_heat_snapshots VALUES(?,?,?,?)',(event_id,clock.isoformat(),score,json.dumps(components)))
    ranked.sort(key=lambda r:(-r['score'],r['event_id']))
    for index,item in enumerate(ranked,1):item['rank']=index
    return {'created_at':clock.isoformat(),'score_meaning':'Transparent editorial interest score, not verified internet-wide popularity. Missing metrics contribute zero, not estimated traffic.',
        'ranked':ranked,'excluded':excluded}


def persist_candidates(store,ranking,analysis=None):
    """Update the original business candidate table without altering articles."""
    with store.db:
        for item in ranking['ranked']:
            reason=json.dumps({'components':item['components'],'risks':item['risks'],'score_meaning':ranking['score_meaning']},ensure_ascii=False)
            for identifier in item['article_ids']:
                key=hashlib.sha256(('editorial:'+identifier).encode()).hexdigest()
                store.db.execute('''INSERT INTO topic_candidates VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(article_id) DO UPDATE SET event_id=excluded.event_id,score=excluded.score,reason=excluded.reason,
                    status=CASE WHEN topic_candidates.status IN ('selected','recommended') THEN topic_candidates.status ELSE excluded.status END''',
                    (key,item['event_id'],identifier,item['score']/100,reason,'needs_agent_review',ranking['created_at']))
        for item in ranking['excluded']:
            store.db.execute('UPDATE topic_candidates SET status=?,reason=? WHERE event_id=?',('excluded_by_editorial_rules',item['reason'],item['event_id']))
        if analysis:
            for item in analysis['analyses']:
                status='selected' if item['event_id']==analysis.get('best_event_id') else 'recommended' if item['event_id'] in analysis['top3'] else item['decision']
                store.db.execute('UPDATE topic_candidates SET status=?,reason=? WHERE event_id=?',
                    (status,json.dumps({'rule_score_basis':'event_heat_snapshots','codex_analysis':item},ensure_ascii=False),item['event_id']))
