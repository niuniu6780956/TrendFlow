"""Bounded trusted-host calls to unchanged Skill audio/narration tools."""
from ..controlled_process import run as controlled_run
import hashlib,json,os,subprocess,time
from pathlib import Path
from ..config import ROOT
from ..mcp_client import clean_env
from ..render_bridge import host_runtime
from ..resource_gate import HeavyWorkGate
from ..service import save,now


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

class SkillAudioEngine:
    def __init__(self,vendor=None):
        self.vendor=Path(vendor or ROOT/'vendor/motion-showreel-audio').resolve();self.runtime=host_runtime()
        if not (self.vendor/'scripts/audio.mjs').exists():raise RuntimeError('Run tools/prepare_music_runtime.py first; no automatic Skill replacement')
    def run(self,project,tool,args,*,name=None):
        p=Path(project).resolve();(p/'logs').mkdir(exist_ok=True);start=time.monotonic()
        if tool not in ('audio','narration'):raise ValueError('Only existing audio/narration Skill tools are allowed')
        if not args or args[0] not in ({'build','beats','check','loudness'} if tool=='audio' else {'import','mix','check'}):raise ValueError('TTS/download/mux are not automatic music operations')
        env=clean_env();env['PATH']=str(ROOT/'.tools/music-runtime/bin')+os.pathsep+env.get('PATH','')
        env['TRENDFLOW_AUDIO_MODULES']=str(Path(self.runtime['node_modules']).parent)
        env['TRENDFLOW_TONE_ROOT']=str(ROOT/'.tools/music-runtime');env['SHOWREEL_SAMPLES']=str(ROOT/'.tools/music-runtime/samples')
        env['CHROME_PATH']='C:/Program Files/Google/Chrome/Application/chrome.exe'
        stem=name or tool+'-'+args[0];log=p/'logs'/(stem+'.log')
        with HeavyWorkGate('music',timeout=120):
            with log.open('wb') as stream:
                result=controlled_run([self.runtime['node'],str(self.vendor/f'scripts/{tool}.mjs'),*[str(a) for a in args]],cwd=p,env=env,stdout=stream,stderr=stream,
                    timeout=300,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        save(p/'logs'/(stem+'-run.json'),{'tool':tool,'args':[str(a) for a in args],'started_at':now(),'elapsed_seconds':time.monotonic()-start,'returncode':result.returncode,'log':str(log),'skill_script_sha256':sha(self.vendor/f'scripts/{tool}.mjs')})
        if result.returncode:raise RuntimeError('Skill '+stem+' failed; inspect '+str(log))
        return log
    def build(self,p,file,out,*,stems=False):
        p=Path(p);return self.run(p,'audio',['build',str(p/file),'--out',str(p/out)]+(['--stems'] if stems else []),name=Path(file).stem+'-build')
    def beats(self,p,file,*,bpm=None):
        p=Path(p);args=['beats',str(p/file),'--engine','js','--out',str(p/'audio/beats.json')]
        if bpm:args+=['--bpm',str(bpm)]
        self.run(p,'audio',args);return read(p/'audio/beats.json')
    def mix(self,p,*,duration,bgm_gain=.25,sfx_gain=.22,bgm_source='ai',sfx_source='ai'):
        p=Path(p);self.run(p,'narration',['mix',str(p),'--duration',str(duration),'--bgm',str(p/'audio/music.wav'),'--bgm-source',bgm_source,
            '--sfx',str(p/'audio/sfx.wav'),'--sfx-source',sfx_source,'--bgm-gain',str(bgm_gain),'--sfx-gain',str(sfx_gain),'--duck-db','-12'])
        self.run(p,'narration',['check',str(p),'--duration',str(duration),'--audio',str(p/'audio/final.wav')]);return read(p/'audio/mix.json')


def unify_timeline(duration,beats,speech,semantic_events,shots):
    musical=[float(t) for t in beats.get('downbeats',[]) if 0<=t<duration];all_beats=[float(t) for t in beats.get('beats',[]) if 0<=t<duration]
    events=[]
    for event in semantic_events:
        actual=event['start'];nearest=min(all_beats,key=lambda t:abs(t-actual)) if all_beats else None
        events.append({**event,'speech_anchor':actual,'nearest_detected_beat':nearest,'beat_error_seconds':abs(nearest-actual) if nearest is not None else None,
            'animation_time':actual,'sfx_time':actual,'timing_policy':'Speech anchor remains fixed; do not time-stretch voice or pretend unaligned beat is aligned'})
    return {'schema_version':1,'duration':duration,'music_analysis':beats,'measured_music_beats':all_beats,'measured_downbeats':musical,'speech':speech,'semantic_events':events,'shots':shots,
        'downbeat_estimator_limit':'The native detector groups4 estimated beats; odd/triple meters and sparse ambient audio can invalidate this downbeat estimate. Composition meter and declared BPM are separate authored metadata, not measurement.',
        'authority':'Actual provider speech and decoded audio, then measured music; detected beats are estimates, not ground-truth strong beats'}
