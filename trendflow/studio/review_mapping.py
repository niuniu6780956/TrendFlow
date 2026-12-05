"""Map real global video comments to immutable chapter source/time references."""
import json
from pathlib import Path
from ..collaboration.artifacts import file_hash


def locate(project_root,video_sha256,start,end):
    root=Path(project_root).resolve();status=json.loads((root/'status.local.json').read_text(encoding='utf8'))
    delivery=status.get('delivery') or {}
    if delivery.get('video_sha256')!=video_sha256 or file_hash(delivery['video_path'])!=video_sha256:raise ValueError('Feedback refers to a different actual video version')
    if not 0<=start<end<=delivery['duration']:raise ValueError('Global feedback interval outside video')
    found=[]
    for cid,ch in status['chapters'].items():
        files={k.replace('\\','/'):v for k,v in ch['files'].items()}
        left=max(start,ch['offset']);right=min(end,ch['offset']+ch['duration'])
        if left>=right:continue
        data_path=Path(ch['workspace'])/'src/data.js';scenes=[]
        if data_path.is_file() and files.get('src/data.js')==file_hash(data_path):
            text=data_path.read_text(encoding='utf8').removeprefix('export default ').strip().removesuffix(';')
            data=json.loads(text);plan=next(c for c in data['chapters'] if c['id']==cid)
            scenes=[s['id'] for s in plan['scenes'] if s['start']<right-ch['offset'] and s['end']>left-ch['offset']]
        found.append({'chapter':cid,'chapter_version':ch['version'],'chapter_start':left-ch['offset'],'chapter_end':right-ch['offset'],
            'shots':scenes,'chapter_video_sha256':files['out/final.mp4'],'source_hashes':{p:h for p,h in files.items() if p.startswith('src/')},
            'precision':'actual source scene plan' if scenes else 'chapter only; no shot identity invented'})
    return found
