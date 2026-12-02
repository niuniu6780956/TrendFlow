"""Held-out real pairs: strict event identity, not broad topic similarity."""
import json
from pathlib import Path

from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.news.vector_store import VectorStore
from trendflow.news.event_matching import decide

OUT=ROOT/'output/TrendFlow-MVP-Editorial'


def main():
    previous=json.loads((ROOT/'output/TrendFlow-Semantic-V0.4.2/evaluation-labels.json').read_text(encoding='utf-8'))['pairs']
    store=VectorStore(ROOT/'data/news.sqlite3');rows=store.articles();by_id={r['id']:r for r in rows};indexes={r['id']:i for i,r in enumerate(rows)}
    pairs=[]
    for index,pair in enumerate(previous):
        # The two ambiguous release/report boundaries require primary evidence;
        # do not turn uncertainty into a convenient positive or negative gold.
        label=None if index in (0,7) else 0
        a,b=by_id[pair['article_a']],by_id[pair['article_b']]
        if a['title']!=pair['title_a'] or b['title']!=pair['title_b']:raise ValueError('Held-out article changed: manually review frozen label first')
        reason='Related family but separate announcement, optimization or derivative repository' if 1<=index<=8 and label==0 else pair['rationale']
        pairs.append({'article_a':a['id'],'article_b':b['id'],'same_event':label,'rationale':reason,'title_a':a['title'],'title_b':b['title']})
    calibration=json.loads((OUT/'calibration-labels.json').read_text(encoding='utf-8'))['pairs']
    calibration_keys={frozenset((p['origin_a'],p['origin_b'])) for p in calibration}
    assert not any(frozenset((p['article_a'],p['article_b'])) in calibration_keys for p in pairs)
    save(OUT/'event-evaluation-labels.json',{'frozen_before_evaluation':True,'created_at':now(),'pair_disjoint_from_calibration':True,
        'labeler':'Assistant editorial review, not independently verified human gold','scope':'28 strict different-event pairs and2 unresolved real pairs; NO confirmed real same-event positives, so recall cannot be estimated. Calibration paraphrases are not evaluation news.', 'pairs':pairs})
    keys={r['backend']:r['model_key'] for r in store.db.execute('SELECT * FROM vector_models ORDER BY created_at')}
    vectors={k:store.vectors(keys[k],rows) for k in ('e5-onnx-int8','tfidf')};store.close()
    thresholds=json.loads((ROOT/'config/event-thresholds.json').read_text(encoding='utf-8'))['thresholds'];details=[];old_fp=new_fp=0
    for pair in pairs:
        a,b=pair['article_a'],pair['article_b'];e5=float(vectors['e5-onnx-int8'][indexes[a]]@vectors['e5-onnx-int8'][indexes[b]]);tfidf=float(vectors['tfidf'][indexes[a]]@vectors['tfidf'][indexes[b]])
        decision=decide(by_id[a],by_id[b],e5,tfidf,thresholds)
        if pair['same_event']==0:
            old_fp+=e5>=.88;new_fp+=decision['decision']=='same_event'
        details.append({**pair,'e5_baseline_predict_merge':e5>=.88,'hybrid':decision})
    result={'evaluation_pairs':len(pairs),'labeled_negatives':28,'unknown':2,'confirmed_real_positive_pairs':0,
        'baseline_e5_088_false_merges':old_fp,'hybrid_constraint_false_merges':new_fp,'negative_rejection_rate':(28-new_fp)/28,
        'precision':None,'recall':None,'representative_corpus_accuracy':None,'limitations':['Not a random corpus sample','Assistant weak labels, no independent human gold','No confirmed real positive pairs; precision and recall unavailable','Unknown pairs excluded, not counted as correct'], 'pairs':details}
    save(OUT/'event-quality-evaluation.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='pairs'},ensure_ascii=False))


if __name__=='__main__':main()
