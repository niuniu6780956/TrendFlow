from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import numpy as np
import pytest

from trendflow.news.models import SourceConfig,ArticleData,Category
from trendflow.news.storage import SQLiteNewsRepository
from trendflow.news.vector_store import VectorStore,input_hash,vector_text
from trendflow.news.embedding_backends import FrozenTfidf,E5OnnxInt8,BgeM3Extension
from trendflow.news.semantic_config import SemanticSettings
from trendflow.resource_gate import HeavyWorkGate,ResourceBusy


def database(tmp_path):
    path=tmp_path/'news.sqlite3';repo=SQLiteNewsRepository(path)
    cfg=SourceConfig(id='test',name='Test fixture',kind='rss',url='https://example.com/feed',documentation_url='https://example.com/feed',access_note='Fixture only')
    repo.sync_sources([cfg]);run=repo.start_run('test','unit')
    for title,url in [('GPU tensor training','https://example.com/a'),('AI agent planning','https://example.com/b')]:
        repo.upsert_article(ArticleData(source_id='test',source_item_url=url,title=title,url=url,summary=title+' example',categories=[Category.LLM]),run)
    repo.close();return path


def test_content_cache_changes_only_for_changed_news_and_corruption_detected(tmp_path):
    store=VectorStore(database(tmp_path))
    try:
        rows=store.articles();store.register('test-model','fixture',{})
        row=rows[0];key=input_hash(row);store.put('test-model',key,[1,0]);store.bind(row,'test-model',key)
        assert store.lookup('test-model',input_hash(row)) is not None
        assert store.lookup('test-model',input_hash(dict(row,summary='Changed source summary'))) is None
        assert store.lookup('other-model',key) is None
        store.db.execute('UPDATE vector_cache SET vector=?',(b'bad',));store.db.commit()
        with pytest.raises(ValueError,match='checksum'):store.lookup('test-model',key)
    finally:store.close()


def test_tfidf_frozen_idf_does_not_change_basis_when_new_article_added(tmp_path):
    store=VectorStore(database(tmp_path))
    try:
        rows=store.articles();first=FrozenTfidf(store,rows);vector=first.encode_batch([vector_text(rows[0])])[0]
        again=FrozenTfidf(store,rows+[dict(rows[0],title='New topic',summary='Different')])
        assert first.model_key==again.model_key
        assert np.allclose(vector,again.encode_batch([vector_text(rows[0])])[0])
        assert np.linalg.norm(vector)==pytest.approx(1)
    finally:store.close()


def test_cpu_settings_limits_and_bge_is_explicitly_disabled(tmp_path):
    cfg=SemanticSettings();assert (cfg.threads,cfg.batch_size,cfg.max_tokens)==(2,4,256)
    with pytest.raises(ValueError):SemanticSettings(max_tokens=512)
    with pytest.raises(NotImplementedError,match='disabled'):BgeM3Extension()
    with pytest.raises(FileNotFoundError):E5OnnxInt8(SemanticSettings(model_dir=str(tmp_path/'missing')))


def test_cache_hit_worker_never_loads_model_and_computes_one_changed_article(tmp_path,monkeypatch):
    from trendflow.news import embedding_backends
    from trendflow.news.semantic_worker import execute
    path=database(tmp_path);calls=[]
    class Backend:
        def __init__(self,settings):
            self.model_key='fixture-cpu';self.identity={};self.loaded=False;self.load_seconds=0;self.inference_seconds=0;self.max_observed_tokens=0
        def encode_batch(self,texts):
            self.loaded=True;calls.extend(texts);return np.asarray([[1,0] for text in texts],dtype=np.float32)
        def close(self):self.loaded=False
    monkeypatch.setattr(embedding_backends,'E5OnnxInt8',Backend)
    job={'database':str(path),'backend':'e5-onnx-int8','settings':SemanticSettings(min_available_memory_mb=0).model_dump(),
        'progress':str(tmp_path/'progress.json')}
    first=execute(job);second=execute(job)
    assert first['computed_articles']==2 and second['cache_hits']==2 and not second['model_loaded'] and len(calls)==2
    conn=sqlite3.connect(path);row=conn.execute('SELECT id FROM news_articles LIMIT 1').fetchone()
    conn.execute('UPDATE news_articles SET summary=?,content_hash=? WHERE id=?',('Edited article','updated',row[0]));conn.commit();conn.close()
    third=execute(job)
    assert third['computed_articles']==1 and third['cache_hits']==1 and len(calls)==3


