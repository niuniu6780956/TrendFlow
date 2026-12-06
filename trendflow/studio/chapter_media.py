"""Sample-accurate reused narration, trusted chapter rendering and bounded concat."""
from ..controlled_process import run as controlled_run
import asyncio
import copy as pycopy
import json
import shutil
import subprocess
import wave
from pathlib import Path
from uuid import uuid4
from ..config import ROOT
from ..gateway.config import atomic_json
from ..collaboration.artifacts import file_hash
from ..collaboration.store import digest
from ..render_bridge import host_runtime
from ..agents.technical import prepare_technical_workspace
from ..resource_gate import HeavyWorkGate
from .imports import document
from .components import generate
from .matching import match_shots


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def chapter_fingerprint():
    import inspect
    return digest([inspect.getsource(f) for f in (prepare_chapter,prepare_audio,copy)])
def copy(ref,target):
    source=ref.verify();target=Path(target);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)


def prepare_chapter(app,ch,p,offset):
    runtime=host_runtime();spec={k:getattr(app.config,k) for k in ('width','height','fps')};spec['duration']=ch.duration
    atomic_json(p/'requirements/request.json',spec);atomic_json(p/'requirements/runtime.json',runtime)
    (p/'requirements/brief.md').write_text(app.config.topic+'\n工程夹具：复用已有真实旁白；不是全新多Agent生产成片。',encoding='utf8')
    (p/'qa/review_log.md').write_text('Original narrated QA; host components and rendering, no new Agent calls.\n',encoding='utf8')
    for name in ('render.mjs','request_render.py'):shutil.copyfile(ROOT/'trendflow'/name,p/'tools'/name)
    mapping={'voice':'audio/narration.wav','timeline':'narration/timeline.json','captions':'narration/captions.json',
        'narration':'narration/script.md','voice_receipt':'narration/production-ready.json'}
    for name,target in mapping.items():copy(ch.files[name],p/target)
    from ..captions import srt_time
    caps=read(p/'narration/captions.json')['captions']
    (p/'narration/captions.srt').write_text('\n\n'.join(f"{i+1}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}" for i,c in enumerate(caps))+'\n',encoding='utf8')
    plan=app.chapter_plan(ch)
    matching={'matches':[],'gaps':[]}
    if app.memory:
        used={}
        for item in app.state()['chapters'].values():
            for match in item.get('matching',{}).get('matches',[]):
                if match['selected']:used[match['selected']['id']]=used.get(match['selected']['id'],0)+1
        previous=app.state()['chapters'].get(ch.id)
        matching=pycopy.deepcopy(previous['matching']) if previous else match_shots(app.memory,plan,project_id=app.pid,fixture=app.manifest.fixture,used=used)
        for scene,match in zip(plan['scenes'],matching['matches']):
            match['applied']=False
            override=app.state()['revisions'].get(ch.id,{}).get('assets',{}).get(scene['id'])
            if override:
                replacement,_=app.memory.file(override['id'],override['version'])
                match['selected']={'id':replacement['id'],'version':replacement['version'],'sha256':replacement['sha256'],'selection_score':0}
                match['reason']='Explicit scoped user asset replacement; current license verified'
            selected=match['selected']
            if selected:
                a,source=app.memory.file(selected['id'],selected['version'])
                if source.suffix.lower() in ('.png','.jpg','.jpeg','.svg','.webp') and scene['component']=='image_motion':
                    filename='asset-'+a['id']+source.suffix.lower()
                    app.memory.materialize(a['id'],p/'assets'/filename,version=a['version'],production=not app.manifest.fixture,project=app.pid,chapter=ch.id,task=scene['id'])
                    scene.setdefault('params',{})['image']='/assets/'+filename
                    match['applied']=True
    fonts=list((ROOT/'output').glob('*/assets/fonts/NotoSansSC.ttf'))
    font=next((f for f in fonts if (f.parent/'OFL.txt').is_file()),None)
    if font is None:raise ValueError('Existing licensed Noto font missing')
    shutil.copyfile(font,p/'assets/NotoSansSC.ttf');shutil.copyfile(font.parent/'OFL.txt',p/'assets/OFL.txt')
    atomic_json(p/'storyboard/source-original.json',document(ch.files['board']))
    board={'shots':[{'id':s['id'],'start':s['start'],'end':s['end'],'subject':s['text'],'component':s['component'],
        'source':'host component fixture layout; not a new formal Agent storyboard'} for s in plan['scenes']]}
    if app.manifest.entry_stage=='source':board=document(ch.files['board'])
    atomic_json(p/'storyboard/shots.json',board);(p/'storyboard/shots.md').write_text(json.dumps(board,ensure_ascii=False,indent=2),encoding='utf8')
    audio=prepare_audio(app,ch,p,offset)
    atomic_json(p/'assets/selection.json',matching)
    if app.manifest.entry_stage=='source':
        for relative,ref in ch.source_files.items():copy(ref,p/relative)
    else:generate(p,app.config,[plan],app.manifest.creative_brief,fixture=app.manifest.fixture,approved=app.component_approval_valid(ch))
    atomic_json(p/'assets/provenance.json',{'matching':matching,'audio':audio,'font_sha256':file_hash(font),
        'font_license':'OFL-1.1','source_original_board_sha256':ch.files['board'].sha256,'chapter_offset':offset,
        'new_TTS':0,'model_requests':0,'fixture':app.manifest.fixture,'formal_source_agent':False})
    atomic_json(p/'requirements/chapter-plan.json',plan)
    return matching


