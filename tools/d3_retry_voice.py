"""The user's explicitly authorized second attempt, using CN direct transport."""
import json,shutil
from dataclasses import asdict
from pathlib import Path
import httpx
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.prosody import ProsodyPlanner
from trendflow.voice import assemble_narration
from trendflow.captions import build_captions
from trendflow.render_bridge import host_runtime


def main():
    base=ROOT/'output/TrendFlow-Opening-V0.5.3';p=Path(read(base/'current.json')['workspace'])
    if (p/'narration/production-ready.json').exists():print('Voice ready; no request');return
    script=(p/'narration/script.md').read_text(encoding='utf-8');planner=ProsodyPlanner();plan=planner.parse(json.dumps(read(p/'narration/prosody-plan.json'),ensure_ascii=False),script);directions=planner.directions(plan,'B')
    cache=ROOT/'.voice-cache'/p.name
    save(p/'narration/voice-retry-authorization.json',{'approved':True,'basis':'User explicitly allowed this one CN-direct retry after TLS failure; previous attempt consumption unknown','maximum_total_requests':2,'maximum_total_submitted_characters':140,'maximum_total_billable_characters':240,'reference_maximum_cny':.084,'recorded_at':now(),'sandbox_changed':False})
    provider=MiniMaxProvider(cache,'male-qn-jingying','speech-2.8-hd',region='cn',allow_paid=True,character_budget=140,billed_character_budget=240,request_budget=2,client=httpx.Client(timeout=120,trust_env=False,follow_redirects=False))
    try:
        result=provider.synthesize_segment(directions[0],regenerate=not any(cache.glob('*/metadata.json')))
        shutil.copy2(result['audio'],p/'audio/minimax-0.mp3');save(p/'narration/provider-0.json',{k:v for k,v in result.items() if k!='audio'})
        timing=assemble_narration(directions,[result],p,host_runtime()['ffmpeg']);build_captions(p)
        save(p/'narration/voice-usage.json',{'actual_attempts':2,'successful_audio_responses':1,'first_attempt_billing':'unknown; TLS/transport failure, no provider receipt','second_attempt_requested_characters':result.get('requested_characters'),'second_attempt_provider_billed_characters':result.get('billed_characters'),'actual_duration':timing['duration'],'account_balance':None,'actual_currency_charge':None,'transport':'CN direct for this authorized client only; Codex sandbox unchanged','auto_retry':False})
        if not 8<=timing['duration']<=13.5:raise RuntimeError('Actual voice does not fit15s; retain cache, no regeneration or stretching')
        save(p/'narration/production-ready.json',{'provider':'minimax','voice_id':provider.voice_id,'model':provider.model,'audio_sha256':sha(p/'audio/narration.wav'),'direction_sha256':sha(p/'narration/direction.json'),'actual_duration':timing['duration']})
        save(base/'preparation.json',{'workspace':str(p),'actual_voice_duration':timing['duration'],'voice_usage':read(p/'narration/voice-usage.json')});print(json.dumps(read(base/'preparation.json'),ensure_ascii=False),flush=True)
    finally:provider.client.close()


if __name__=='__main__':main()
