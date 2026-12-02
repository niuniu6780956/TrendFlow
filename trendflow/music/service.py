"""Original / Library / Hybrid orchestration, using existing Skill DSP."""
import asyncio,json,shutil,subprocess,hashlib
from pathlib import Path
from ..config import ROOT
from ..service import save
from ..news.editorial_agent import parse_json
from .engine import SkillAudioEngine,read,sha,unify_timeline
from .library import AssetLibrary
from .score import write_score


def direction_prompt(topic,timing,mode,assets,*,original_engine='native'):
    duration=timing['duration']
    prompt='''Create a content-specific soundtrack plan as JSON data, no tools/code/network. Library mode uses supplied professional external BGM and sparse native SFX only. Voice timing is authoritative. Select a groove, harmonic mode, motif, palette, dramatic arc and silence positions that fit the actual topic; do not default to120BPM four-on-floor or Am-F-C-G. Prefer quiet speech support over dense melody. Return {"mode":"requested mode","asset_id":"id or null","selection_reason":"specific reason","original":SCORE or null,"sfx":SCORE}. For original mode original required, no asset; library mode asset required, original null; hybrid mode BOTH asset and original required. Choose only eligible provided local asset IDs; no downloading and no fabricated license. A library track is preexisting audio; do not change its pitch or speech rate. New score data cannot include executable instructions.
SCORE={"engine":"native","bpm":40..180,"direction":"key/meter/groove/orchestration intent, distinct from past work","arc":[{"start":0,"end":seconds,"intent":"narrative dynamics"}],"tracks":[{"name":"id","instrument":"instrument","gain":0..1,"parameters":{},"events":[{"at":seconds,"duration":seconds,"notes":["D3"],"velocity":0..1,"pan":-1..1}]}]}. Use explicit seconds, at most180 notes, no more8 tracks. Native instruments kick/snare/hat/rim/shaker/bass/sub/pad/keys/organ/pluck/mallet/lead/bell/click/tick/pop/blip/whoosh/swipe/ambience. Only simple known options cutoff/decay/attack/release/material/bright/kind/amount; prefer defaults. Harmony pad/keys/organ need chord notes, pitched sounds need valid C0..B7 names. Sfx should be sparse, use exact supplied real semantic anchor times (never imagined word timings), no every-beat impacts. Speech must not be truncated, shifted or regenerated. There is no fixed score template. For a hybrid bed keep original layer sparse so it complements, not competes with, local library music.'''
    prompt+='\nFor library/hybrid choose from the real audio Top5 and one of its actual excerpt_options. Return clip:{start,end,reason}. The selected interval must exactly match an option. Do not default to0, invent a climax or create BGM when mode is library. Native/Tone is for sparse SFX only in library mode.'
    if original_engine=='tone':prompt+='\nOriginal music engine override: original SCORE.engine must be tone; use only Synth/FMSynth/AMSynth/MonoSynth/MembraneSynth/MetalSynth, parameters cutoff/attack/decay/release; no overlapping notes of same pitch per track. The separate sfx SCORE remains native. No downloaded samples or stochastic sounds.'
    elif original_engine!='native':raise ValueError('Unknown original music engine')
    return prompt+json.dumps({'topic':topic,'requested_mode':mode,'duration':duration,'real_speech':timing,'eligible_local_assets':assets},ensure_ascii=False)


def validate_mode(plan,mode,available):
    if mode not in ('original','library','hybrid') or plan.get('mode')!=mode:raise ValueError('Music mode mismatch; no silent substitution')
    if mode in ('library','hybrid') and plan.get('asset_id') not in available:raise ValueError('Requested licensed local asset is unavailable')
    if mode in ('original','hybrid') and not plan.get('original'):raise ValueError('Requested mode requires authored original score')
    if mode=='library' and plan.get('original'):raise ValueError('Library mode cannot silently become original')
    if mode=='original' and plan.get('asset_id'):raise ValueError('Original mode cannot silently include library audio')
    if not plan.get('sfx') or not plan.get('selection_reason'):raise ValueError('Music needs explicit sound-design and selection evidence')