def prepare_audio(app,ch,p,offset):
    from ..music.library import AssetLibrary
    from ..music.engine import SkillAudioEngine
    from ..music.service import MusicService
    library=AssetLibrary()
    try:
        tracks=library.search(professional_only=True)
        tracks=[a for a in tracks if a['metadata'].get('duration_seconds',0)>=app.config.duration+16]
        choice=app.state().get('music_choice')
        if choice:
            music=next((a for a in tracks if a['sha256']==choice['sha256']),None)
            if choice.get('creative_id'):
                current,_=app.memory.file(choice['creative_id'])
                if current['metadata']['rights']!='allowed' or current['metadata']['lifecycle']!='active':raise ValueError('Selected music authorization changed')
        else:
            ranked=app.memory.search(app.config.topic+' 专业音乐',kind='audio',production=True,mode='hybrid',limit=5) if app.memory else []
            selected=next((r for r in ranked if any(a['sha256']==r['sha256'] for a in tracks)),None)
            music=next((a for a in tracks if selected and a['sha256']==selected['sha256']),tracks[0] if tracks else None)
            if music:app.update(music_choice={'sha256':music['sha256'],'creative_id':selected['id'] if selected else None,
                'selection_score':selected['score'] if selected else None,'reason':'creative preference ranking + original verified professional catalog' if selected else 'existing verified catalog; no compatible creative candidate',
                'source_clip_start':16,'shared_project_clock':True})
        if not music:raise ValueError('No licensed music long enough for a continuous project bed')
    finally:library.close()
    ff=host_runtime()['ffmpeg'];start=16+offset;duration=ch.duration
    filters=f'atrim=duration={duration}'
    if offset==0:filters+=',afade=t=in:d=0.25'
    if abs(offset+duration-app.config.duration)<.01:filters+=f',afade=t=out:st={duration-1.5}:d=1.5'
    controlled_run([ff,'-v','error','-y','-ss',str(start),'-i',music['absolute_path'],'-t',str(duration),'-af',filters,'-ar','48000',str(p/'audio/music.wav')],capture_output=True,check=True,timeout=90)
    controlled_run([ff,'-v','error','-y','-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t',str(duration),str(p/'audio/sfx.wav')],capture_output=True,check=True,timeout=60)
    timing=read(p/'narration/timeline.json');clock={'duration':timing['duration'],'segments':[{'start':u['start'],'end':u['end'],'text':u['text']} for s in timing['segments'] for u in s['timestamps']]}
    engine=SkillAudioEngine();(p/'music').mkdir(exist_ok=True)
    engine.run(p,'narration',MusicService()._import_args(p,clock))
    imported=read(p/'music/audio/narration.json');imported.update(file='audio/narration.wav',audioSha256=file_hash(p/'audio/narration.wav'));imported['source']['file']='audio/narration.wav';atomic_json(p/'audio/narration.json',imported)
    engine.mix(p,duration=duration,bgm_gain=.25,sfx_gain=0,bgm_source='user')
    # Leave additional measured AAC/inter-sample headroom; preserve locked voice.
    tmp=p/'audio/final-headroom.wav'
    before=file_hash(p/'audio/final.wav')
    shutil.copyfile(p/'audio/mix.json',p/'audio/mix-pre-master.json')
    controlled_run([ff,'-v','error','-y','-i',str(p/'audio/final.wav'),'-af',f'volume=-1dB,afade=t=in:d=0.008,afade=t=out:st={duration-.008}:d=0.008',str(tmp)],capture_output=True,check=True,timeout=60)
    tmp.replace(p/'audio/final.wav')
    receipt=read(p/'audio/mix.json');receipt.update(pre_master_sha256=before,audioSha256=file_hash(p/'audio/final.wav'),post_master_gain_db=-1,chapter_seam_fade_seconds=.008)
    atomic_json(p/'audio/mix.json',receipt)
    return {'music_sha256':music['sha256'],'source_url':music['metadata']['source_url'],'license':music['metadata']['license_name'],
        'source_clip_start':start,'source_clip_end':start+duration,'shared_music_clock':True,'voice_sha256':file_hash(p/'audio/narration.wav'),
        'voice_duration':timing['duration'],'voice_speed_changed':False,'voice_trimmed':False,'master_headroom_gain_db':-1}


