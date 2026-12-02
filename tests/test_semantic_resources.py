import json
from pathlib import Path
import threading
from types import SimpleNamespace

import pytest
from trendflow.news.semantic_config import SemanticSettings
from trendflow.news.semantic_service import update_embeddings


def test_memory_and_disk_guards_stop_before_any_worker_is_launched(tmp_path,monkeypatch):
    import psutil
    database=tmp_path/'fixture.sqlite3';database.write_bytes(b'fixture')
    cfg=SemanticSettings(min_available_memory_mb=100,min_free_disk_mb=100)
    monkeypatch.setattr(psutil,'virtual_memory',lambda:SimpleNamespace(available=1))
    with pytest.raises(MemoryError):update_embeddings(database,settings=cfg)
    monkeypatch.setattr(psutil,'virtual_memory',lambda:SimpleNamespace(available=1024**3))
    monkeypatch.setattr('trendflow.news.semantic_service.shutil.disk_usage',lambda path:SimpleNamespace(free=1))
    with pytest.raises(OSError,match='Disk'):update_embeddings(database,settings=cfg)


def test_tree_metrics_include_child_and_memory_stop_kills_entire_tree(tmp_path,monkeypatch):
    import psutil
    from contextlib import nullcontext
    from trendflow.news import semantic_service
    db=tmp_path/'fixture.sqlite3';db.write_bytes(b'fixture');killed=[]
    class Child:
        pid=12
        def memory_info(self):return SimpleNamespace(rss=300*1024**2,private=290*1024**2,peak_wset=300*1024**2)
        def cpu_times(self):return SimpleNamespace(user=1,system=.1)
        def nice(self,*args):pass
        def kill(self):killed.append(self.pid)
    child=Child()
    class Parent(Child):
        pid=11
        def __init__(self,*args,**kwargs):self.dead=False
        def children(self,recursive=True):return [child]
        def memory_info(self):return SimpleNamespace(rss=5*1024**2,private=1*1024**2,peak_wset=5*1024**2)
        def cpu_times(self):return SimpleNamespace(user=.01,system=0)
        def poll(self):return 1 if self.dead else None
        def kill(self):self.dead=True;killed.append(self.pid)
        def wait(self,timeout=None):return 1
    monkeypatch.setattr(psutil,'Popen',Parent)
    monkeypatch.setattr(psutil,'virtual_memory',lambda:SimpleNamespace(available=5*1024**3))
    monkeypatch.setattr(psutil,'wait_procs',lambda *args,**kwargs:None)
    monkeypatch.setattr(semantic_service,'HeavyWorkGate',lambda *args,**kwargs:nullcontext())
    monkeypatch.setattr(semantic_service,'active_external_renderers',lambda:[])
    cfg=SemanticSettings(min_free_disk_mb=0,worker_memory_limit_mb=128)
    with pytest.raises(MemoryError,match='Worker memory'):update_embeddings(db,settings=cfg,log_dir=tmp_path/'logs')
    assert killed==[12,11]


def test_raw_renderer_blocks_inference_instead_of_overlapping(tmp_path,monkeypatch):
    from contextlib import nullcontext
    from trendflow.news import semantic_service
    from trendflow.resource_gate import ResourceBusy
    db=tmp_path/'fixture.sqlite3';db.write_bytes(b'fixture')
    monkeypatch.setattr(semantic_service,'HeavyWorkGate',lambda *args,**kwargs:nullcontext())
    monkeypatch.setattr(semantic_service,'active_external_renderers',lambda:[999])
    with pytest.raises(ResourceBusy,match='renderer'):
        update_embeddings(db,settings=SemanticSettings(min_free_disk_mb=0,min_available_memory_mb=0,resource_wait_seconds=0),log_dir=tmp_path/'logs')
