"""Benchmark real stored news; isolate any controlled cache-invalidation edits."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3

from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.news.semantic_service import update_embeddings,cluster_cached
from trendflow.news.semantic_config import load_semantic_settings

OUT=ROOT/'output/TrendFlow-Semantic-V0.4.2'

LABELS=[
 ('4db442d44ba84db1a5b3fb9b448909ff','605fbb075494495d86c881f686c7ddac',1,'Anthropic密码学研究及对其结果的评估，相关报道；未确认全部结论相同'),
 ('2c51138e725f4e1bbe3a44ee8951c15f','1c2a369814664226a6969c14cfa68204',1,'小米18标准版即将发布的产品话题'),
 ('79cbb54b206349aca43dd09b4ec3755c','4e1a98fba6b24574b9223e530eaae867',1,'同一Inkling 2 Mini模型与本地推理优化话题'),
 ('79cbb54b206349aca43dd09b4ec3755c','24b664d62f9f41dda2fc974f48d10f45',1,'Inkling 2 Mini及其量化衍生模型话题'),
 ('0cd33bcddc6f4385a7a26902befc57ca','009500018b49446cad4ffceb4f076eaf',1,'Xing4.1原模型及NVFP4衍生版'),
 ('0bd99d5225a34270806f4e57b41c7788','47972ec25cee4f6788d44dedd8e5ec7b',1,'GigaChat4-37B同一模型及GGUF版'),
 ('7808aa9f08d84967966a474da68d83cd','dff1abb336cf42f78ce905218eb52777',1,'Ternary-Bonsai-2.5-27B同一基础模型衍生版'),
 ('c91d2687693f45a7ae3a3f6b87c152ba','2e12bb2824964b4994b6b62426d034d9',1,'Olmicro介绍与其模型仓库'),
 ('24b664d62f9f41dda2fc974f48d10f45','c66c3fb925244658be6e034ace849c96',1,'Inkling 2 Mini不同量化/微调衍生版，主题相关非等价事实'),
 ('76f6090a502e4063922650e3b520e6c4','5b4dbe90a2b7450e841ca3a06961c36c',0,'datasets工具库与生态报告是不同话题'),
 ('7a43ba75b6134036b2dedaf37827af9f','c80e769648f34987b6d749225f15f5c4',0,'同为低内存大模型推理但不同项目/论文'),
 ('d07ddc6680c849e682a4b18e22608bc5','df534b49e5c4472f9a8dbdf333b1de1f',0,'不同模型Raon与KLM，不能因相似名称合并'),
 ('0bd99d5225a34270806f4e57b41c7788','d56234d30f814bffb17f3b22017b51ae',0,'同厂不同GigaChat规模版本，严格话题边界负例'),
 ('4a96ab626618418db7f3862ef683cd09','36a3d7b1e9994118b9049c78e0c93569',0,'百度ERNIE大模型与另一个0.5B视觉模型不同'),
 ('406c5dbac7f747e2b1ce636751ba2e75','a04b088cd6f94b1aa021a23766983e7e',0,'同厂Model Risk Bench与GeoNeMo是不同发布'),
 ('7e081c4e911144328e4c86f85268e385','6486a9303318454ca3e7e0dbf38bedc4',0,'RTX60显卡传闻与RTX Spark整机不同'),
 ('e957d4d2890046869d945375c04a7978','9ccb6786c52544e79be22ffbbdd84908',0,'三星zNAND与海力士PCIe6 SSD不同产品'),
 ('d4018064fe5846c3b7f06b842646b9e3','8e04d9aca6d24b05b6ecc494f024e9f3',0,'DRAM行业营收与单厂端侧存储目标不同'),
 ('e93de7767c6f4b29bd76fe4b2fc9f944','7b232456504c4a86a2b122b0fe16f258',0,'不同车企销量，不是同一事实'),
 ('eacf774f6a20435381d4041696ddd711','e93de7767c6f4b29bd76fe4b2fc9f944',0,'同类销量新闻但厂家与数字不同'),
 ('37804878ffac47369124a5ce1e1b52dd','2c51138e725f4e1bbe3a44ee8951c15f',0,'华为与小米不同手机发布'),
 ('f28c2acd78eb40e889d26e9b099854ed','932d1591ed874229be27b1174e74f1e9',0,'日本智驾召回与英国智能眼镜政策不同'),
 ('fde68d1a6a6d4e93a2b12f8e34cca5e8','e1ce73604d2948699616737b90fc4c13',0,'Linux TCP限流与USB提权不同研究'),
 ('820d00d1606249188e1cec0d154d1633','5ffc59f495aa43198f4e171f8e2acae9',0,'Linux漏洞修复研究与Nvidia驱动项目不同'),
 ('4c0df0cf1593413e94357f10287df138','9e157537aae043b18ec332553f0875d0',0,'LLM泄密与越狱检测不是同一成果'),
 ('c87be623a5a34316ab8b955c16f55545','e2e5b76eb436438bbfc42ab7d5ef8f9a',0,'Copilot代码审查与维护者错误报告议题不同'),
 ('e4c0de6234794d038f53c90e8764c2dc','d7edb82c420c4676aa71b2cc4ee39c48',0,'文档转换模型与HDR转换模型不同任务'),
 ('bc65f75eb692477e9f504a2d3459c19a','25f9f3a8c4bc424ca4bebf65806384fe',0,'儿童AI终端与AI耳机不同产品'),
 ('11b1efaaf7c04e33a04e5b339a658533','04db16d7679844969cfb9ea3f4535c5a',0,'机器人云基础设施与黑客松活动不同'),
 ('a809c77fe5754cd29d946a88c2ebaeee','53996ee52bdd4ecb917eb7c058cf5d23',0,'边缘AI概览与具体NAS产品不同')]


def labels():
    OUT.mkdir(parents=True,exist_ok=True);connection=sqlite3.connect(ROOT/'data/news.sqlite3');connection.row_factory=sqlite3.Row
    try:
        records={row['id']:dict(row) for row in connection.execute('SELECT id,title,canonical_url FROM news_articles')}
        pairs=[{'article_a':a,'article_b':b,'related_topic':value,'rationale':reason,'title_a':records[a]['title'],'title_b':records[b]['title'],
            'url_a':records[a]['canonical_url'],'url_b':records[b]['canonical_url']} for a,b,value,reason in LABELS]
        save(OUT/'evaluation-labels.json',{'created_before_scoring':True,'created_at':now(),'labeler':'assistant editorial review of real article titles and available metadata; not user-verified human gold',
            'scope':'Small deliberately difficult related-topic pair sanity set, not verified same-fact event identity and not representative corpus clustering accuracy.',
            'pairs':pairs})
        print('Saved fixed real-news evaluation pairs before model scoring:',len(pairs))
    finally:connection.close()


def run(phase):
    OUT.mkdir(parents=True,exist_ok=True);database=ROOT/'data/news.sqlite3';settings=load_semantic_settings()
    backend='tfidf' if phase.startswith('tfidf') else 'e5-onnx-int8'
    if phase=='cold':
        database=OUT/'cold-baseline.sqlite3'
        source=sqlite3.connect(ROOT/'data/news.sqlite3');target=sqlite3.connect(database)
        source.backup(target);source.close()
        # A dedicated empty vector cache, not production cache eviction. The
        # source news rows remain exact real production records.
        target.execute('DELETE FROM article_vectors');target.execute('DELETE FROM vector_cache');target.commit();target.close()
    if phase=='changed':
        database=OUT/'controlled-change.sqlite3'
        source=sqlite3.connect(ROOT/'data/news.sqlite3');target=sqlite3.connect(database)
        source.backup(target);source.close()
        # Controlled mutation of a REAL copied article, explicitly marked and
        # never written back to the production news database.
        row=target.execute('SELECT id,summary FROM news_articles ORDER BY id LIMIT 1').fetchone()
        text=(row[1] or '')+' [controlled benchmark-only summary correction]'
        target.execute('UPDATE news_articles SET summary=?,content_hash=? WHERE id=?',(text,hashlib.sha256(text.encode()).hexdigest(),row[0]));target.commit();target.close()
    result=update_embeddings(database,backend=backend,settings=settings)
    if phase=='changed':result['controlled_change']='One copied real article changed for cache invalidation test; original production article unchanged.'
    save(OUT/(phase+'.json'),result)
    if phase in ('cold','tfidf'):
        grouped=cluster_cached(database,result['model_key'],threshold=settings.e5_similarity_threshold if backend=='e5-onnx-int8' else settings.tfidf_similarity_threshold,
            max_articles=settings.max_cluster_articles)
        save(OUT/(backend+'-clusters.json'),grouped)
    print(json.dumps(result,ensure_ascii=False,indent=2))


def evaluate():
    import numpy as np
    from trendflow.news.vector_store import VectorStore
    fixed=json.loads((OUT/'evaluation-labels.json').read_text(encoding='utf-8'));settings=load_semantic_settings();results={}
    store=VectorStore(ROOT/'data/news.sqlite3')
    try:
        rows=store.articles();indexes={row['id']:i for i,row in enumerate(rows)}
        for backend,filename,threshold in [('e5-onnx-int8','cold',settings.e5_similarity_threshold),('tfidf','tfidf',settings.tfidf_similarity_threshold)]:
            run=json.loads((OUT/(filename+'.json')).read_text(encoding='utf-8'));vectors=store.vectors(run['model_key'],rows);predictions=[]
            counts={'tp':0,'tn':0,'fp':0,'fn':0}
            for pair in fixed['pairs']:
                score=float(vectors[indexes[pair['article_a']]]@vectors[indexes[pair['article_b']]])
                predicted=int(score>=threshold);gold=pair['related_topic'];counts['tp' if predicted and gold else 'fp' if predicted else 'fn' if gold else 'tn']+=1
                predictions.append(dict(pair,similarity=score,predicted_related_topic=predicted))
            tp,tn,fp,fn=(counts[k] for k in ('tp','tn','fp','fn'))
            results[backend]={'fixed_threshold':threshold,'pairs':len(predictions),'accuracy':(tp+tn)/len(predictions),'precision':tp/max(1,tp+fp),'recall':tp/max(1,tp+fn),
                'f1':2*tp/max(1,2*tp+fp+fn),'confusion':counts,'pair_results':predictions,'threshold_tuned_on_this_set':False}
        save(OUT/'quality-evaluation.json',{'label_set_sha256':hashlib.sha256((OUT/'evaluation-labels.json').read_bytes()).hexdigest(),
            'scope':fixed['scope'],'labeler':fixed['labeler'],'metrics':results,'corpus_event_clustering_accuracy':None,
            'limitation':'No independent human ground-truth event clusters exist for the 176 real articles. Pairwise weak-label topic accuracy is not corpus clustering accuracy. User label review required for reliable event accuracy.'})
        print(json.dumps({key:{k:v for k,v in value.items() if k!='pair_results'} for key,value in results.items()},indent=2))
    finally:store.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['labels','cold','warm','changed','tfidf','tfidf-warm','evaluate']);args=parser.parse_args()
    if args.phase=='labels':labels()
    elif args.phase=='evaluate':evaluate()
    else:run(args.phase)