def assemble_clocks(app,p):
    timing={'duration':0.,'segments':[],'timing_source':'original provider timestamps + actual PCM samples + explicit chapter holds'}
    captions=[];shots=[];plans=[];offset=0.;texts=[];raw=bytearray();music_segments=[]
    # Audio only is streamed; frames are never gathered into project memory.
    with wave.open(str(p/'audio/narration.wav'),'wb') as voice:
        voice.setparams((1,2,48000,0,'NONE','not compressed'))
        for index,ch in enumerate(app.manifest.chapters):
            w=Path(app.state()['chapters'][ch.id]['workspace']);local=read(w/'narration/timeline.json')
            if (w/'audio/music.wav').is_file():music_segments.append({'chapter':ch.id,'start':offset,'end':offset+ch.duration,'sha256':file_hash(w/'audio/music.wav'),'source':'actual chapter music PCM, mixed into final audio'})
            for s in local['segments']:
                s=copy_module(s);s['start']+=offset;s['end']+=offset
                for u in s['timestamps']:u['start']+=offset;u['end']+=offset
                timing['segments'].append(s)
            with wave.open(str(w/'audio/narration.wav'),'rb') as src:
                while chunk:=src.readframes(48000):voice.writeframes(chunk)
            if index<len(app.manifest.chapters)-1:
                silence=round((ch.duration-local['duration'])*48000)
                while silence:
                    count=min(silence,48000);voice.writeframes(b'\0'*(count*2));silence-=count
            for c in read(w/'narration/captions.json')['captions']:
                c=dict(c,source_caption_id=c['id'],chapter=ch.id,id=len(captions)+1,start=c['start']+offset,end=c['end']+offset);captions.append(c)
            for s in read(w/'storyboard/shots.json')['shots']:shots.append(dict(s,id=ch.id+'_'+s['id'],start=s['start']+offset,end=s['end']+offset))
            plan=read(w/'requirements/chapter-plan.json');plans.append(plan);texts.append((w/'narration/script.md').read_text(encoding='utf8'))
            offset+=ch.duration;timing['duration']=offset-ch.duration+local['duration']
            for f in (w/'assets').glob('*'):
                if f.is_file() and f.suffix in ('.ttf','.txt','.svg','.png','.jpg','.webp'):
                    dest=p/'assets'/f.name
                    if dest.exists() and file_hash(dest)!=file_hash(f):raise ValueError('Chapter asset namespace conflict')
                    shutil.copyfile(f,dest)
    with wave.open(str(p/'audio/final.wav'),'wb') as dest:
        dest.setparams((2,2,48000,0,'NONE','not compressed'))
        for ch in app.manifest.chapters:
            source=Path(app.state()['chapters'][ch.id]['workspace'])/'audio/final.wav'
            with wave.open(str(source),'rb') as src:
                if (src.getnchannels(),src.getsampwidth(),src.getframerate())!=(2,2,48000):raise ValueError('Mixed chapter audio PCM format mismatch')
                if abs(src.getnframes()/48000-ch.duration)>.03:raise ValueError('Mixed chapter audio does not match measured chapter clock')
                while chunk:=src.readframes(48000):dest.writeframes(chunk)
    from ..captions import srt_time
    atomic_json(p/'narration/timeline.json',timing);atomic_json(p/'narration/captions.json',{'captions':captions,'source':['original provider boundaries; chapter offsets only']})
    atomic_json(p/'audio/music-timeline.json',{'segments':music_segments,'measured_source':'actual chapter PCM files, not a waveform estimate'})
    (p/'narration/captions.srt').write_text('\n\n'.join(f"{i+1}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}" for i,c in enumerate(captions))+'\n',encoding='utf8')
    text='\n'.join(texts);(p/'narration/script.md').write_text(text,encoding='utf8');atomic_json(p/'narration/direction.json',{'text':text,'pace':1,'source':'existing narration reused, no TTS'})
    original_models={document(ch.files['voice_receipt']).get('model','user_provided_unknown') for ch in app.manifest.chapters}
    atomic_json(p/'narration/production-ready.json',{'provider':'reused_original_locked_pcm_with_explicit_holds','model':next(iter(original_models)) if len(original_models)==1 else 'mixed_original_sources',
        'audio_sha256':file_hash(p/'audio/narration.wav'),'direction_sha256':file_hash(p/'narration/direction.json'),'actual_duration':timing['duration'],'new_TTS_calls':0})
    atomic_json(p/'storyboard/shots.json',{'shots':shots});(p/'storyboard/shots.md').write_text(json.dumps(shots,ensure_ascii=False),encoding='utf8')
    return plans,offset