class MusicService:
    def __init__(self,library_root=None):self.library_root=library_root
    def candidates(self,*,professional_only=None,target_platform=None):
        library=AssetLibrary(self.library_root)
        config=read(ROOT/'config/music.json')
        if professional_only is None:professional_only=config.get('professional_bgm_required',True)
        try:return library.search(moods=['curious','restrained'],genres=['knowledge-explainer'],limit=5,professional_only=professional_only,target_platform=target_platform or config.get('default_target_platform','local_preview'))
        finally:library.close()
    async def prepare(self,workspace,topic,model,*,mode=None):
        p=Path(workspace).resolve();duration=read(p/'requirements/request.json')['duration']
        config=read(ROOT/'config/music.json')
        mode=mode or config['default_mode']
        if not 0<duration<=config['max_music_duration_seconds']:raise ValueError('Music duration exceeds bounded MVP; no unbounded offline buffers')
        candidates=self.candidates()
        if mode in ('library','hybrid') and not candidates:raise ValueError('BLOCKED: no professional external BGM with source, license and target-platform evidence. Manual import required; old code music cannot substitute.')
        timing=read(p/'narration/timeline.json');prosody=read(p/'narration/prosody.json');clock={**timing,'duration':duration,'semantic_events':[event for segment in prosody['segments'] for event in segment.get('suggested_animation_events',[])]}
        shortlist=None
        if mode in ('library','hybrid'):
            from .director import MusicDirector,MusicRequirements,creative_director_prompt
            requirements_path=p/'narration/creative-music-requirements.json'
            if requirements_path.exists():requirements=MusicRequirements.model_validate(read(requirements_path))
            else:
                requirements=MusicRequirements.model_validate(parse_json(await model('creative-music-requirements',creative_director_prompt(topic,''.join(s['text'] for s in timing['segments']),'Chinese technology knowledge audience','production')+'\nProduction duration override: duration must equal'+str(duration)+'seconds. Select a suitable narrative_focus_time within that actual duration.')))
                save(requirements_path,requirements.model_dump(mode='json'))
            if abs(requirements.duration-duration)>.02:raise ValueError('Music requirement duration differs from actual video; review cache before rebuilding')
            shortlist=MusicDirector(self.library_root).shortlist(requirements);save(p/'narration/music-top5.json',shortlist)
            if not shortlist['top5']:raise ValueError('BLOCKED: professional assets lack enough real audio analysis; run music analyze before composition')
            allowed={row['asset_id'] for row in shortlist['top5']};candidates=[a for a in candidates if a['id'] in allowed]
        path=p/'narration/music-plan.json'
        if path.exists():plan=read(path)
        else:
            plan=parse_json(await model('music-direction',direction_prompt(topic,clock,mode,[{'id':a['id'],'name':a['metadata']['name'],'bpm':a['metadata']['bpm'],'moods':a['metadata']['moods'],'genres':a['metadata']['genres'],'license':a['metadata']['license_name']} for a in candidates],original_engine=config.get('original_engine','native'))+'\nReal analyzed Top5:'+json.dumps(shortlist,ensure_ascii=False)))
            validate_mode(plan,mode,{a['id'] for a in candidates});save(path,plan)
        validate_mode(plan,mode,{a['id'] for a in candidates})
        if shortlist:
            item=next((row for row in shortlist['top5'] if row['asset_id']==plan['asset_id']),None);clip=plan.get('clip',{})
            if not item or not any(abs(c['start']-clip.get('start',-999))<.002 and abs(c['end']-clip.get('end',-999))<.002 for c in item['excerpt_options']):raise ValueError('Selected music excerpt is not supported by actual audio analysis')
        return await asyncio.to_thread(self.build,p,plan,duration,clock,candidates)
    def build(self,p,plan,duration,clock,candidates):
        validate_mode(plan,plan['mode'],{a['id'] for a in candidates})
        engine=SkillAudioEngine();(p/'music').mkdir(exist_ok=True);music=p/'music'
        ready=p/'narration/music-ready.json'
        fingerprint=hashlib.sha256(json.dumps({'plan':plan,'duration':duration,'clock':clock,'voice_sha256':sha(p/'audio/narration.wav'),
            'asset':[(a['id'],a['sha256'],a['metadata']['evidence_sha256']) for a in candidates if a['id']==plan.get('asset_id')]},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if ready.exists():
            cached=read(ready)
            if cached.get('input_sha256')==fingerprint and all((p/item['path']).is_file() and sha(p/item['path'])==item['sha256'] for item in cached['files']):return cached
        engine.run(p,'narration',self._import_args(p,clock))
        imported=read(music/'audio/narration.json')
        imported.update(file='audio/narration.wav',audioSha256=sha(p/'audio/narration.wav'),normalization_note='Skill validated a normalized copy; mixing retains the unchanged original provider WAV and its measured segment boundaries.')
        imported['source']['file']='audio/narration.wav'
        save(p/'audio/narration.json',imported)
        assets=[];mode=plan['mode']
        if mode in ('library','hybrid'):
            asset=next(a for a in candidates if a['id']==plan['asset_id']);assets=[asset]
            library=AssetLibrary(self.library_root)
            try:asset=library.get(asset['id'])
            finally:library.close()
            if not asset['professional_eligible']:raise ValueError('BLOCKED: library/hybrid BGM must be a reviewed professional external track, not old code-generated music')
            shutil.copy2(asset['absolute_path'],p/'audio/library-source.wav')
            ff=engine.runtime['ffmpeg']
            clip=plan.get('clip')
            if not clip or not isinstance(clip.get('start'),(int,float)) or not isinstance(clip.get('end'),(int,float)) or not 0<=clip['start']<clip['end'] or abs(clip['end']-clip['start']-duration)>.02 or not clip.get('reason'):
                raise ValueError('Music Director must select an actual analyzed excerpt and state its basis, not default to the first15s')
            dip=plan.get('narrative_music_dip');dip_filter=''
            if dip:
                if not 0<=dip['start']<dip['end']<=duration or not -24<=dip['gain_db']<=0:raise ValueError('Invalid bounded narrative music dip')
                dip_filter=f",volume={dip['gain_db']}dB:enable='between(t,{dip['start']},{dip['end']})'"
            subprocess.run([ff,'-v','error','-y','-ss',str(clip['start']),'-i',str(p/'audio/library-source.wav'),'-af',f'atrim=duration={duration},afade=t=in:d=0.15,afade=t=out:st={max(0,duration-1.4)}:d=1.4'+dip_filter,str(p/'audio/library-bed.wav')],capture_output=True,check=True)
        if mode in ('original','hybrid'):
            filename='original.tone.js' if plan['original']['engine']=='tone' else 'original.mjs'
            write_score(music,plan['original'],duration,filename=filename);engine.build(p,'music/'+filename,'audio/original-music.wav')
        if mode=='original':shutil.copy2(p/'audio/original-music.wav',p/'audio/music.wav')
        elif mode=='library':shutil.copy2(p/'audio/library-bed.wav',p/'audio/music.wav')
        else:
            (music/'hybrid.mjs').write_text('export const DUR='+str(duration)+';export default S=>{S.bus("licensed",{gain:.72}).add(S.load("audio/library-bed.wav"),0);S.bus("original",{gain:.28}).add(S.load("audio/original-music.wav"),0);};',encoding='utf-8')
            engine.build(p,'music/hybrid.mjs','audio/music.wav')
        write_score(music,plan['sfx'],duration,filename='sfx.mjs');engine.build(p,'music/sfx.mjs','audio/sfx.wav')
        beats=engine.beats(p,'audio/music.wav');unified=unify_timeline(duration,beats,clock['segments'],clock.get('semantic_events',[]),[])
        save(p/'narration/music-timeline.json',unified)
        (p/'src/music-timeline.js').write_text('export const MUSIC_TIMELINE='+json.dumps(unified,ensure_ascii=False)+';',encoding='utf-8')
        engine.mix(p,duration=duration,bgm_gain=.35,sfx_gain=.22,bgm_source='ai' if mode=='original' else 'user')
        result={'mode':mode,'input_sha256':fingerprint,'selection_reason':plan['selection_reason'],'licensed_assets':assets,'files':[{'path':'audio/'+name,'sha256':sha(p/'audio'/name)} for name in ('music.wav','sfx.wav','final.wav')],
            'voice_source_sha256':sha(p/'audio/narration.wav'),'unified_timeline':'narration/music-timeline.json','no_voice_regeneration':True,'renderer':'Motion Showreel native/Tone audio and narration mixing','listening_verdict':'requires_user_audition'}
        save(ready,result);return result
    def _import_args(self,p,clock):
        timestamps=p/'narration/skill-timestamps.json'
        save(timestamps,[{'id':f's{i}','text':s['text'],'start':s['start'],'end':s['end']} for i,s in enumerate(clock['segments'])])
        # Import to a separate project to avoid replacing the locked original
        # mono narration.wav used by the existing provider/hash contract.
        stage=p/'music';stage.mkdir(exist_ok=True)
        return ['import',str(stage),'--audio',str(p/'audio/narration.wav'),'--timestamps',str(timestamps)]
