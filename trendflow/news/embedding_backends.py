"""Lazy CPU-only E5 and a frozen-IDF lightweight fallback. No remote code."""
from collections import Counter
import gc
import hashlib
import json
import math
import re
import time


def file_sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()


class E5OnnxInt8:
    def __init__(self,settings):
        self.settings=settings;self.session=None;self.tokenizer=None;self.loaded=False
        path=settings.model_path()/'manifest.json'
        if not path.is_file():raise FileNotFoundError('E5 INT8 is not installed; run tools/setup_e5_cpu.py, or explicitly choose tfidf')
        self.manifest=json.loads(path.read_text(encoding='utf-8'))
        if self.manifest.get('onnx_distribution')!='Xenova/multilingual-e5-small' or self.manifest.get('quantization')!='generic ONNX INT8':raise ValueError('Unsupported model manifest')
        self.identity={'model':self.manifest['model'],'revision':self.manifest['revision'],'files':self.manifest['files'],
            'max_tokens':settings.max_tokens,'pooling':'attention-mask-mean-l2','prefix':'query: ','preprocess_version':1}
        self.model_key='e5-'+hashlib.sha256(json.dumps(self.identity,sort_keys=True).encode()).hexdigest()
        self.load_seconds=0;self.inference_seconds=0;self.max_observed_tokens=0

    def load(self):
        if self.loaded:return
        import onnxruntime as ort
        from tokenizers import Tokenizer
        start=time.perf_counter();root=self.settings.model_path()
        for entry in self.manifest['files']:
            path=(root/entry['file']).resolve()
            if not path.is_relative_to(root) or file_sha(path)!=entry['sha256']:raise ValueError('Pinned model/tokenizer checksum mismatch')
        options=ort.SessionOptions();options.intra_op_num_threads=self.settings.threads;options.inter_op_num_threads=1
        options.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        options.enable_cpu_mem_arena=False;options.enable_mem_pattern=False
        options.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED
        options.add_session_config_entry('session.intra_op.allow_spinning','0')
        options.add_session_config_entry('session.inter_op.allow_spinning','0')
        options.add_session_config_entry('session.disable_prepacking','1')
        self.session=ort.InferenceSession(str(root/'onnx/model_quantized.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
        if self.session.get_providers()!=['CPUExecutionProvider']:raise RuntimeError('Unexpected execution provider')
        self.tokenizer=Tokenizer.from_file(str(root/'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=self.settings.max_tokens)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id('<pad>'),pad_token='<pad>')
        self.loaded=True;self.load_seconds=time.perf_counter()-start

    def encode_batch(self,texts):
        if len(texts)>self.settings.batch_size:raise ValueError('Embedding batch exceeds configured limit')
        self.load()
        import numpy as np
        start=time.perf_counter()
        encoded=self.tokenizer.encode_batch(['query: '+text for text in texts])
        self.max_observed_tokens=max(self.max_observed_tokens,max(len(item.ids) for item in encoded))
        ids=np.asarray([item.ids for item in encoded],dtype=np.int64);mask=np.asarray([item.attention_mask for item in encoded],dtype=np.int64)
        feed={'input_ids':ids,'attention_mask':mask,'token_type_ids':np.zeros_like(ids)}
        names={value.name for value in self.session.get_inputs()}
        outputs=self.session.run(None,{name:feed[name] for name in names})
        hidden=outputs[0]
        if hidden.ndim!=3:raise RuntimeError('Expected token hidden states for masked mean pooling')
        embeddings=(hidden*mask[:,:,None]).sum(axis=1)/mask.sum(axis=1)[:,None]
        embeddings=embeddings.astype(np.float32)
        embeddings/=np.maximum(np.linalg.norm(embeddings,axis=1,keepdims=True),1e-12)
        if embeddings.shape!=(len(texts),384) or not np.isfinite(embeddings).all():raise RuntimeError('Invalid E5 output')
        self.inference_seconds+=time.perf_counter()-start
        return embeddings

    def close(self):
        self.session=None;self.tokenizer=None;self.loaded=False;gc.collect()


class FrozenTfidf:
    """Fixed hashed term basis + initial corpus IDF, versioned in SQLite.

    Incremental articles never require recomputing unchanged vectors. Updating
    corpus-wide IDF is an explicit new model revision, not a silent refit.
    """
    def __init__(self,store,rows,dimensions=4096):
        self.store=store;self.dimensions=dimensions;self.loaded=False;self.load_seconds=0;self.inference_seconds=0;self.max_observed_tokens=0
        name='tfidf-hashed4096-frozen-v1'
        record=store.db.execute('SELECT state_json FROM tfidf_models WHERE name=?',(name,)).fetchone()
        if record:self.state=json.loads(record[0])
        else:
            from .vector_store import vector_text
            frequencies=Counter()
            for row in rows:frequencies.update(set(self.features(vector_text(row))))
            n=max(1,len(rows));idf=[math.log((1+n)/(1+frequencies[index]))+1 for index in range(dimensions)]
            self.state={'name':name,'dimensions':dimensions,'idf':idf,'fit_document_count':len(rows),'tokenization':'English words + CJK character bigrams; capped 512 features per article'}
            from .models import utcnow
            with store.db:store.db.execute('INSERT INTO tfidf_models VALUES(?,?,?)',(name,json.dumps(self.state),utcnow().isoformat()))
        self.identity=self.state;self.model_key='tfidf-'+hashlib.sha256(json.dumps(self.state,sort_keys=True).encode()).hexdigest()

    def features(self,text):
        words=re.findall(r'[a-z0-9][a-z0-9_.-]*|[\u3400-\u9fff]+',text.lower()[:1800]);terms=[]
        for word in words:
            terms.extend(word[i:i+2] for i in range(max(1,len(word)-1))) if re.match('[\u3400-\u9fff]',word) else terms.append(word)
        return [int.from_bytes(hashlib.blake2b(term.encode(),digest_size=4).digest(),'little')%self.dimensions for term in terms[:512]]

    def encode_batch(self,texts):
        import numpy as np
        start=time.perf_counter();self.loaded=True;result=np.zeros((len(texts),self.dimensions),dtype=np.float32)
        for row,text in enumerate(texts):
            counts=Counter(self.features(text))
            for index,count in counts.items():result[row,index]=(1+math.log(count))*self.state['idf'][index]
            norm=np.linalg.norm(result[row])
            if norm:result[row]/=norm
            else:raise ValueError('TF-IDF received no usable text')
        self.inference_seconds+=time.perf_counter()-start
        return result

    def close(self):self.loaded=False;gc.collect()


class BgeM3Extension:
    def __init__(self,*args,**kwargs):raise NotImplementedError('BGE-M3 extension only; disabled, no download or automatic model load')
