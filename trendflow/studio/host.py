"""Deterministic host production operations; never labelled as Agent deliverables."""
import hashlib
import json
import shutil
import subprocess
import time
from dataclasses import asdict
from pathlib import Path
from ..config import ROOT
from ..gateway.config import atomic_json
from ..collaboration.artifacts import file_hash
from ..collaboration.store import digest
from ..agents.technical import prepare_technical_workspace
from ..render_bridge import host_runtime
from .app import ProductionBlocked


def synthesize(app,inputs):
    import httpx
    from urllib.request import getproxies
    from ..minimax_voice import MiniMaxProvider
    from ..voice import VoiceDirection,assemble_narration
    from ..captions import build_captions
    p=prepare_technical_workspace(app.workspace)
    script=app.load(inputs['script']);text=app.load(inputs['narration'])
    if '\n'.join(s['text'] for s in script['segments']).strip()!=text.strip():raise ProductionBlocked('Narration differs from frozen script')
    provider=MiniMaxProvider(app.root/'tts-cache',voice_id=app.config.voice_id,
        allow_paid=app.permissions[1],character_budget=len(text),request_budget=1,
        client=httpx.Client(timeout=120,follow_redirects=False,trust_env=False,proxy=getproxies().get('https')))
    started=time.monotonic()
    try:
        if provider.model!='speech-2.8-hd':raise ProductionBlocked('Configured TTS model changed')
        direction=VoiceDirection(text,pace=1.,pause_after_ms=0)
        preview={'script_sha256':app.artifacts.verify(app.pid,inputs['script'])[0]['content_hash'],
            'narration_sha256':app.artifacts.verify(app.pid,inputs['narration'])[0]['content_hash'],
            'payload_sha256':digest(provider.payload_for(direction)),'voice_id_sha256':hashlib.sha256(provider.voice_id.encode()).hexdigest(),
            'model':provider.model,'region':provider.region,'max_calls':1,'cost':'unknown','pace':1.,'automatic_retries':0}
        app.reserve('tts','tts',preview)
        result=provider.synthesize_segment(direction)
        timing=assemble_narration([direction],[result],p,host_runtime()['ffmpeg'])
        atomic_json(p/'narration/direction.json',{'text':text,'pace':1.})
        atomic_json(p/'narration/production-ready.json',{'provider':'minimax','model':provider.model,
            'voice_id_sha256':preview['voice_id_sha256'],'audio_sha256':file_hash(p/'audio/narration.wav'),
            'direction_sha256':file_hash(p/'narration/direction.json'),'actual_duration':timing['duration']})
        build_captions(p)
        measured={'duration':timing['duration'],'segments':[{'text':x['text'],'start':x['start'],'end':x['end']}
            for s in timing['segments'] for x in s['timestamps'] if x['end']>x['start']]}
        speech=app.register(measured,'speech_timeline','voice/measured',[inputs['script'],inputs['narration']])
        body=app.body();body['studio']['inputs']['speech']=speech
        body['studio']['tts']={'status':'completed','requests':1,'seconds':time.monotonic()-started,
            'duration':timing['duration'],'billed_characters':result.get('billed_characters'),
            'alignment_basis':result.get('alignment_basis'),'cost':'unknown','pace_changed':False,'speech_trimmed':False}
        app.store.put(app.pid,body)
        if timing['duration']>app.config.duration-1.5:
            raise ProductionBlocked('Actual voice exceeds requested video minus normal QA hold; no cutting, acceleration or second TTS')
    finally:provider.client.close()


def licensed_music():
    from ..music.library import AssetLibrary
    library=AssetLibrary()
    try:
        candidates=library.search(professional_only=True)
        eligible=[a for a in candidates if a.get('professional_eligible')]
        if not eligible:raise ProductionBlocked('No reviewed professional music asset')
        return library.get(eligible[0]['id'])
    finally:library.close()


