import json
from pathlib import Path
from pydantic import BaseModel,ConfigDict,Field
from ..config import ROOT


class SemanticSettings(BaseModel):
    model_config=ConfigDict(extra='forbid')
    backend:str='e5-onnx-int8'
    model_dir:str='models/multilingual-e5-small-int8'
    threads:int=Field(default=2,ge=1,le=6)
    batch_size:int=Field(default=4,ge=1,le=8)
    max_tokens:int=Field(default=256,ge=16,le=256)
    min_available_memory_mb:int=Field(default=1536,ge=0)
    min_free_disk_mb:int=Field(default=1024,ge=0)
    worker_memory_limit_mb:int=Field(default=1536,ge=128)
    resource_wait_seconds:float=Field(default=120,ge=0)
    worker_timeout_seconds:float=Field(default=600,gt=0)
    e5_similarity_threshold:float=Field(default=.88,ge=0,le=1)
    tfidf_similarity_threshold:float=Field(default=.35,ge=0,le=1)
    max_cluster_articles:int=Field(default=2000,ge=1,le=5000)
    fallback:str='tfidf'
    automatic_fallback:bool=False
    bge_m3:dict=Field(default_factory=lambda:{'enabled':False,'auto_download':False,'implementation':'extension_only'})

    def model_path(self):
        path=Path(self.model_dir)
        return (ROOT/path).resolve() if not path.is_absolute() else path.resolve()


def load_semantic_settings(path=None):
    target=Path(path or ROOT/'config/semantic.json')
    return SemanticSettings.model_validate(json.loads(target.read_text(encoding='utf-8')))
