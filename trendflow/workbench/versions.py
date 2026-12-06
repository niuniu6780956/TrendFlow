"""Video capability metadata is frozen with the actual media hash."""
import json
from pathlib import Path
from ..collaboration.artifacts import file_hash
from .security import bounded_path,verified_stream


def snapshot(workspace,roots,version,duration=None):
    w=bounded_path(workspace,roots,directory=True);files={};documents={}
    names=['narration/captions.json','narration/timeline.json','storyboard/shots.json','requirements/chapter-plan.json','src/data.js','qa/global-qa/technical-review.json','qa/chapter-qa/technical-review.json']
    names.extend(p.relative_to(w).as_posix() for p in (w/'src').glob('*') if p.is_file())
    names.extend(['audio/music.wav','audio/music-timeline.json','audio/narration.wav','audio/final.wav','audio/mix.json','assets/provenance.json','assets/selection.json'])
    for name in dict.fromkeys(names):
        p=w/name
        if not p.is_file():continue
        with verified_stream(p,roots) as (stream,h,_):
            files[name]={'path':str(p),'sha256':h}
            if name.endswith('.json'):documents[name]=json.loads(stream.read().decode('utf8'))
            if name=='src/data.js':
                try:documents[name]=json.loads(stream.read().decode('utf8').removeprefix('export default ').strip().removesuffix(';'))
                except json.JSONDecodeError:pass
    return {'kind':'video_version','version':version,'workspace':str(w),'duration':duration,'files':files,'documents':documents}


def validate(context,roots):
    for entry in context.get('files',{}).values():
        with verified_stream(entry['path'],roots,entry['sha256']):pass


def locate(context,start,end):
    if context.get('duration') and not 0<=start<end<=context['duration']+.03:raise ValueError('Feedback outside selected video version')
    data=context.get('documents',{}).get('src/data.js') or {};offset=0;found=[]
    for ch in data.get('chapters',[]):
        left=max(start,offset);right=min(end,offset+ch['duration'])
        if left<right:found.append({'chapter':ch['id'],'video_version':context['version'],'chapter_start':left-offset,'chapter_end':right-offset,
            'shots':[s['id'] for s in ch['scenes'] if s['start']<right-offset and s['end']>left-offset],
            'source_hashes':{k:v['sha256'] for k,v in context['files'].items() if k.startswith('src/')}})
        offset+=ch['duration']
    return found