def test_resource_gate_prevents_render_and_vector_overlap_across_processes(tmp_path):
    lock=tmp_path/'heavy.lock'
    script='from trendflow.resource_gate import HeavyWorkGate,ResourceBusy; import sys;\ntry:\n with HeavyWorkGate("render",path=sys.argv[1],timeout=.1): pass\nexcept ResourceBusy: sys.exit(7)'
    with HeavyWorkGate('embedding',path=lock):
        result=subprocess.run([sys.executable,'-c',script,str(lock)],capture_output=True,timeout=15)
        assert result.returncode==7,result.stderr.decode(errors='replace')
    with HeavyWorkGate('render',path=lock,timeout=.1):pass


def test_complete_link_clusters_are_candidates_not_fact_merges(tmp_path):
    from trendflow.news.semantic_service import cluster_cached
    path=database(tmp_path);store=VectorStore(path)
    try:
        rows=store.articles();store.register('test','fixture',{})
        for row in rows:store.put('test',input_hash(row),[1,0]);store.bind(row,'test',input_hash(row))
    finally:store.close()
    result=cluster_cached(path,'test',threshold=.9)
    assert len(result['clusters'])==1 and not result['candidate_pairs'][0]['verified']
    conn=sqlite3.connect(path)
    assert conn.execute('SELECT count(*) FROM news_articles').fetchone()[0]==2
    assert conn.execute('SELECT verified FROM semantic_pairs').fetchone()[0]==0
    conn.close()


def test_e5_cpu_options_pooling_and_truncation_with_stub_runtime(tmp_path,monkeypatch):
    import types
    root=tmp_path/'model';(root/'onnx').mkdir(parents=True)
    (root/'onnx/model_quantized.onnx').write_bytes(b'fixture');(root/'tokenizer.json').write_bytes(b'fixture')
    files=[{'file':file,'sha256':hashlib.sha256(b'fixture').hexdigest()} for file in ('onnx/model_quantized.onnx','tokenizer.json')]
    (root/'manifest.json').write_text(json.dumps({'onnx_distribution':'Xenova/multilingual-e5-small','quantization':'generic ONNX INT8','model':'fixture','revision':'test','files':files}))
    captured={}
    class Options:
        def add_session_config_entry(self,key,value):captured[key]=value
    class Session:
        def __init__(self,path,sess_options,providers):captured.update(options=sess_options,providers=providers)
        def get_providers(self):return ['CPUExecutionProvider']
        def get_inputs(self):return [types.SimpleNamespace(name='input_ids'),types.SimpleNamespace(name='attention_mask')]
        def run(self,_,feed):return [np.ones((len(feed['input_ids']),2,384),dtype=np.float32)]
    class Tokenizer:
        @staticmethod
        def from_file(path):return Tokenizer()
        def enable_truncation(self,max_length):captured['max_length']=max_length
        def enable_padding(self,**kwargs):pass
        def token_to_id(self,word):return 1
        def encode_batch(self,texts):captured['texts']=texts;return [types.SimpleNamespace(ids=[1,2],attention_mask=[1,0]) for text in texts]
    ort=types.SimpleNamespace(SessionOptions=Options,ExecutionMode=types.SimpleNamespace(ORT_SEQUENTIAL='seq'),GraphOptimizationLevel=types.SimpleNamespace(ORT_ENABLE_EXTENDED='extended'),InferenceSession=Session)
    monkeypatch.setitem(sys.modules,'onnxruntime',ort);monkeypatch.setitem(sys.modules,'tokenizers',types.SimpleNamespace(Tokenizer=Tokenizer))
    backend=E5OnnxInt8(SemanticSettings(model_dir=str(root)));vectors=backend.encode_batch(['中文新闻'])
    assert vectors.shape==(1,384) and np.linalg.norm(vectors[0])==pytest.approx(1)
    assert captured['providers']==['CPUExecutionProvider'] and captured['options'].intra_op_num_threads==2
    assert captured['max_length']==256 and captured['texts']==['query: 中文新闻']
    assert captured['session.intra_op.allow_spinning']=='0'
    backend.close();assert backend.session is None and not backend.loaded