def copy_module(value):return pycopy.deepcopy(value)


async def compose_project(app):
    chapters=[app.state()['chapters'][ch.id] for ch in app.manifest.chapters]
    import inspect
    signature=digest({'timeline_evidence_schema':1,'chapters':[(c['key'],c['files']['out/final.mp4']) for c in chapters],'fps':app.config.fps,'brief':app.manifest.creative_brief.signature,
        'composition_code':digest([inspect.getsource(f) for f in (compose_project,assemble_clocks,copy_module)])})
    previous=app.state().get('delivery')
    if previous and previous['composition_key']==signature:
        if file_hash(previous['video_path'])!=previous['video_sha256']:raise ValueError('Cached composition changed')
        app.event('composition_cache_hit','全局合成缓存已核对，不重复编码。');return previous
    version=len(app.state()['composition_versions'])+1;p=prepare_technical_workspace(app.root/'compositions'/f'v{version}-{signature[:10]}')
    spec={'width':app.config.width,'height':app.config.height,'fps':app.config.fps,'duration':app.config.duration}
    atomic_json(p/'requirements/request.json',spec);atomic_json(p/'requirements/runtime.json',host_runtime())
    (p/'requirements/brief.md').write_text(app.config.topic+'\nMulti-chapter engineering fixture; repeated existing voice, not a new Agent production.',encoding='utf8')
    (p/'qa/review_log.md').write_text('Host chapter composition; professional release gates remain open.',encoding='utf8')
    plans,actual_duration=assemble_clocks(app,p)
    pre=p/'audio/final-pre-master.wav';shutil.copyfile(p/'audio/final.wav',pre)
    controlled_run([host_runtime()['ffmpeg'],'-v','error','-y','-i',str(pre),'-af','loudnorm=I=-14:TP=-4.5:LRA=7','-ar','48000','-c:a','pcm_s16le',str(p/'audio/final.wav')],capture_output=True,check=True,timeout=180)
    atomic_json(p/'audio/global-mastering.json',{'source_sha256':file_hash(pre),'output_sha256':file_hash(p/'audio/final.wav'),
        'filter':'loudnorm=I=-14:TP=-4.5:LRA=7','reason':'measured AAC overshoot, original final decode thresholds unchanged','locked_narration_changed':False})
    if abs(actual_duration-app.config.duration)>1/app.config.fps:raise ValueError('Global timeline duration mismatch')
    if app.manifest.entry_stage=='source':
        for ch in app.manifest.chapters:
            shutil.copytree(Path(app.state()['chapters'][ch.id]['workspace'])/'src',p/'src'/ch.id,dirs_exist_ok=True)
        (p/'src/index.html').write_text('<!doctype html><meta charset="utf-8"><p>Chapter source manifest: source is retained under each chapter ID; no combined page claimed.</p>',encoding='utf8')
    else:generate(p,app.config,plans,app.manifest.creative_brief,fixture=app.manifest.fixture,approved=all(app.component_approval_valid(ch) for ch in app.manifest.chapters))
    files=[Path(c['workspace'])/'out/final.mp4' for c in chapters]
    listing=p/'requirements/concat.txt'
    listing.write_text('\n'.join("file '"+str(f.resolve()).replace('\\','/').replace("'","'\\''")+"'" for f in files)+'\n',encoding='utf8')
    ff=host_runtime()['ffmpeg'];cmd=[ff,'-v','error','-y','-f','concat','-safe','0','-i',str(listing),'-i',str(p/'audio/final.wav'),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k','-t',str(actual_duration),'-movflags','+faststart',str(p/'out/final.mp4')]
    def encode():
        with HeavyWorkGate('chapter-compose'):
            old=p/'out/final.mp4'
            if old.exists():
                history=p/'out/render-history'/file_hash(old);history.mkdir(parents=True,exist_ok=True);shutil.copyfile(old,history/'final.mp4')
            result=controlled_run(cmd,capture_output=True,timeout=600)
            (p/'logs/compose.log').write_bytes(result.stderr)
            if result.returncode:raise ValueError('FFmpeg chapter concatenation failed')
    await asyncio.to_thread(encode)
    # Poster and browser geometry use the same component state at global times.
    from PIL import Image
    controlled_run([ff,'-v','error','-y','-ss',str(actual_duration*.4),'-i',str(p/'out/final.mp4'),'-frames:v','1',str(p/'out/poster.png')],capture_output=True,check=True,timeout=30)
    from ..production.reviewer import technical_review,contact_sheets
    if actual_duration<=60 and app.manifest.entry_stage!='source':
        qa,page=await asyncio.to_thread(technical_review,p,'global-qa');await asyncio.to_thread(contact_sheets,p,'global-qa',page)
    else:
        from ..validation import validate_video
        base=await asyncio.to_thread(validate_video,p,spec,ff)
        from ..production.reviewer import timeline_checks
        checks={**base['checks'],**timeline_checks(read(p/'narration/timeline.json'),read(p/'narration/captions.json')['captions'],read(p/'storyboard/shots.json')['shots'],actual_duration),
            'per_chapter_narrated_qa':all(c['qa']['passed'] for c in chapters)}
        if actual_duration<=60:
            from tools.qa_narrated_video import check_narrated_video
            mix=await asyncio.to_thread(check_narrated_video,p);checks['decoded_narration_and_mix_consistency']=mix['passed']
        qa={'passed':all(checks.values()),'checks':checks,
            'scope':'full streaming decode + normal per-chapter narrated QA; global professional review remains pending',
            'limitations':['No whole-video frame array allocated; independent global perceptual/audio seam review is still required']}
        atomic_json(p/'qa/global-qa/technical-review.json',qa)
    if not qa['passed']:raise ValueError('Global normal technical QA failed; video retained as unverified candidate')
    with wave.open(str(p/'audio/final.wav'),'rb') as mixed:
        seam=[]
        for ch in chapters[1:]:
            frame=round(ch['offset']*48000);mixed.setpos(max(0,frame-1));samples=mixed.readframes(2)
            import struct
            values=struct.unpack('<hhhh',samples);seam.append({'at':ch['offset'],'max_channel_step':max(abs(values[2]-values[0]),abs(values[3]-values[1]))/32768,
                'music_policy':'shared source clip clock +8ms seam fades; no narration rate change'})
    atomic_json(p/'qa/audio-seams.json',{'boundaries':seam,'subjective_listening':'not inferred from measurements'})
    parents=[c['video_artifact'] for c in chapters]
    record=app.artifacts.register(app.pid,p/'out/final.mp4','video',slot='project/video',creator_role='host_chapter_composition',parents=parents,validated=True)
    result={'version':version,'composition_key':signature,'workspace':str(p),'video_path':str(p/'out/final.mp4'),'video_sha256':record['content_hash'],
        'duration':actual_duration,'width':app.config.width,'height':app.config.height,'fps':app.config.fps,'qa':qa,
        'subtitle_path':str(p/'narration/captions.srt'),'chapter_offsets':[c['offset'] for c in chapters],'fixture':app.manifest.fixture,
        'formal_agents_executed':0,'professional_review':'not_executed','publication':'blocked'}
    atomic_json(p/'requirements/composition.json',result)
    app.update(composition_versions=[*app.state()['composition_versions'],result])
    app.event('project_composed','真实多章节MP4已合成并完成技术QA，仍为工程夹具候选。',version=version,duration=actual_duration)
    return result
