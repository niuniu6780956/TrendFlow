"""Precision-first E5 + TF-IDF candidates with non-overridable constraints."""
import hashlib
import json
from pathlib import Path

from .event_profiles import constraints
from .vector_store import VectorStore,input_hash
from .models import utcnow


DEFAULTS={'e5_min':.93,'tfidf_min':.12,'combined_min':.80,'weight_e5':.7,'uncertain_e5_min':.82,'uncertain_combined_min':.60}


def decide(a,b,e5,tfidf,thresholds=None,max_hours=72):
    t=thresholds or DEFAULTS;guard=constraints(a,b,max_hours)
    combined=t['weight_e5']*e5+(1-t['weight_e5'])*tfidf
    if guard['blocked']:decision='different_event';reason='hard_constraint'
    elif e5>=t['e5_min'] and tfidf>=t['tfidf_min'] and combined>=t['combined_min'] and guard['automatic_anchor']:
        decision='same_event';reason='hybrid_with_product_version_time_anchor'
    elif e5>=t.get('uncertain_e5_min',.82) and combined>=t.get('uncertain_combined_min',.60):decision='uncertain';reason='requires_evidence_judge'
    else:decision='unlinked';reason='insufficient_hybrid_similarity_or_anchor'
    return {'article_a':a['id'],'article_b':b['id'],'e5':float(e5),'tfidf':float(tfidf),'combined':float(combined),
        'constraints':guard,'decision':decision,'basis':reason}


def feature_candidates(database,thresholds=None,max_hours=72):
    import numpy as np
    store=VectorStore(database)
    try:
        rows=store.articles()
        if len(rows)>2000:raise ValueError('MVP event matching supports up to2000 explicit articles; do not build unbounded distance matrices')
        keys={row['backend']:row['model_key'] for row in store.db.execute('SELECT model_key,backend FROM vector_models ORDER BY created_at')}
        if not {'e5-onnx-int8','tfidf'}<=keys.keys():raise ValueError('Populate both frozen E5 and TF-IDF caches first')
        e5=store.vectors(keys['e5-onnx-int8'],rows);tfidf=store.vectors(keys['tfidf'],rows)
        results=[]
        for index,a in enumerate(rows):
            semantic=np.einsum('ij,j->i',e5[:index],e5[index],optimize=False);lexical=np.einsum('ij,j->i',tfidf[:index],tfidf[index],optimize=False)
            for j in range(index):
                if semantic[j]<.75 and lexical[j]<.2:continue
                b=rows[j];result=decide(b,a,float(semantic[j]),float(lexical[j]),thresholds,max_hours)
                result['input_hash']=hashlib.sha256((input_hash(a)+input_hash(b)+json.dumps(thresholds or DEFAULTS,sort_keys=True)+json.dumps(result['constraints'],sort_keys=True)).encode()).hexdigest()
                results.append(result)
        return rows,results,keys
    finally:store.close()


def save_decisions(editorial,results):
    with editorial.db:
        for result in results:
            identity=hashlib.sha256((result['article_a']+result['article_b']+result['input_hash']).encode()).hexdigest()
            editorial.db.execute('''INSERT INTO event_pair_decisions VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(article_a,article_b,input_hash) DO UPDATE SET decision=excluded.decision,basis=excluded.basis,judge_json=excluded.judge_json''',
                (identity,result['article_a'],result['article_b'],result['input_hash'],result['e5'],result['tfidf'],result['combined'],json.dumps(result['constraints']),
                 result['decision'],result['basis'],json.dumps(result.get('judge'),ensure_ascii=False) if result.get('judge') else None,utcnow().isoformat()))


def build_groups(editorial,rows,results):
    """Complete-link agreement prevents a judge's A-B/B-C transitive overmerge."""
    mapping={frozenset((row['article_a'],row['article_b'])):row for row in results};groups=[]
    for row in sorted(rows,key=lambda value:value['id']):
        target=None
        for group in groups:
            if all(mapping.get(frozenset((row['id'],other['id'])),{}).get('decision')=='same_event' for other in group):target=group;break
        if target is None:groups.append([row])
        else:target.append(row)
    with editorial.db:
        editorial.db.execute('DELETE FROM event_memberships')
        for group in groups:
            identifier=group[0]['id'];event=editorial.db.execute('SELECT id FROM news_events WHERE representative_article_id=?',(identifier,)).fetchone()
            if not event:raise ValueError('Missing immutable source event')
            for row in group:editorial.db.execute('INSERT INTO event_memberships VALUES(?,?,?)',(row['id'],event['id'],utcnow().isoformat()))
    return groups