def prepare_design(app):
    from ..music.engine import SkillAudioEngine,unify_timeline
    from ..music.service import MusicService
    p=prepare_technical_workspace(app.workspace);i=app.body()['studio']['inputs']
    runtime=host_runtime();ff=runtime['ffmpeg'];duration=app.config.duration
    board=app.load(i['board']);script=app.load(i['script']);timing=json.loads((p/'narration/timeline.json').read_text(encoding='utf8'))
    atomic_json(p/'requirements/request.json',{'width':app.config.width,'height':app.config.height,'fps':app.config.fps,'duration':duration})
    atomic_json(p/'requirements/runtime.json',runtime)
    (p/'requirements/brief.md').write_text(app.config.topic+'\n'+'\n'.join(app.config.requirements),encoding='utf8')
    (p/'narration/script.md').write_text(app.load(i['narration']),encoding='utf8')
    atomic_json(p/'storyboard/shots.json',board)
    (p/'storyboard/shots.md').write_text(json.dumps(board,ensure_ascii=False,indent=2),encoding='utf8')
    (p/'qa/review_log.md').write_text('Host rendering and normal narrated QA; independent Agent reports remain separate.\n',encoding='utf8')
    for filename in ('render.mjs','request_render.py'):shutil.copyfile(ROOT/'trendflow'/filename,p/'tools'/filename)
    # Discover an OFL font from the existing tracked runtime assets; never embed a
    # topic-specific C-stage project path in the production contract.
    fonts=[f for f in (ROOT/'output').glob('*/assets/fonts/NotoSansSC.ttf') if (f.parent/'OFL.txt').exists()]
    if not fonts:raise ProductionBlocked('Reviewed Noto Sans SC + OFL font required')
    shutil.copyfile(fonts[0],p/'assets/NotoSansSC.ttf');shutil.copyfile(fonts[0].parent/'OFL.txt',p/'assets/OFL.txt')
    asset=licensed_music()
    if file_hash(asset['absolute_path'])!=asset['sha256']:raise ProductionBlocked('Licensed music hash mismatch')
    # Select a real analyzed excerpt with enough duration; deterministic host
    # selection is explicitly recorded, never called a Music Director decision.
    meta=asset['metadata'];beats=meta.get('beats',[])
    clip_start=next((float(b) for b in beats if isinstance(b,(int,float)) and 8<=b<=30),0.)
    source=Path(asset['absolute_path'])
    subprocess.run([ff,'-v','error','-y','-ss',str(clip_start),'-i',str(source),'-t',str(duration),'-af',
        f'afade=t=in:d=0.15,afade=t=out:st={duration-1.4}:d=1.4','-ar','48000',str(p/'audio/music.wav')],check=True,capture_output=True,timeout=90)
    subprocess.run([ff,'-v','error','-y','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t',str(duration),str(p/'audio/sfx.wav')],check=True,capture_output=True,timeout=60)
    engine=SkillAudioEngine();(p/'music').mkdir(exist_ok=True)
    clock=app.load(i['speech'])
    engine.run(p,'narration',MusicService()._import_args(p,clock))
    imported=json.loads((p/'music/audio/narration.json').read_text(encoding='utf8'))
    imported.update(file='audio/narration.wav',audioSha256=file_hash(p/'audio/narration.wav'))
    imported['source']['file']='audio/narration.wav';atomic_json(p/'audio/narration.json',imported)
    detected=engine.beats(p,'audio/music.wav')
    atomic_json(p/'narration/music-timeline.json',unify_timeline(duration,detected,clock['segments'],[],board['shots']))
    engine.mix(p,duration=duration,bgm_gain=.25,sfx_gain=0,bgm_source='user')
    manifest={'source':'host_deterministic_tools_and_user_style','style':app.config.style,
        'music':{'sha256':asset['sha256'],'name':meta.get('name'),'author':meta.get('author'),
            'license':meta.get('license_name'),'source_url':meta.get('source_url'),'clip_start':clip_start},
        'font':{'sha256':file_hash(p/'assets/NotoSansSC.ttf'),'license':'OFL-1.1'},
        'voice_duration':timing['duration'],'video_duration':duration,'facts_not_changed':True,
        'not_agent_deliverables':['art_director','motion_designer','music_director','voice_director','sound_designer']}
    atomic_json(p/'assets/provenance.json',manifest)
    app.update(host_design=manifest)
