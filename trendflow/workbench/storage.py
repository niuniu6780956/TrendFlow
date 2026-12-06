"""Only owned, unreferenced upload staging may be collected; never asset history."""
import json
import os
from pathlib import Path
import time
from ..collaboration.store import digest
from .security import bounded_path


def validate_upload(path):
    p=Path(path)
    with p.open('rb') as stream:head=stream.read(512)
    if head.startswith((b'MZ',b'\x7fELF',b'#!')):raise ValueError('上传内容是可执行文件，已拒绝')
    if p.suffix.lower() in ('.png','.jpg','.jpeg','.webp'):
        from PIL import Image
        try:
            with Image.open(p) as image:
                if image.width*image.height>20_000_000:raise ValueError('图片超过2000万像素，请先缩小')
                image.verify()
        except (SyntaxError,OSError,ValueError,Image.DecompressionBombError):
            raise ValueError('图片内容损坏、格式不符或像素过大，已拒绝导入') from None
    if p.suffix.lower() in ('.mp4','.webm','.mov','.wav','.mp3','.m4a','.flac'):
        from ..agents.context_builder import inspect_media
        from ..agents.base import AgentBlocked
        try:inspect_media(p,'video' if p.suffix.lower() in ('.mp4','.webm','.mov') else 'audio')
        except AgentBlocked:raise ValueError('媒体内容无法完整解码，已拒绝导入') from None


def preview(data,creative,db,root=None):
    data=Path(data);creative=Path(creative);candidates=[];protected=[];references=set()
    def visit(x):
        if isinstance(x,str):references.add(x)
        elif isinstance(x,dict):
            for v in x.values():visit(v)
        elif isinstance(x,list):
            for v in x:visit(v)
    root=Path(root or data.parent.parent)
    for raw, in db.execute('SELECT body FROM projects'):
        try:
            text=json.loads(raw);visit(text)
            manifest=text.get('config',{}).get('import_manifest')
            if manifest:
                try:
                    p=bounded_path(manifest,[root/'reports',root/'data',root/'examples'])
                    if p.stat().st_size<=2_000_000:visit(json.loads(p.read_text(encoding='utf8')))
                except (ValueError,OSError):pass
        except ValueError:pass
    directory=data/'staging'
    active=set()
    import psutil
    for raw, in db.execute('SELECT body FROM upload_staging'):
        value=json.loads(raw)
        try:
            if value.get('status')=='writing' and abs(psutil.Process(value['pid']).create_time()-value['created'])<.01:active.add(value['path'])
        except (psutil.Error,KeyError):pass
    asset_db=creative/'creative.sqlite3'
    if asset_db.is_file():
        import sqlite3
        con=sqlite3.connect(asset_db.as_uri()+'?mode=ro',uri=True)
        try:
            for raw, in con.execute('SELECT body FROM creative_versions'):visit(json.loads(raw))
        finally:con.close()
    for p in directory.glob('*') if directory.is_dir() else []:
        try:p=bounded_path(p,[directory])
        except (ValueError,OSError):continue
        if str(p) in active or str(p) in references or time.time()-p.stat().st_mtime<3600:protected.append(str(p));continue
        # Only ledger-owned staging is eligible. No recursive cleanup of user files.
        row=db.execute('SELECT body FROM upload_staging WHERE path=?',(str(p),)).fetchone()
        if row:
            s=p.stat();candidates.append({'path':str(p),'bytes':s.st_size,'stamp':[s.st_size,s.st_mtime_ns,s.st_ctime_ns]})
    def size(root):
        total=0
        if not root.exists():return 0
        from .project_index import descend
        for folder,dirs,files in os.walk(root,followlinks=False):
            dirs[:]=[d for d in dirs if descend(Path(folder)/d)]
            for name in files:
                try:p=bounded_path(Path(folder)/name,[root]);total+=p.stat().st_size
                except (ValueError,OSError):pass
        return total
    signature=digest(candidates)
    return {'staging_bytes':size(directory),'creative_bytes':size(creative),'cache_bytes':size(creative/'previews'),
        'candidates':candidates,'reclaimable_bytes':sum(x['bytes'] for x in candidates),'protected_count':len(protected),'signature':signature,
        'policy':'仅回收有所有权记录、非写入中、超过一小时且未被项目引用的临时上传；归档不删除资产或历史版本。'}


def clean(data,creative,db,signature,root=None):
    value=preview(data,creative,db,root)
    if value['signature']!=signature:raise ValueError('清理预览发生变化，请重新核对')
    reclaimed=0
    for item in value['candidates']:
        p=bounded_path(item['path'],[Path(data)/'staging']);s=p.stat()
        if [s.st_size,s.st_mtime_ns,s.st_ctime_ns]!=item['stamp']:raise ValueError('临时文件变化，已停止清理')
        p.unlink();reclaimed+=item['bytes'];db.execute('DELETE FROM upload_staging WHERE path=?',(str(p),))
    return {'reclaimed_bytes':reclaimed,'deleted_files':len(value['candidates'])}
