"""Supervisor-owned cross-process gate for rendering and CPU vector work."""
from contextlib import AbstractContextManager
import json
import os
from pathlib import Path
import time

from .config import ROOT


class ResourceBusy(RuntimeError):pass


class HeavyWorkGate(AbstractContextManager):
    def __init__(self,kind,*,path=None,timeout=120):
        self.kind=kind;self.path=Path(path or ROOT/'data/heavy-work.lock');self.timeout=timeout;self.stream=None

    def __enter__(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.stream=self.path.open('a+b');self.stream.seek(0,2)
        if not self.stream.tell():self.stream.write(b'0');self.stream.flush()
        deadline=time.monotonic()+self.timeout
        while True:
            self.stream.seek(0)
            try:
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(self.stream.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(self.stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic()>=deadline:
                    self.stream.close();self.stream=None;raise ResourceBusy('Video rendering or embedding task is using the shared resource gate') from None
                time.sleep(.1)
        return self

    def __exit__(self,*args):
        if self.stream:
            self.stream.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.stream.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(self.stream.fileno(),fcntl.LOCK_UN)
            self.stream.close();self.stream=None


def active_external_renderers():
    """Also avoid an old/raw engine started outside the current bridge."""
    import psutil
    result=[]
    for process in psutil.process_iter(['pid','name']):
        name=(process.info['name'] or '').lower()
        if not (name.startswith('ffmpeg') or name in ('node','node.exe')):continue
        try:
            command=process.cmdline()
            if name.startswith('ffmpeg') or any(Path(part).name=='render.mjs' for part in command):result.append(process.pid)
        except (psutil.NoSuchProcess,psutil.AccessDenied):continue
    return result
