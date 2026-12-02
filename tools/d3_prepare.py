"""One explicitly authorized D3 narration; keep cache on any failure."""
import asyncio,json,shutil
from dataclasses import asdict
from pathlib import Path
from trendflow.config import ROOT,Settings
from trendflow.service import VideoService,save,now
from trendflow.app_server import CodexAppServerExecutor
from trendflow.prosody import ProsodyPlanner,estimate_billable_characters
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.voice import assemble_narration
from trendflow.captions import build_captions
from trendflow.music.engine import read,sha
from trendflow.render_bridge import host_runtime

SCRIPT='AI看对了图，为何还答错？英伟达报告：模型指出蓝线超过黄线，最后却选黄线。AutoFA，追查这类失败。'
BASE=ROOT/'output/TrendFlow-Opening-V0.5.3'


async def main():
    import psutil
    BASE.mkdir(exist_ok=True)
    pointer=BASE/'current.json'
    if pointer.exists():p=Path(read(pointer)['workspace'])
    else:
        if shutil.disk_usage(ROOT).free<768*2**20 or psutil.virtual_memory().available<1536*2**20:raise RuntimeError('Existing production resource minimum not met; no policy relaxation')
        task=VideoService(Settings(model='gpt-6.1-sol',voice_provider='minimax')).create_video('AutoFA D3：AI看对了图，为何还答错？',duration=15,prepare_only=True)
        p=ROOT/'workspaces'/task;save(pointer,{'workspace':str(p),'task_id':task})
    for folder in ('research','narration','audio','qa','music','storyboard'):(p/folder).mkdir(exist_ok=True)
    if (p/'narration/production-ready.json').exists():print('D3 voice already ready',p);return
    shutil.copytree(ROOT/'output/TrendFlow-AutoFA-V0.5/research',p/'research',dirs_exist_ok=True)
    (p/'narration/script.md').write_text(SCRIPT,encoding='utf-8')
    save(p/'narration/script.json',{'title':'AI看对了图，为何还答错？','segments':[{'id':'S1','text':SCRIPT,'fact_ids':['F1','F3','F4'],'role':'question'}]})
    def event(value):
        with (p/'logs/events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'time':now(),'event':value},ensure_ascii=False)+'\n')
    planner=ProsodyPlanner();planfile=p/'narration/prosody-plan.json'
    if not planfile.exists():
        async with CodexAppServerExecutor(Settings(model='gpt-6.1-sol',timeout=180),p,event).connect() as exe:
            result=await exe.run(planner.prompt(SCRIPT)+'\nD3 user-approved15s opening. Exactly ONE complete paragraph. Keep text byte-for-byte. B speed1.02, pitch0, volume1, automatic emotion or calm, at most one0.12s pause after the opening question. No actor tags. Use pronunciation AI/A I if needed; preserve original word spans. Factual source reports this case; do not add a stronger claim of general image understanding. Return JSON only.')
        save(p/'logs/prosody-model.json',result);plan=planner.parse(result['text'],SCRIPT)
        if len(plan['segments'])!=1:raise ValueError('Exactly one authorized paragraph/request required')
        save(planfile,plan)
    plan=planner.parse(json.dumps(read(planfile),ensure_ascii=False),SCRIPT);directions=planner.directions(plan,'B')
    provider=MiniMaxProvider(ROOT/'.voice-cache'/p.name,'male-qn-jingying','speech-2.8-hd',region='cn',allow_paid=True,character_budget=70,billed_character_budget=120,request_budget=1)
    try:
        payload=provider.payload_for(directions[0]);estimated=estimate_billable_characters(payload['text'])
        budget={'original_text':SCRIPT,'original_characters':len(SCRIPT),'submitted_characters':len(payload['text']),'estimated_billable_characters':estimated,'maximum_submitted_characters':70,'maximum_billable_characters':120,'maximum_requests':1,'reference_price_cny_per_10000':3.5,'reference_maximum_cny':.042,'price_url':'https://platform.minimax.cn/docs/pricing/overview','voice_id':provider.voice_id,'model':provider.model,'region':provider.region,'automatic_retry':False}
        if len(payload['text'])>70 or estimated>120:raise ValueError('Actual planned payload exceeds approved budget; no synthesis')
        save(p/'narration/direction.json',[asdict(d) for d in directions]);save(p/'narration/voice-budget.json',budget)
        save(p/'narration/voice-authorization.json',{'approved':True,'basis':'User explicitly replied 允许这次 D3 配音 to the fixed script and70/120-character one-request budget','budget_sha256':sha(p/'narration/voice-budget.json'),'recorded_at':now()})
        result=await asyncio.to_thread(provider.synthesize_segment,directions[0]);shutil.copy2(result['audio'],p/'audio/minimax-0.mp3');save(p/'narration/provider-0.json',{k:v for k,v in result.items() if k!='audio'})
        timing=assemble_narration(directions,[result],p,host_runtime()['ffmpeg']);build_captions(p)
        save(p/'narration/voice-usage.json',{'requests_sent':int(not result['cache_hit']),'cache_hits':int(result['cache_hit']),'requested_characters':result.get('requested_characters'),'provider_reported_billed_characters':result.get('billed_characters'),'actual_duration':timing['duration'],'account_balance':None,'currency_charge':'Not exposed; reference estimate is not an actual balance deduction'})
        if not 8<=timing['duration']<=13.5:raise RuntimeError('Actual narration does not fit15s with readable ending; cached, no automatic regeneration/stretch/cut')
        save(p/'narration/production-ready.json',{'provider':'minimax','voice_id':provider.voice_id,'model':provider.model,'audio_sha256':sha(p/'audio/narration.wav'),'direction_sha256':sha(p/'narration/direction.json'),'actual_duration':timing['duration']})
        save(BASE/'preparation.json',{'workspace':str(p),'actual_voice_duration':timing['duration'],'budget':budget,'voice_usage':read(p/'narration/voice-usage.json')})
        print(json.dumps({'workspace':str(p),'duration':timing['duration'],'voice_usage':read(p/'narration/voice-usage.json')},ensure_ascii=False),flush=True)
    finally:provider.client.close()


if __name__=='__main__':asyncio.run(main())
