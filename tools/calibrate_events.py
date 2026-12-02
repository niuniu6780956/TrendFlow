"""Independent paraphrase calibration; untouched real-article event sanity set.

Derived paraphrases are explicitly fixtures in a separate database, never news.
No model download or remote embeddings; reuse the installed E5 CPU engine.
"""
import hashlib
import json
from pathlib import Path
import sqlite3

from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.news.models import SourceConfig,ArticleData,Category
from trendflow.news.storage import SQLiteNewsRepository
from trendflow.news.vector_store import VectorStore
from trendflow.news.semantic_service import update_embeddings
from trendflow.news.semantic_config import load_semantic_settings

OUT=ROOT/'output/TrendFlow-MVP-Editorial'
POSITIVE=[
 ('f0889b7e71fa4986931aa470118310dd','KDE发布Plasma 6.8.4，修复HDR、图形和电源管理问题'),
 ('586e661a0a9b4204b0fe90757e075204','华为发布HarmonyOS开发者套件26.0.1 Release，支持外设VoIP通话控制'),
 ('df588ebcd3504b34b96541d935ab8a76','Agent instruction files are growing exponentially'),
 ('e2f9d90e50d64afdaf92c5436cd1d518','The Agent Host Protocol supports sessions continuing across devices'),
 ('b614052cc49442b6992d967b0f674fac','An open-weight self-hosted agent refactors Lean proofs under a time budget'),
 ('b91313e670004108b6dec6eafb1e9d5c','MExAS evaluates exhaustive agentic search'),
 ('0614520abcc9487da9bcc0b65d888d5b','Looped Transformers: their architecture, inference and training'),
 ('e61c20dbb18c4082a6619d803a82a4b7','FormalGen uses agents to formalize and verify physical mechanisms for compositional design')]
NEGATIVE=[
 ('b614052cc49442b6992d967b0f674fac','b91313e670004108b6dec6eafb1e9d5c'),
 ('0614520abcc9487da9bcc0b65d888d5b','37def785ecf34664a0549a61d2cfcd9b'),
 ('e2f9d90e50d64afdaf92c5436cd1d518','df588ebcd3504b34b96541d935ab8a76'),
 ('586e661a0a9b4204b0fe90757e075204','f0889b7e71fa4986931aa470118310dd'),
 ('db734b5087554e1cabd5aedcea816534','c5c845f82c884abc9db63464e611aba2'),
 ('c5c845f82c884abc9db63464e611aba2','a4f8b13e40dc42bfbd47d4c3d06d0062'),
 ('db734b5087554e1cabd5aedcea816534','eb2c75fc029048f9b4c824271b467cd1'),
 ('f0889b7e71fa4986931aa470118310dd','820d00d1606249188e1cec0d154d1633'),
 ('e61c20dbb18c4082a6619d803a82a4b7','9d33f6480afb40f1a568d39468e45c97'),
 ('836492c787a649bbb710002e810ab354','4aa40de57c4c49a3b422640be0a9cecd'),
 ('a1b0063a82aa4157846cf9385e06c8d9','286e88109e7748d9b3845948416e92fe'),
 ('76e4be68461742468082a08d84f44165','3e51b29034254e3992ff59600671141f')]


