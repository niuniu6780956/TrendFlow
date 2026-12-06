"""Conservative local capacity estimate, never silently relocates user storage."""
from pathlib import Path
import shutil
import os
import psutil
from .security import bounded_path


def inspect(config,data,temporary=None):
    data=Path(data).resolve();output=Path(config.output_dir).resolve()
    # Only an explicitly configured application-owned folder can be used for TEMP.
    temp=Path(temporary).resolve() if temporary else data/'temporary'
    volumes=[]
    for name,p in [('system',Path(os.environ.get('SystemDrive','C:')+'/') if os.name=='nt' else Path('/')),('output',output),('temporary',temp)]:
        ancestor=p
        while not ancestor.exists():ancestor=ancestor.parent
        usage=shutil.disk_usage(ancestor);volumes.append({'kind':name,'volume':ancestor.anchor,'free_bytes':usage.free,'total_bytes':usage.total})
    # Encoded frames stream to disk; reserve space for PCM, output, QA and source versions.
    estimate=int(config.duration*config.width*config.height*config.fps*.012+config.duration*48000*10+256*1024**2)
    output_free=next(v['free_bytes'] for v in volumes if v['kind']=='output')
    temp_free=next(v['free_bytes'] for v in volumes if v['kind']=='temporary')
    memory=psutil.virtual_memory().available
    issues=[]
    if output_free<estimate+256*1024**2:issues.append('输出盘空间不足；不会移动项目或删除历史视频')
    if temp_free<256*1024**2:issues.append('临时工作盘剩余空间不足')
    if memory<512*1024**2:issues.append('当前可用内存不足，暂停启动新渲染')
    return {'volumes':volumes,'estimated_working_bytes':estimate,'estimate_basis':'有界本地编码/PCM/QA保守估算，非实测成片大小','available_memory_bytes':memory,'render_concurrency':1,'temporary':str(temp),'issues':issues}
