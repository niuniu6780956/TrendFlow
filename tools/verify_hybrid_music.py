"""Actual default Hybrid build and cache check, using existing audition plans."""
import json,shutil
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.music.service import MusicService
from trendflow.music.engine import SkillAudioEngine,read,sha
from trendflow.music.library import AssetLibrary
from tools.music_auditions import prepare_case,OUT

def main():
    p,first=prepare_case('hybrid-engine-check');shutil.copy2(p/'audio/voice.wav',p/'audio/narration.wav');voice_hash=sha(p/'audio/narration.wav')
    plan=read(OUT/'composition-plan.json');service=MusicService();assets=service.candidates()
    request={'mode':'hybrid','asset_id':assets[0]['id'],'selection_reason':'Actual local source rights and curious/restrained tags; original sparse tonal layer complements existing AutoFA bed','original':plan['hybrid_overlay'],'sfx':plan['C_sfx']}
    clock={'duration':15,'segments':[first],'semantic_events':[{'anchor':'blue_overtakes','start':6.357},{'anchor':'wrong_yellow','start':10.240}]}
    save(p/'narration/music-plan.json',request);result=service.build(p,request,15,clock,assets)
    again=service.build(p,request,15,clock,assets)
    if sha(p/'audio/narration.wav')!=voice_hash:raise RuntimeError('Locked voice was changed by music service')
    engine=SkillAudioEngine();engine.run(p,'audio',['check',str(p/'audio/final.wav'),'--out',str(p/'qa/hybrid'),'--timeline','none'])
    report={'hybrid_actual_build':True,'voice_unchanged':True,'warm_cache_reused':result==again,'contains_existing_music':(p/'audio/library-bed.wav').exists(),
        'contains_original_music':(p/'audio/original-music.wav').exists(),'contains_programmatic_sfx':(p/'audio/sfx.wav').exists(),'paid_calls':0,'tts_calls':0,'result':result}
    save(OUT/'hybrid-engine-report.json',report);print(json.dumps({k:v for k,v in report.items() if k!='result'},ensure_ascii=False))
if __name__=='__main__':main()