def main():
    OUT.mkdir(parents=True,exist_ok=True);database=OUT/'calibration-fixtures.sqlite3'
    c=sqlite3.connect(ROOT/'data/news.sqlite3');c.row_factory=sqlite3.Row
    real={row['id']:dict(row) for row in c.execute('SELECT * FROM news_articles')};c.close()
    fixture=SQLiteNewsRepository(database)
    source=SourceConfig(id='calibration_fixture',name='Derived labeled fixture, never collected news',kind='rss',url='https://fixture.invalid/feed',documentation_url='https://fixture.invalid/',access_note='Explicitly derived calibration examples; never included in real news or topic ranking')
    fixture.sync_sources([source]);run=fixture.start_run(source.id,'local_calibration_fixture');pairs=[]
    def add(text,key,origin):
        url='https://fixture.invalid/'+key
        fixture.upsert_article(ArticleData(source_id=source.id,title=text,url=url,source_item_url=url,summary=None,categories=[Category.LLM],metadata={'fixture':True,'derived_from_real_article':origin}),run)
        return fixture.find_url(url)['id']
    for i,(identifier,paraphrase) in enumerate(POSITIVE):
        a=add(real[identifier]['title'],f'p{i}-original',identifier);b=add(paraphrase,f'p{i}-paraphrase',identifier)
        pairs.append({'a':a,'b':b,'same_event':1,'kind':'assistant-derived faithful headline paraphrase; not independently reported news','origin_a':identifier,'origin_b':identifier})
    for i,(a,b) in enumerate(NEGATIVE):
        x=add(real[a]['title'],f'n{i}-a',a);y=add(real[b]['title'],f'n{i}-b',b)
        pairs.append({'a':x,'b':y,'same_event':0,'kind':'distinct real headlines, assistant labeled','origin_a':a,'origin_b':b})
    fixture.close()
    # Keep the exact production IDF basis; otherwise lexical thresholds would
    # be calibrated in a different vector space from the actual news cache.
    production=sqlite3.connect(ROOT/'data/news.sqlite3')
    state=production.execute('SELECT * FROM tfidf_models').fetchall();production.close()
    local=sqlite3.connect(database)
    with local:
        local.execute('DELETE FROM tfidf_models')
        local.executemany('INSERT INTO tfidf_models VALUES(?,?,?)',state)
    local.close()
    labels_path=OUT/'calibration-labels.json';save(labels_path,{'frozen_before_scoring':True,'created_at':now(),'pairs':pairs,'scope':'Independent from previous30 pair evaluation.8 derived paraphrase positives plus12 distinct-real-news negatives. Synthetic examples clearly separated from production.'})
    reports={backend:update_embeddings(database,backend=backend,settings=load_semantic_settings()) for backend in ('e5-onnx-int8','tfidf')}
    import numpy as np
    store=VectorStore(database);rows=store.articles();indexes={row['id']:i for i,row in enumerate(rows)}
    try:
        vectors={backend:store.vectors(report['model_key'],rows) for backend,report in reports.items()}
        scored=[dict(pair,e5=float(vectors['e5-onnx-int8'][indexes[pair['a']]]@vectors['e5-onnx-int8'][indexes[pair['b']]]),
            tfidf=float(vectors['tfidf'][indexes[pair['a']]]@vectors['tfidf'][indexes[pair['b']]])) for pair in pairs]
    finally:store.close()
    options=[]
    for e5_min in (.88,.90,.92,.94,.96,.98):
        for tfidf_min in (.05,.10,.15,.20,.25,.35,.45):
            for combined_min in (.68,.72,.76,.80,.84,.88,.92):
                tp=fp=fn=tn=0
                for pair in scored:
                    predicted=pair['e5']>=e5_min and pair['tfidf']>=tfidf_min and .7*pair['e5']+.3*pair['tfidf']>=combined_min
                    if predicted and pair['same_event']:tp+=1
                    elif predicted:fp+=1
                    elif pair['same_event']:fn+=1
                    else:tn+=1
                options.append((fp,-tp,fn,-combined_min,-e5_min,-tfidf_min,{'e5_min':e5_min,'tfidf_min':tfidf_min,'combined_min':combined_min,'weight_e5':.7,'uncertain_e5_min':.82,'uncertain_combined_min':.60}, {'tp':tp,'fp':fp,'fn':fn,'tn':tn}))
    chosen=min(options,key=lambda row:row[:6]);thresholds=chosen[6]
    save(ROOT/'config/event-thresholds.json',{'thresholds':thresholds,'method':'minimize false-positive count first, then maximize true positives on separate calibration set; entity/time guards applied afterwards',
        'calibration_label_sha256':hashlib.sha256(labels_path.read_bytes()).hexdigest(),'calibration_confusion':chosen[7],'labels_are_weak':True,'not_corpus_accuracy':True})
    save(OUT/'calibration-results.json',{'thresholds':thresholds,'confusion':chosen[7],'pair_scores':scored,'inference_runs':reports,
        'limitation':'Calibration includes derived paraphrases; cannot be claimed as independent human gold or real-news clustering accuracy. Frozen real-article evaluation is separate.'})
    print(json.dumps({'thresholds':thresholds,'confusion':chosen[7],'pairs':len(scored)},ensure_ascii=False))


if __name__=='__main__':main()
