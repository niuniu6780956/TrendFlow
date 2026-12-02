"""Bounded child-process inference with actual RSS/CPU monitoring and cleanup."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

from ..config import ROOT
from ..mcp_client import clean_env
from ..resource_gate import HeavyWorkGate,ResourceBusy,active_external_renderers
from ..service import save,now
from .semantic_config import load_semantic_settings


def update_embeddings(database,*,backend='e5-onnx-int8',settings=None,log_dir=None,cancel_event=None):
    import psutil
    settings=settings or load_semantic_settings();database=Path(database).resolve()
    if not database.is_file():raise FileNotFoundError('News database missing')
    if backend=='bge-m3':raise NotImplementedError('BGE-M3 extension reserved; no automatic download')
    if backend not in ('e5-onnx-int8','tfidf'):raise ValueError('Unknown embedding backend')
    memory=psutil.virtual_memory();disk=shutil.disk_usage(database.parent)
    if memory.available<settings.min_available_memory_mb*1024**2:raise MemoryError('Available memory below configured reserve')
    if disk.free<settings.min_free_disk_mb*1024**2:raise OSError('Disk free space below configured reserve')
    root=Path(log_dir or ROOT/'logs/semantic')/uuid.uuid4().hex;root.mkdir(parents=True,exist_ok=True)
    job={'database':str(database),'backend':backend,'settings':settings.model_dump(mode='json'),
        'result':str(root/'result.json'),'progress':str(root/'progress.json')}
    save(root/'job.json',job)
    env=clean_env();env.update(PYTHONPATH=str(ROOT),PYTHONUTF8='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
    for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):env[name]=str(settings.threads)
    process=None;samples=[];start=time.perf_counter();last_cpu=0;last_sample=start;peak_rss=0;peak_private=0
    cpu_by_pid={};cpu_total_observed=0;seen_processes={};prioritized=set()
    with HeavyWorkGate('embedding',timeout=settings.resource_wait_seconds):
        deadline=time.monotonic()+settings.resource_wait_seconds
        while active_external_renderers():
            if time.monotonic()>=deadline:raise ResourceBusy('A raw/legacy video renderer is active; inference has not started')
            time.sleep(.2)
        try:
            with (root/'worker.log').open('wb') as log:
                process=psutil.Popen([sys.executable,'-m','trendflow.news.semantic_worker',str(root/'job.json')],cwd=ROOT,env=env,stdout=log,stderr=log,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                try:
                    process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else 10)
                except (psutil.Error,AttributeError):pass
                start=time.perf_counter();last_sample=start
                while process.poll() is None:
                    if cancel_event is not None and cancel_event.is_set():raise InterruptedError('Embedding worker cancelled; completed cache batches retained')
                    if time.perf_counter()-start>settings.worker_timeout_seconds:raise TimeoutError('CPU vector worker exceeded timeout; completed cache batches retained')
                    try:
                        # Windows venv python.exe may be a small launcher with
                        # the real interpreter as its child. Measure the entire
                        # tree, not just the launcher PID.
                        processes=[process]+process.children(recursive=True);rss=0;private=0;native_peak=0;delta_cpu=0
                        for item in processes:
                            seen_processes[item.pid]=item
                            try:
                                info=item.memory_info();cpu=item.cpu_times();value=cpu.user+cpu.system
                                delta_cpu+=max(0,value-cpu_by_pid.get(item.pid,0));cpu_by_pid[item.pid]=value
                                rss+=info.rss;private+=getattr(info,'private',0);native_peak+=getattr(info,'peak_wset',info.rss)
                                if item.pid not in prioritized:
                                    try:item.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name=='nt' else 10)
                                    except psutil.Error:pass
                                    prioritized.add(item.pid)
                            except psutil.NoSuchProcess:continue
                        now_perf=time.perf_counter();percent=100*delta_cpu/max(.001,now_perf-last_sample)
                        cpu_total_observed+=delta_cpu;last_cpu=cpu_total_observed;last_sample=now_perf
                        peak_rss=max(peak_rss,rss,native_peak);peak_private=max(peak_private,private)
                        available=psutil.virtual_memory().available
                        samples.append({'elapsed_seconds':now_perf-start,'rss_bytes':rss,'private_bytes':private,'process_ids':[item.pid for item in processes],
                                        'process_cpu_percent_one_core_basis':percent,'process_cpu_percent_machine_basis':percent/max(1,psutil.cpu_count()),'system_available_bytes':available})
                        if rss>settings.worker_memory_limit_mb*1024**2:raise MemoryError('Worker memory limit exceeded; stopped to preserve system stability')
                        if available<max(512,settings.min_available_memory_mb//2)*1024**2:raise MemoryError('System memory reserve critically low; worker stopped')
                    except psutil.NoSuchProcess:break
                    time.sleep(.1)
                exit_code=process.wait(timeout=5)
            elapsed=time.perf_counter()-start
            if exit_code or not (root/'result.json').exists():
                details=(root/'worker.log').read_text(encoding='utf-8',errors='replace')[-1800:]
                raise RuntimeError('Embedding worker failed; no automatic fallback. '+details)
            result=json.loads((root/'result.json').read_text(encoding='utf-8'))
            result['measurement']={'wall_seconds_including_startup':elapsed,'peak_worker_rss_bytes':peak_rss,'peak_worker_private_bytes':peak_private,
                'cpu_seconds_observed':last_cpu,'average_process_cpu_percent_one_core_basis':100*last_cpu/max(elapsed,.001),
                'average_cpu_percent_machine_basis':100*last_cpu/max(elapsed,.001)/max(1,psutil.cpu_count()),
                'peak_sampled_cpu_percent_machine_basis':max((s['process_cpu_percent_machine_basis'] for s in samples),default=0),
                'minimum_system_available_bytes':min((s['system_available_bytes'] for s in samples),default=memory.available),
                'logical_cpus':psutil.cpu_count(),'sampling_interval_seconds':.1,'worker_exited':not process.is_running(),
                'measured_process_ids':sorted(seen_processes),
                'worker_tree_exited':all(not item.is_running() for item in seen_processes.values()),
                'scope':'Aggregate isolated worker process tree including Windows venv launcher + real interpreter. RSS includes shared pages and summed native peak working sets can slightly overcount; average CPU divided by logical CPU count. Final <100ms CPU interval may be undercounted. PID reuse is distinguished by psutil process identity.'}
            result['resource_gate']='held throughout worker lifetime; rendering cannot enter the same gate'
            result['monitor_log']=str(root);save(root/'result.json',result);save(root/'samples.json',samples)
            return result
        finally:
            if process and process.poll() is None:
                try:
                    children=process.children(recursive=True)
                    for child in reversed(children):
                        try:child.kill()
                        except psutil.NoSuchProcess:pass
                    process.kill();process.wait(timeout=10);psutil.wait_procs(children,timeout=5)
                except psutil.NoSuchProcess:pass


def cluster_cached(database,model_key,*,threshold=.88,max_articles=2000,persist=True):
    from .vector_store import VectorStore
    from .models import utcnow
    store=VectorStore(database)
    try:
        rows=store.articles()
        if len(rows)>max_articles:raise ValueError('Corpus exceeds bounded first-version clustering limit; split into explicit time windows')
        vectors=store.vectors(model_key,rows)
        # 176 rows are tiny, but avoid a full N*N distance matrix when the DB grows.
        import numpy as np
        pairs=[];groups=[]
        for index,row in enumerate(rows):
            scores=np.einsum('ij,j->i',vectors[:index],vectors[index],optimize=False)
            for prior in np.flatnonzero(scores>=threshold):pairs.append({'article_a':rows[int(prior)]['id'],'article_b':row['id'],'similarity':float(scores[prior]),'verified':False})
            placed=False
            for group in groups:
                if np.all(np.einsum('ij,j->i',vectors[group],vectors[index],optimize=False)>=threshold):group.append(index);placed=True;break
            if not placed:groups.append([index])
        if persist:
            with store.db:
                store.db.execute('DELETE FROM semantic_pairs WHERE model_key=?',(model_key,))
                for pair in pairs:store.db.execute('INSERT INTO semantic_pairs VALUES(?,?,?,?,?,?,?)',
                    (pair['article_a'],pair['article_b'],model_key,pair['similarity'],'topic_similarity_candidate',0,utcnow().isoformat()))
        result={'model_key':model_key,'threshold':threshold,'articles':len(rows),'candidate_pairs':sorted(pairs,key=lambda p:p['similarity'],reverse=True),
            'clusters':[[rows[index]['id'] for index in group] for group in groups if len(group)>1],
            'singleton_count':sum(len(group)==1 for group in groups),'method':'deterministic complete-link threshold groups; topic similarity only, never verified same event'}
        return result
    finally:store.close()
