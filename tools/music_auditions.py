"""Actual A/B/C15s comparisons using existing speech, Skill music and renderer."""
import asyncio,json,math,shutil,subprocess,uuid
from pathlib import Path
from trendflow.config import ROOT,Settings
from trendflow.service import save,now
from trendflow.app_server import CodexAppServerExecutor
from trendflow.news.editorial_agent import parse_json
from trendflow.music.engine import SkillAudioEngine,read,sha,unify_timeline
from trendflow.music.score import write_score,validate_score
from trendflow.music.library import AssetLibrary
from trendflow.render_bridge import RenderBridge,host_runtime

OUT=ROOT/'output/TrendFlow-Music-V0.5.1'
SOURCE=ROOT/'output/TrendFlow-AutoFA-V0.5'
DURATION=15


async def compose():
    if (OUT/'composition-plan.json').exists():return read(OUT/'composition-plan.json')
    p=ROOT/'workspaces'/uuid.uuid4().hex;p.mkdir()
    for folder in ('logs','requirements','tools','skill','reference','narration','audio','out','.render-results','.tmp','.cache','.config'):(p/folder).mkdir()
    facts=read(SOURCE/'narration/timeline.json')['segments'][0]
    prompt='''You are a composer for a Chinese technology explainer, not a fixed-template music filler. No tools, filesystem or network. Return one JSON object describing ORIGINAL musical scores as validated DATA, not executable code. All versions last15s, voice unchanged from0 to12.4575208333s; the final2.54s are an intentional visual/music resolution. Same knowledge: two crossing chart lines, NVIDIA-reported trace already identified no line always leads, but chose yellow. No new narration. Important real voice anchors at6.357s (blue overtakes yellow) and10.240s (wrong yellow answer). Music supports curiosity→evidence→restrained contradiction→resolve; speech takes precedence. No copied melody or samples.
Return {"alternatives_considered":[...],"A":SCORE,"B":SCORE,"C_sfx":SCORE,"hybrid_overlay":SCORE,"comparison_notes":[...]}. SCORE={"engine":"native|tone","bpm":number40..180,"direction":"specific mode/key/meter/groove/orchestration intent","arc":[{"start":0,"end":... ,"intent":"..."}],"tracks":[{"name":"id","instrument":"allowed instrument","gain":0..1,"parameters":{},"events":[{"at":seconds,"duration":seconds.01..15,"notes":["D3","F3"],"velocity":0..1,"pan":-1..1}]}]}. Include explicit seconds for every event, no loops/formulas. Max160 events across ALL4 scores, each note no more6 chord voices; same track cannot have overlapping notes of same pitch for Tone.
A engine native: sophisticated spare ELECTRONIC pulse, 3–5 separate tracks incl rhythm/bass/harmony/motif; not four-on-floor nor Am-F-C-G. Native instruments allowed kick/snare/hat/rim/shaker/bass/sub/pad/keys/organ/pluck/mallet/lead/bell/click/tick/pop/blip/whoosh/swipe/ambience. parameters limited cutoff/decay/attack/release/bright/damp/material/wave/tone/open/harm/sub/index/ratio/drive/kind/amount/peak/seed/noise/voices/cents/vibrato. Prefer empty defaults or known native documented values. Harmony instruments pad/keys/organ receive chord note list; bass/etc one note.
B engine tone: DISTINCT multitrack original composition with3–5 tracks (FMSynth/AMSynth/Synth/MonoSynth/MembraneSynth/MetalSynth only), different BPM/meter/harmonic mode/palette fromA, intimate inquisitive FM keys, breathing sustained harmony, restrained bass/soft drum. Only parameters cutoff,attack,decay,release. No samples, reverb downloads, NoiseSynth or stochastic sounds.
C_sfx engine native: ONLY3–4 sparse short exact narrative accents: curve-cross at6.357, wrong-answer at10.240, optional earlier drawing mark and finalresolve13.2; no music bed in this score. Native tick/click/pop/blip/whoosh/swipe/rim allowed. Avoid speech masking, totalduration sonic events short.
hybrid_overlay engine native:2–4 sparse, quiet ORIGINAL tonal details/texture to layer with a legitimately existing library bed; distinct fromA, not a second dense song. For full hybrid mode MVP, not the C comparison which is library+sfx only.
Avoid every-beat impacts/crashes; reserve a brief music thinning around wrong answer and a satisfying, non-abrupt final release. Planned motifs are authored, beat detection will later measure actual audio and may disagree; do not pretend planned times are measured.''' 
    settings=Settings(model='gpt-6.1-sol',timeout=240,voice_provider='none')
    def event(payload):
        with (p/'logs/music-director-events.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps({'time':now(),**payload},ensure_ascii=False)+'\n')
    async with CodexAppServerExecutor(settings,p,event).connect() as exe:
        await exe.start();result=await exe.run(prompt)
    save(OUT/'music-model-call.json',result);plan=parse_json(result['text'])
    for name in ('A','B','C_sfx','hybrid_overlay'):validate_score(plan[name],DURATION)
    save(OUT/'composition-plan.json',plan);save(OUT/'music-author-session.json',{'workspace':str(p),'session_id':result['session_id'],'model':settings.model})
    return plan


def prepare_case(name):
    p=OUT/name;p.mkdir(exist_ok=True)
    for folder in ('logs','requirements','tools','narration','storyboard','out','qa','audio','.render-results'):(p/folder).mkdir(exist_ok=True)
    for folder in ('assets','src'):shutil.copytree(SOURCE/folder,p/folder,dirs_exist_ok=True)
    timing=read(SOURCE/'narration/timeline.json');first=timing['segments'][0];end=first['end'];runtime=host_runtime()
    ff=runtime['ffmpeg']
    subprocess.run([ff,'-v','error','-y','-i',str(SOURCE/'audio/narration.wav'),'-af',f'atrim=end={end},apad=whole_dur=15','-t','15','-ac','1','-ar','48000','-c:a','pcm_s16le',str(p/'audio/voice.wav')],check=True,capture_output=True)
    save(p/'narration/excerpt-source.json',{'source_audio':str(SOURCE/'audio/narration.wav'),'source_sha256':sha(SOURCE/'audio/narration.wav'),'source_segment':0,'excerpt_start':0,'excerpt_end':end,'output_duration':15,'text':first['text'],
        'policy':'Whole semantic paragraph cut at real decoded segment boundary; no rate change, no mid-sentence cut, no new TTS; silence padded to15s'})
    provider_units=first['timestamps'];segments=[{'id':f'u{i}','text':u['text'],'start':u['start'],'end':u['end']} for i,u in enumerate(provider_units) if u['text'].strip() and u['end']>u['start']]
    save(p/'narration/skill-import-timestamps.json',segments)
    caps=[c for c in read(SOURCE/'narration/captions.json')['captions'] if c['end']<=end+.001];save(p/'narration/captions.json',{'captions':caps})
    (p/'narration/script.md').write_text(first['text'],encoding='utf-8')
    # Original Canvas remains the picture; freeze after complete paragraph and
    # clear following paragraph captions instead of exposing truncated speech.
    html=(p/'src/index.html').read_text(encoding='utf-8');html=html.replace('</html>','')+'<script src="music-clock.js"></script></html>'
    (p/'src/index.html').write_text(html,encoding='utf-8')
    save(p/'requirements/request.json',{'topic':'AutoFA15秒相同段落音乐对照 '+name,'duration':15,'width':1920,'height':1080,'fps':30})
    save(p/'requirements/runtime.json',runtime);shutil.copy2(ROOT/'trendflow/render.mjs',p/'tools/render.mjs')
    (p/'requirements/brief.md').write_text('User commissioned15s A/B/C existing AutoFA comparisons; same real paragraph, no new voice. Original AutoFA visuals and fonts retained; exact narration boundaries authoritative.',encoding='utf-8')
    (p/'storyboard/shots.md').write_text('0–9.472 curve evidence;9.472–12.457 wrong answer;12.457–15 intentional held resolution. Beat accents inherit common measured timeline.',encoding='utf-8')
    (p/'qa/review_log.md').write_text('Technical checks pending; no subjective listening verdict claimed.',encoding='utf-8')
    return p,first


def import_existing_bed():
    proof=OUT/'existing-music-provenance.json'
    save(proof,{'asset_manifest':read(SOURCE/'assets/manifest.json'),'music_source_code':str(SOURCE/'src/audio_build.py'),'source_code_sha256':sha(SOURCE/'src/audio_build.py'),
        'existing_asset_sha256':sha(SOURCE/'audio/music.wav'),'authorization':'Original code-synthesized commissioned soundtrack from this same user project; reused within explicitly requested AutoFA music comparisons. No third-party samples or external platform license claimed.',
        'limits':'Not a Pixabay/Mixkit/Freesound catalog track; no claim of exclusive copyright or platform endorsement'})
    lib=AssetLibrary()
    try:return lib.import_asset(SOURCE/'audio/music.wav',{'name':'AutoFA original sparse fourths bed','author':'Codex for this user project (code synthesis)','kind':'music','origin':'commissioned_original',
        'license_name':'Original commissioned project asset; no third-party samples','commercial_conditions':'May be reused/adapted within this user-commissioned project; no third-party sample license restrictions identified, no exclusivity claim',
        'commercial_use_allowed':True,'adaptation_allowed':True,'attribution_required':False,'rights_evidence':'Previous delivered asset manifest + synthesis source and hashes, included in provenance record',
        'genres':['minimal','knowledge-explainer'],'moods':['curious','restrained'],'analysis_basis':'pending actual Skill beats analysis'},proof)
    finally:lib.close()


def write_clock(p,name,timeline):
    save(p/'src/music-timeline.json',timeline)
    (p/'timeline.js').write_text('export const DUR=15;\nexport const BPM='+str(timeline['music_analysis']['bpm'])+';\nexport const BEAT=60/BPM;\nexport const BEATS='+json.dumps(timeline['measured_music_beats'])+';\nexport const DROPS='+json.dumps(timeline['music_analysis'].get('drops',[]))+';\nexport const CUES='+json.dumps(timeline['semantic_events'],ensure_ascii=False)+';\n',encoding='utf-8')
    code='''const MUSIC_CLOCK=__TIMELINE__;
const baseRender=window.render;
window.DUR=15;
window.render=t=>{
 baseRender(Math.min(t,12.5));
 if(t>=12.4575208333){document.getElementById('caption').textContent='';document.getElementById('caption').style.visibility='hidden';}
 const canvas=document.getElementById('art'),ctx=canvas.getContext('2d');ctx.save();
 ctx.fillStyle='#F1EEE5';ctx.fillRect(1300,28,510,52);ctx.fillStyle='#525a51';ctx.font='500 26px Noto';ctx.textAlign='right';ctx.fillText('LABEL',1805,65);
 const near=MUSIC_CLOCK.measured_music_beats.filter(b=>t>=b&&t<b+.18).at(-1);
 if(near!==undefined&&t<12.5){const q=(t-near)/.18;ctx.strokeStyle='rgba(38,101,166,'+(.17*(1-q))+')';ctx.lineWidth=3;ctx.beginPath();ctx.arc(1140,446,14+q*24,0,Math.PI*2);ctx.stroke();}
 ctx.restore();
};
'''.replace('__TIMELINE__',json.dumps(timeline,ensure_ascii=False)).replace('LABEL',name+' · 15秒音乐对照')
    (p/'src/music-clock.js').write_text(code,encoding='utf-8')


async def main():
    OUT.mkdir(parents=True,exist_ok=True);plan=await compose();engine=SkillAudioEngine();existing=import_existing_bed();results=[]
    completed=read(OUT/'audition-results.json') if (OUT/'audition-results.json').exists() else []
    for name in ('A','B','C'):
        previous=next((item for item in completed if item['case']==name),None)
        if previous and Path(previous['video']).is_file() and sha(Path(previous['video']))==previous['video_sha256']:
            results.append(previous);continue
        p,first=prepare_case(name)
        engine.run(p,'narration',['import',str(p),'--audio',str(p/'audio/voice.wav'),'--timestamps',str(p/'narration/skill-import-timestamps.json')])
        if name in ('A','B'):
            filename='score.mjs' if name=='A' else 'score.tone.js';write_score(p,plan[name],15,filename=filename);engine.build(p,filename,'audio/music.wav',stems=name=='A')
        else:
            ff=host_runtime()['ffmpeg'];subprocess.run([ff,'-v','error','-y','-i',existing['absolute_path'],'-t','15','-af','loudnorm=I=-14:TP=-1.5:LRA=7,afade=t=in:d=0.12,afade=t=out:st=13.6:d=1.4','-ar','48000','-ac','2',str(p/'audio/music.wav')],capture_output=True,check=True)
            save(p/'licensed-bed.json',existing)
        write_score(p,plan['C_sfx'],15,filename='sfx.mjs');engine.build(p,'sfx.mjs','audio/sfx.wav')
        if name=='B':
            # Separate Tone instrumental buses are rendered from the same
            # authored plan, never claimed as stems from a mixed file.
            for i,track in enumerate(plan['B']['tracks']):
                stem={**plan['B'],'tracks':[track]};file=f'stem-{i}.tone.js';write_score(p,stem,15,filename=file);engine.build(p,file,f'audio/stems/{track["name"]}.wav')
        beats=engine.beats(p,'audio/music.wav');events=[{'anchor':'蓝线超过了黄线','start':6.357,'kind':'evidence_crossing'},{'anchor':'它还是选了黄线','start':10.240,'kind':'wrong_answer'}]
        timeline=unify_timeline(15,beats,[first],events,[{'start':0,'end':9.472},{'start':9.472,'end':12.4575208333},{'start':12.4575208333,'end':15}]);write_clock(p,name,timeline)
        engine.mix(p,duration=15,bgm_gain=.35,sfx_gain=.20)
        engine.run(p,'audio',['check',str(p/'audio/music.wav'),'--out',str(p/'qa/music'),'--timeline',str(p/'timeline.js')],name='music-analysis')
        engine.run(p,'audio',['check',str(p/'audio/final.wav'),'--out',str(p/'qa/mix'),'--timeline',str(p/'timeline.js')],name='mix-analysis')
        result=await asyncio.to_thread(RenderBridge(p).render,{'id':uuid.uuid4().hex,'mode':'final'})
        if not result['passed']:raise RuntimeError('Comparison render failed: '+name)
        shutil.copy2(p/'out/final.mp4',OUT/f'{name}-AutoFA-15s.mp4')
        results.append({'case':name,'video':str(OUT/f'{name}-AutoFA-15s.mp4'),'video_sha256':sha(p/'out/final.mp4'),'voice_sha256':sha(p/'audio/voice.wav'),'music_sha256':sha(p/'audio/music.wav'),'sfx_sha256':sha(p/'audio/sfx.wav'),'beats':beats,'mode':'original-native' if name=='A' else 'original-tone' if name=='B' else 'library+programmatic-sfx','source_voice_segment_end':first['end']})
        save(OUT/'audition-results.json',results)
    print(json.dumps(results,ensure_ascii=False))
if __name__=='__main__':asyncio.run(main())
