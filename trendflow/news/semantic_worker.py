"""Short-lived offline worker: only changed articles load the model."""
import json
import os
from pathlib import Path
import sys
import time
import uuid


def execute(job):
    from .semantic_config import SemanticSettings
    from .vector_store import VectorStore,input_hash,vector_text
    from .embedding_backends import E5OnnxInt8,FrozenTfidf
    from .models import utcnow
    import psutil
    settings=SemanticSettings.model_validate(job['settings']);store=VectorStore(job['database']);backend=None
    started=time.perf_counter();run_id=uuid.uuid4().hex
    try:
        rows=store.articles()
        backend=E5OnnxInt8(settings) if job['backend']=='e5-onnx-int8' else FrozenTfidf(store,rows) if job['backend']=='tfidf' else None
        if backend is None:raise ValueError('Backend must be e5-onnx-int8 or tfidf')
        store.register(backend.model_key,job['backend'],backend.identity)
        with store.db:store.db.execute('INSERT INTO vector_runs VALUES(?,?,?,?,?)',(run_id,job['backend'],utcnow().isoformat(),None,None))
        pending={};hits=0
        for row in rows:
            hashed=input_hash(row)
            if store.lookup(backend.model_key,hashed) is not None:hits+=1;store.bind(row,backend.model_key,hashed)
            else:pending.setdefault(hashed,[]).append(row)
        computed=0;progress=Path(job['progress'])
        keys=list(pending)
        for start in range(0,len(keys),settings.batch_size):
            if psutil.virtual_memory().available<settings.min_available_memory_mb*1024**2:raise MemoryError('Available system memory below configured reserve; completed batches cached')
            group=keys[start:start+settings.batch_size]
            vectors=backend.encode_batch([vector_text(pending[key][0]) for key in group])
            for key,vector in zip(group,vectors):
                store.put(backend.model_key,key,vector)
                for row in pending[key]:store.bind(row,backend.model_key,key)
                computed+=len(pending[key])
            progress.write_text(json.dumps({'computed_articles':computed,'total':len(rows),'cached_articles':hits,'batches_done':start//settings.batch_size+1}),encoding='utf-8')
        report={'run_id':run_id,'backend':job['backend'],'model_key':backend.model_key,'articles':len(rows),'cache_hits':hits,'cache_hit_rate':hits/max(1,len(rows)),
            'computed_articles':computed,'computed_unique_inputs':len(pending),'model_loaded':backend.loaded,
            'model_load_seconds':backend.load_seconds,'inference_seconds':backend.inference_seconds,'worker_seconds':time.perf_counter()-started,
            'threads':settings.threads,'batch_size':settings.batch_size,'max_tokens':settings.max_tokens,'max_observed_tokens':backend.max_observed_tokens,
            'execution_provider':'CPUExecutionProvider' if job['backend']=='e5-onnx-int8' else 'CPU TF-IDF',
            'network_used_for_inference':False,'bge_m3_downloaded':False}
        backend.close();report['session_released']=not backend.loaded
        with store.db:store.db.execute('UPDATE vector_runs SET finished_at=?,report_json=? WHERE id=?',(utcnow().isoformat(),json.dumps(report),run_id))
        return report
    finally:
        if backend:backend.close()
        store.close()


def main():
    job=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'));threads=str(job['settings']['threads'])
    for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[name]=threads
    os.environ['TOKENIZERS_PARALLELISM']='false';os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['CUDA_VISIBLE_DEVICES']=''
    result=execute(job);Path(job['result']).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
