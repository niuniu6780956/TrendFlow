"""Retain the original video, replace its speech once, retime and render locally."""
import argparse
import bisect
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import uuid

import imageio_ffmpeg

from trendflow.config import ROOT
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.voice import VoiceDirection, VoiceError, assemble_narration
from trendflow.captions import build_captions
from trendflow.render_bridge import RenderBridge, host_runtime
from trendflow.service import save,now
from trendflow.validation import validate_video

SOURCE_ID='8a30db3da6c34594badffc8e096f0a9f'
RUN=ROOT/'logs/minimax-revoice.json'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def compact(text):return re.sub(r'\s+','',text)


def timing_projection(segment):
    text='';units=[]
    for unit in segment['timestamps']:
        value=compact(unit['text']);text+=value;units.extend([unit]*len(value))
    if text!=compact(segment['text']):raise VoiceError('Original script and measured timing text differ; no guessed alignment')
    return text,units


def prepare():
    if RUN.exists():
        print(json.dumps(read(RUN),ensure_ascii=False));return
    old=ROOT/'workspaces'/SOURCE_ID
    tid=uuid.uuid4().hex;p=ROOT/'workspaces'/tid;p.mkdir()
    for folder in ('src','assets','storyboard'):
        shutil.copytree(old/folder,p/folder)
    for folder in ('requirements','narration','audio','out','logs','qa','tools'):(p/folder).mkdir()
    for name in ('brief.md','facts.md'):
        shutil.copy2(old/'requirements'/name,p/'requirements'/name)
    for name in ('script.md','direction.json'):
        shutil.copy2(old/'narration'/name,p/'narration'/name)
    spec=read(old/'requirements/request.json');spec.update(voice_provider='minimax',source_task_id=SOURCE_ID)
    save(p/'requirements/request.json',spec)
    save(p/'requirements/runtime.json',host_runtime())
    shutil.copy2(ROOT/'trendflow/render.mjs',p/'tools/render.mjs')
    shutil.copy2(ROOT/'trendflow/request_render.py',p/'tools/request_render.py')
    shutil.copy2(old/'audio/synthesize.py',p/'audio/synthesize.py')
    state={'id':tid,'source_task_id':SOURCE_ID,'state':'running','stage':'voice_generation','created_at':now(),
           'execution_mode':'trusted local speech replacement and existing fixed renderer','model_calls':0,'session_id':None}
    save(p/'task.json',state);save(RUN,{'task_id':tid,'workspace':str(p),'source_task_id':SOURCE_ID})
    print(json.dumps(read(RUN),ensure_ascii=False))


def synthesize():
    p=Path(read(RUN)['workspace'])
    if (p/'narration/production-ready.json').exists():print('Prepared MiniMax production voice exists; no request sent');return
    directions=[VoiceDirection(**s) for s in read(p/'narration/direction.json')]
    provider=MiniMaxProvider(ROOT/'.voice-cache'/p.name,allow_paid=True,character_budget=200)
    try:
        results=[provider.synthesize_segment(direction) for direction in directions]
        for i,result in enumerate(results):
            shutil.copy2(result['audio'],p/f'audio/minimax-{i}.mp3')
            save(p/f'narration/provider-{i}.json',{k:v for k,v in result.items() if k!='audio'})
        timing=assemble_narration(directions,results,p,imageio_ffmpeg.get_ffmpeg_exe())
        spec=read(p/'requirements/request.json')
        if timing['duration']>spec['duration']-1:
            raise VoiceError('New voice does not fit the original 39 seconds with a safe outro; audio cached, no truncation, speed-up or regeneration')
        caps=build_captions(p)
        ready={'provider':'minimax','voice_id':provider.voice_id,'model':provider.model,'actual_duration':timing['duration'],
               'audio_sha256':digest(p/'audio/narration.wav'),'direction_sha256':digest(p/'narration/direction.json')}
        save(p/'narration/production-ready.json',ready)
        save(p/'narration/voice-usage.json',{'provider':'minimax','voice_id':provider.voice_id,'model':provider.model,
             'submitted_characters':sum(len(s.text) for s in directions),'billed_characters':sum(r.get('billed_characters') or 0 for r in results),
             'production_synthesis_requests':len(results),'new_requests_this_invocation':sum(not r['cache_hit'] for r in results),
             'cache_hits':sum(r['cache_hit'] for r in results),'model_calls':0,'monetary_cost':None,
             'note':'Only production replacement speech; the earlier 22-character audition (34 billed characters) is recorded separately. No subscription purchase, no automatic retry.'})
        print(json.dumps({'voice_seconds':timing['duration'],'captions':len(caps),**read(p/'narration/voice-usage.json')},ensure_ascii=False,indent=2))
    finally:provider.client.close()


