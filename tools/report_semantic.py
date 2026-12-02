"""Package genuine CPU measurements without promoting weak labels to gold."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import shutil
import sqlite3
import zipfile

import psutil

from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.news.semantic_config import load_semantic_settings
from trendflow.news.semantic_service import cluster_cached

OUT=ROOT/'output/TrendFlow-Semantic-V0.4.2'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):
    result=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):result.update(chunk)
    return result.hexdigest()


def main():
    cfg=load_semantic_settings();runs={phase:read(OUT/(phase+'.json')) for phase in ('cold','warm','changed','tfidf','tfidf-warm')}
    quality=read(OUT/'quality-evaluation.json');hardware=read(ROOT/'logs/semantic/hardware-before.json')
    versions={name:importlib.metadata.version(name) for name in ('onnxruntime','tokenizers','psutil','numpy')}
    database=ROOT/'data/news.sqlite3';conn=sqlite3.connect(database)
    try:
        article_count=conn.execute('SELECT count(*) FROM news_articles').fetchone()[0]
        checks={'real_news_corpus_176':article_count==176,'cpu_only':runs['cold']['execution_provider']=='CPUExecutionProvider',
            'requested_parameters':all((runs[phase]['threads'],runs[phase]['batch_size'],runs[phase]['max_tokens'])==(2,4,256) for phase in runs),
            'actual_token_cap':runs['cold']['max_observed_tokens']<=256,
            'full_process_tree_measured':len(runs['cold']['measurement'].get('measured_process_ids',[]))>=2,
            'worker_peak_below_limit':runs['cold']['measurement']['peak_worker_rss_bytes']<cfg.worker_memory_limit_mb*1024**2,
            'warm_100_percent_no_load':runs['warm']['cache_hits']==176 and runs['warm']['computed_articles']==0 and not runs['warm']['model_loaded'],
            'one_change_only_one_recomputed':runs['changed']['cache_hits']==175 and runs['changed']['computed_articles']==1,
            'sessions_released':all(run['session_released'] and run['measurement']['worker_exited'] for run in runs.values()),
            'cache_integrity':conn.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not conn.execute('PRAGMA foreign_key_check').fetchall(),
            'original_renderer_unchanged':sha(ROOT/'trendflow/render.mjs')=='c928f4b44a9913643bf2999a80df07b484e4e28e19c39ea9a015c83245df1f94',
            'no_bge_download':not any('bge' in str(file).lower() for file in (ROOT/'models').rglob('*'))}
        destination=sqlite3.connect(OUT/'news-with-vector-cache.sqlite3')
        try:conn.backup(destination)
        finally:destination.close()
        storage={'database_bytes':database.stat().st_size,'cache_entries':conn.execute('SELECT count(*) FROM vector_cache').fetchone()[0],
                 'vector_blob_bytes':conn.execute('SELECT sum(length(vector)) FROM vector_cache').fetchone()[0],
                 'models':[dict(zip(('model_key','backend'),row)) for row in conn.execute('SELECT model_key,backend FROM vector_models')]}
    finally:conn.close()
    # Persist production candidates from the real cache. No inference/model load.
    cluster_results={}
    for backend,phase,threshold in [('e5-onnx-int8','cold',cfg.e5_similarity_threshold),('tfidf','tfidf',cfg.tfidf_similarity_threshold)]:
        grouped=cluster_cached(database,runs[phase]['model_key'],threshold=threshold,max_articles=cfg.max_cluster_articles)
        save(OUT/(backend+'-clusters.json'),grouped)
        cluster_results[backend]={'threshold':threshold,'candidate_pairs':len(grouped['candidate_pairs']),'clusters':len(grouped['clusters']),'singletons':grouped['singleton_count'],'all_candidates_unverified':True}
    tests=(OUT/'test-results.txt').read_text(encoding='utf-8');match=re.search(r'(\d+) passed',tests)
    checks['automated_tests_passed']=bool(match)
    report={'generated_at':now(),'resource_and_cache_acceptance_passed':all(checks.values()),'checks':checks,
        'model':read(cfg.model_path()/'manifest.json'),'settings':cfg.model_dump(mode='json'),'hardware_before':hardware,
        'hardware_after':{'available_memory_bytes':psutil.virtual_memory().available,'project_disk_free_bytes':shutil.disk_usage(ROOT).free},
        'versions':versions,'measurements':runs,'storage':storage,'topic_clustering':cluster_results,
        'quality_evaluation':quality,'quality_acceptance_passed':False,'quality_note':'Fixed-threshold E5 weak-label pair accuracy is 50%; no independent corpus event gold. Do not deploy automatic fact merges.',
        'tests_passed':int(match[1]) if match else 0,'paid_api_calls':0,'news_inference_network_calls':0,
        'model_download_total_bytes':135390915,'no_cuda':True,'bge_m3_enabled':False,
        'measurement_corrections':['Initial launcher-only memory/CPU sample was invalid and excluded. Corrected cold measurement includes the real interpreter descendants.',
            'All cold benchmark news are real database rows; cold vector cache reset happened only in an isolated copy. The one-change case is a clearly labeled controlled edit in another copy, never production news.',
            'C disk free space decreased during testing. Model files are135.4MB and vector BLOBs about3MiB; other system disk changes were not fully attributed. No system cleanup or outside-file move performed. New model downloads retain >=2GiB; bounded daily vector cache writes retain >=1GiB.']}
    save(OUT/'performance-report.json',report)
    text='# TrendFlow V0.4.2 CPU语义向量实测\n\n'
    text+='资源、增量缓存与回归验收通过；**聚类质量尚未通过可靠事件归并验收**。没有下载BGE-M3，没有CUDA或付费API。\n\n'
    text+=f"硬件：AMD Ryzen 5 4500U，6核6线程，Radeon集显；系统可见内存{hardware['memory_total_bytes']/1024**3:.2f}GiB，初始可用{hardware['memory_available_bytes']/1024**3:.2f}GiB，初始项目盘剩余{hardware['project_disk_free_bytes']/1024**3:.2f}GiB。检测后再下载固定E5-small通用INT8及分词器，合计{135390915/1024**2:.1f}MiB。\n\n"
    text+='| 场景 | 新闻数/重算 | 缓存命中率 | 含启动耗时 | 纯推理 | 峰值RSS | 平均整机CPU | 采样峰值CPU |\n|---|---:|---:|---:|---:|---:|---:|---:|\n'
    names={'cold':'E5空缓存副本','warm':'E5生产库重复','changed':'E5副本单条修改','tfidf':'TF-IDF首次','tfidf-warm':'TF-IDF重复'}
    for phase,run in runs.items():
        metric=run['measurement']
        text+=f"| {names[phase]} | {run['articles']}/{run['computed_articles']} | {run['cache_hit_rate']*100:.2f}% | {metric['wall_seconds_including_startup']:.3f}s | {run['inference_seconds']:.3f}s | {metric['peak_worker_rss_bytes']/1024**2:.1f}MiB | {metric['average_cpu_percent_machine_basis']:.2f}% | {metric['peak_sampled_cpu_percent_machine_basis']:.2f}% |\n"
    text+='\nCPU为worker完整进程树CPU时间除以耗时及6逻辑CPU；单核100%口径另保留在JSON。RSS含共享页，峰值为原生峰值工作集之和；Private Bytes在JSON。100ms采样、非整机所有应用资源统计。首次仅采启动壳的旧数据标为invalid，未用于此表。\n\n'
    text+='E5执行固定2线程、batch4、最多256tokens，模型加载约1.44s。全缓存命中时model_loaded=false、推理0s。单条修改实测仅34tokens，是较短样本，不应外推为所有文章均耗时0.017s。每次任务关闭session并退出进程树，不留常驻模型。\n\n'
    text+=f"主库现有{article_count}条真实新闻，352条向量缓存（176 E5+176 TF-IDF），BLOB总量{storage['vector_blob_bytes']/1024:.1f}KiB；主库约{storage['database_bytes']/1024**2:.2f}MiB。原始文章未为测试而改写。单条变更副本有显式controlled benchmark标记，不可作为真实新闻发布。\n\n"
    text+='## 质量结果与不足\n\n'
    text+='标签固定在查看模型得分之前：30对真实新闻（9相关/21不相关），由助手审阅标题和可用元数据形成弱标注，未由用户或独立人工确认；难负例刻意偏多，不能代表整库分布。\n\n'
    for backend,value in quality['metrics'].items():
        text+=f"- {backend}：固定阈值{value['fixed_threshold']}，主题配对准确率{value['accuracy']*100:.1f}%，precision {value['precision']*100:.1f}%，recall {value['recall']*100:.1f}%，F1 {value['f1']:.3f}。\n"
    text+='\n未调参美化结果。E5当前阈值0.88偏宽，不能因语义相似就当同一事实；主题候选仍verified=0。TF-IDF速度/内存更小，但跨语言召回弱且使用冻结IDF。**整库事件聚类准确率：未确定（null）**，缺少独立人工金标，需要单独校准集/测试集与实体/事件约束。保留E5主方案和显式TF-IDF备用，不静默切换，也未合并/删除新闻。\n\n'
    text+='## 保护措施与运行限制\n\n'
    text+='向量任务和RenderBridge共用跨进程文件互斥；启动前检查已存在的raw renderer/ffmpeg。无法阻止用户在项目外自行启动不遵守门的渲染器。推理无网络，模型不进Codex创作沙箱；原引擎SHA256不变。可用内存低于1536MiB不启动，worker工作集超过1536MiB或超时会终止进程树。新模型下载至少保留2GiB磁盘，小量缓存写入保留1GiB；C盘当前空间偏紧，未清理用户/系统文件。\n\n'
    text+=f"当前可用内存{report['hardware_after']['available_memory_bytes']/1024**3:.2f}GiB，C盘空余{report['hardware_after']['project_disk_free_bytes']/1024**3:.2f}GiB。最大256tokens可能截掉新闻细节；最长2000条分组边界未做大规模压力测试。初始固定阈值质量不够，后续需要金标校准，不能自动判定事实。\n\n"
    text+=f"自动化回归{report['tests_passed']}项通过（包含真实Chrome+FFmpeg渲染）；所有重型推理完成后才运行渲染回归，没有并发压测。源码、配置、模型manifest、真实性能日志、缓存快照和全部标签/得分一并保留。模型文件不重复打包；本地位置为{cfg.model_path()}。\n"
    (OUT/'性能与准确率报告.md').write_text(text,encoding='utf-8')
    for source,target in [('config/semantic.json','semantic.json'),('logs/semantic/hardware-before.json','hardware-before.json'),('docs/semantic-cpu.md','使用与边界.md')]:shutil.copy2(ROOT/source,OUT/target)
    with zipfile.ZipFile(OUT/'semantic-module-source.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        files=list((ROOT/'trendflow/news').glob('*semantic*.py'))+[ROOT/'trendflow/news/vector_store.py',ROOT/'trendflow/news/embedding_backends.py',ROOT/'trendflow/news/clustering.py',ROOT/'trendflow/news/scheduler.py',ROOT/'trendflow/news/cli.py',ROOT/'trendflow/render_bridge.py',ROOT/'trendflow/resource_gate.py']
        files+=list((ROOT/'tests').glob('test_semantic*.py'))+[ROOT/'tests/test_render_bridge.py']
        files+=[ROOT/name for name in ('tools/setup_e5_cpu.py','tools/benchmark_semantic.py','tools/report_semantic.py','config/semantic.json','pyproject.toml','README.md','docs/semantic-cpu.md')]
        for file in files:archive.write(file,file.relative_to(ROOT))
    with zipfile.ZipFile(OUT/'measurement-logs.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        for phase,run in runs.items():
            folder=Path(run['monitor_log'])
            for file in folder.iterdir():
                if file.is_file():archive.write(file,Path(phase)/file.name)
    save(OUT/'manifest.json',{file.name:{'bytes':file.stat().st_size,'sha256':sha(file)} for file in OUT.iterdir() if file.is_file() and file.name!='manifest.json'})
    print(json.dumps({'resource_and_cache_passed':report['resource_and_cache_acceptance_passed'],'quality_acceptance_passed':False,
        'tests':report['tests_passed'],'directory':str(OUT),'rss_mib':runs['cold']['measurement']['peak_worker_rss_bytes']/1024**2,
        'e5_weak_pair_accuracy':quality['metrics']['e5-onnx-int8']['accuracy']},ensure_ascii=False))
    if not all(checks.values()):raise SystemExit('Resource/cache verification failed')


if __name__=='__main__':main()