def retime():
    p=Path(read(RUN)['workspace']);old=ROOT/'workspaces'/SOURCE_ID
    original=(old/'src/timeline.js').read_text(encoding='utf-8')
    def exported(name):return json.loads(re.search(r'export const '+name+r'=(.*?);',original).group(1))
    old_events=exported('EVENTS');old_captions=exported('CAPTIONS');old_shots=exported('SHOTS')
    # Camera values are authored JS decimals (.66); decode through the trusted source literal.
    camera_text=re.search(r'export const CAMERA=(\[.*?\]);',original,re.S).group(1)
    old_camera=json.loads(re.sub(r'([,{])(t|x|z):',r'\1"\2":',re.sub(r':\.',':0.',camera_text)))
    old_seg=read(old/'narration/timeline.json')['segments'][0]
    new_seg=read(p/'narration/timeline.json')['segments'][0]
    old_text,old_units=timing_projection(old_seg);new_text,new_units=timing_projection(new_seg)
    if old_text!=new_text:raise VoiceError('Voice replacement changed the script')
    def boundary(t):
        candidates=[(abs(unit[edge]-t),new_units[i][edge]) for i,unit in enumerate(old_units) for edge in ('start','end')]
        distance,value=min(candidates)
        if distance>.003:raise VoiceError('Semantic timing anchor has no matching original provider boundary')
        return value
    anchors={0:0,39:39}
    for t in sorted(set([s['start'] for s in old_captions]+[s['end'] for s in old_captions]+list(old_events.values()))):
        if t>0:anchors[t]=boundary(t)
    pairs=[]
    for old_time,new_time in sorted(anchors.items()):
        if pairs and new_time<=pairs[-1][1]:
            if abs(new_time-pairs[-1][1])<.001:continue
            raise VoiceError('Measured semantic time mapping is not monotonic')
        pairs.append([old_time,new_time])
    def mapped(t):
        index=min(len(pairs)-2,max(0,bisect.bisect_right([v[0] for v in pairs],t)-1))
        a,b=pairs[index:index+2];return a[1]+(b[1]-a[1])*(t-a[0])/(b[0]-a[0])
    events={k:round(mapped(v),6) for k,v in old_events.items()}
    caps=read(p/'narration/captions.json')['captions']
    camera=[dict(c,t=round(mapped(c['t']),6)) for c in old_camera]
    shots=[dict(s,start=round(mapped(s['start']),6),end=round(mapped(s['end']),6)) for s in old_shots]
    timeline='\n'.join('export const '+name+'='+json.dumps(value,ensure_ascii=False)+';' for name,value in
        [('DUR',39),('CAPTIONS',caps),('EVENTS',events),('CAMERA',camera),('SHOTS',shots),
         ('LEGACY_EVENTS',old_events),('LEGACY_CAMERA',old_camera),('TIME_MAP',[[new,old] for old,new in pairs]),('HOLDS',[])])
    timeline+='''
export function visualTime(realTime){
 let a=TIME_MAP[0];
 for(const b of TIME_MAP.slice(1)){
  if(realTime<=b[0])return a[1]+(b[1]-a[1])*(realTime-a[0])/(b[0]-a[0]);
  a=b;
 }
 return a[1];
}
'''
    (p/'src/timeline.js').write_text(timeline,encoding='utf-8')
    motion=(old/'src/motion.js').read_text(encoding='utf-8')
    motion=motion.replace("EVENTS as E,CAMERA}","LEGACY_EVENTS as E,LEGACY_CAMERA as CAMERA,visualTime}")
    motion=motion.replace('window.render=t=>{','window.render=realTime=>{let t=visualTime(realTime);')
    motion=motion.replace('t>=s.start&&t<s.end','realTime>=s.start&&realTime<s.end').replace('C(t/DUR)','C(realTime/DUR)')
    (p/'src/motion.js').write_text(motion,encoding='utf-8')
    save(p/'narration/visual-retiming.json',{'source_task_id':SOURCE_ID,'old_to_new':pairs,'events':events,
        'method':'Monotonic piecewise time remapping through matched original/MiniMax measured provider boundaries; no invented word timing, no speech stretching.'})
    source=(old/'audio/synthesize.py').read_text(encoding='utf-8')
    cues=[mapped(t) for t in (5.468,10.82,15.151,21.862,28.154,36.874)]
    source=re.sub(r'cues=\[.*?\]','cues='+repr(cues),source)
    source=source.replace('t<36.874','t<'+str(read(p/'narration/timeline.json')['duration']))
    (p/'audio/synthesize.py').write_text(source,encoding='utf-8')
    subprocess.run([__import__('sys').executable,'audio/synthesize.py'],cwd=p,check=True,timeout=180)
    ff=imageio_ffmpeg.get_ffmpeg_exe()
    filters='[0:a]apad,atrim=0:39[v];[v]asplit=2[voice][key];[1:a]volume=0.65[music];[music][key]sidechaincompress=threshold=0.025:ratio=8:attack=15:release=250[ducked];[voice][ducked][2:a]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=7[mix]'
    subprocess.run([ff,'-v','error','-y','-i','audio/narration.wav','-i','audio/music.wav','-i','audio/sfx.wav',
                    '-filter_complex',filters,'-map','[mix]','-ar','48000','-ac','2','-c:a','pcm_s16le','audio/final.wav'],cwd=p,capture_output=True,check=True,timeout=90)
    (p/'qa/review_log.md').write_text('用户要求替换旧GPU视频配音；沿用原先自主直接导出授权。使用MiniMax实际语音与时间戳，保留旧版成片。画面沿用原设计，通过实测语音边界重排，字幕读真实时间，不重写解说稿、不拉伸语音。音乐和音效重新对齐并避让口播。主观听感待用户终审。\n',encoding='utf-8')
    (p/'storyboard/shots.md').write_text('# MiniMax替换版分镜\n\n'+json.dumps(shots,ensure_ascii=False,indent=2)+'\n\n统一时间轴 src/timeline.js；实测映射 narration/visual-retiming.json。\n',encoding='utf-8')
    state=read(p/'task.json');state.update(stage='retimed',updated_at=now());save(p/'task.json',state)
    print(json.dumps({'workspace':str(p),'mapped_events':events,'retiming_anchors':len(pairs)},ensure_ascii=False))


def render(mode):
    p=Path(read(RUN)['workspace']);state=read(p/'task.json');state.update(stage='rendering_'+mode,updated_at=now());save(p/'task.json',state)
    result=RenderBridge(p).render({'id':uuid.uuid4().hex,'mode':mode})
    if not result['passed']:raise RuntimeError('Render failed; see render-host.log')
    print(json.dumps(result,ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=['prepare','synthesize','retime','stills','final']);args=parser.parse_args()
    if args.phase=='prepare':prepare()
    elif args.phase=='synthesize':synthesize()
    elif args.phase=='retime':retime()
    else:render(args.phase)


if __name__=='__main__':main()
