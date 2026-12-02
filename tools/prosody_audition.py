"""Prepare a reviewable A/B/C plan, require budget approval, then synthesize once."""
import argparse
import asyncio
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import shutil
import uuid

import imageio_ffmpeg

from trendflow.config import ROOT,Settings
from trendflow.service import save,now
from trendflow.app_server import CodexAppServerExecutor
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.prosody import ProsodyPlanner,estimate_billable_characters
from trendflow.voice import VoiceDirection,VoiceError,VoiceBudgetError,assemble_narration
from trendflow.captions import build_captions

CURRENT=ROOT/'logs/prosody-current.json'
SCRIPT='训练 AI，GPU 为什么更快？想象一张大表格，许多格子的计算能同时展开，这就是并行的优势。但如果数据搬运太慢，再多计算单元也只能等着。'

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


async def prepare():
    if CURRENT.exists() and (Path(read(CURRENT)['workspace'])/'requirements/audition-budget.json').exists():
        print(json.dumps(read(CURRENT),ensure_ascii=False));return
    p=Path(read(CURRENT)['workspace']) if CURRENT.exists() else ROOT/'workspaces'/uuid.uuid4().hex
    p.mkdir(exist_ok=True)
    for folder in ('logs','requirements','narration','audio','.tmp','.cache','.config'):(p/folder).mkdir(exist_ok=True)
    save(CURRENT,{'workspace':str(p),'stage':'planning'})
    provider=MiniMaxProvider(ROOT/'.voice-cache'/p.name)
    try:
        if not provider.voice_id:raise VoiceError('Select a MiniMax voice before planning')
        # This existing system voice has already been selected/used by the user.
        if provider.voice_id!='male-qn-jingying':raise VoiceError('Audition voice changed; review the new voice budget before preparing')
        planner=ProsodyPlanner();usage=None
        def event(value):
            with (p/'logs/events.jsonl').open('a',encoding='utf-8') as stream:
                stream.write(json.dumps({'time':now(),'event':value},ensure_ascii=False)+'\n')
        raw=p/'requirements/planner-result.json'
        if raw.exists():result=read(raw)
        else:
            async with CodexAppServerExecutor(Settings(model='gpt-6.1-sol',timeout=180),p,event).connect() as exe:
                result=await exe.run(planner.prompt(SCRIPT,audition=True))
                save(raw,result)
        plan=planner.parse(result['text'],SCRIPT);usage=result['usage']
        if len(plan['segments'])!=2:raise VoiceError('Audition must use two complete shared paragraphs, no speech was requested')
        save(p/'narration/prosody-plan.json',plan)
        variants={};payloads=[]
        for profile in ('A','B','C'):
            directions=planner.directions(plan,profile)
            bodies=[provider.payload_for(d) for d in directions]
            variants[profile]={'directions':[asdict(d) for d in directions],
                'submitted_characters':sum(len(body['text']) for body in bodies),
                'estimated_billable_characters':sum(estimate_billable_characters(body['text']) for body in bodies),
                'payload_hashes':[hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode()).hexdigest() for body in bodies]}
            payloads.extend(bodies)
        total_input=sum(len(body['text']) for body in payloads);estimated=sum(estimate_billable_characters(body['text']) for body in payloads)
        if total_input>350 or estimated>600:raise VoiceBudgetError('Plan exceeds bounded audition budget; no synthesis requested')
        budget={'original_script':SCRIPT,'original_characters_per_version':len(SCRIPT),'voice_id':provider.voice_id,'model':provider.model,'region':provider.region,
            'variants':variants,'maximum_synthesis_requests':6,'estimated_total_submitted_characters':total_input,
            'estimated_total_billable_characters':estimated,'maximum_submitted_characters':350,'maximum_billable_characters':600,
            'price_cny_per_10000':3.5,'estimated_cny':round(estimated*3.5/10000,4),'maximum_reference_cny':.21,
            'pricing_source':'https://platform.minimax.cn/docs/pricing/overview','pricing_note':'Reference pay-as-you-go speech-2.8-hd pricing; actual free-credit/balance deduction depends on account. No purchase or upgrade.',
            'approximate_seconds_each':15,'automatic_retry':False,'automatic_regeneration':False,'final_default_selected':False,
            'planner_model':'gpt-6.1-sol','planner_usage':usage,'synthesis_requests_so_far':0}
        save(p/'requirements/audition-budget.json',budget)
        save(p/'task.json',{'id':p.name,'state':'awaiting_budget_authorization','stage':'prosody_audition','created_at':now()})
        save(CURRENT,{'workspace':str(p),'budget_sha256':sha(p/'requirements/audition-budget.json')})
        print(json.dumps({'workspace':str(p),'voice_id':provider.voice_id,'model':provider.model,'estimated_total_submitted_characters':total_input,
            'estimated_total_billable_characters':estimated,'estimated_cny':budget['estimated_cny'],'maximum_reference_cny':.21,'maximum_requests':6,
            'planner_usage':usage,'synthesis_requests':0},ensure_ascii=False,indent=2))
    finally:provider.client.close()


def approved_budget(p):
    budget_path=p/'requirements/audition-budget.json';approval_path=p/'requirements/budget-authorization.json'
    if not approval_path.exists():raise VoiceBudgetError('User must explicitly confirm this concrete audition budget before any synthesis')
    authorization=read(approval_path)
    if authorization.get('approved') is not True or authorization.get('budget_sha256')!=sha(budget_path):raise VoiceBudgetError('Approval does not match the prepared plan; no synthesis sent')
    return read(budget_path)


def generate():
    p=Path(read(CURRENT)['workspace']);budget=approved_budget(p)
    provider=MiniMaxProvider(ROOT/'.voice-cache'/p.name,budget['voice_id'],budget['model'],region=budget['region'],allow_paid=True,
        character_budget=budget['maximum_submitted_characters'],billed_character_budget=budget['maximum_billable_characters'],request_budget=budget['maximum_synthesis_requests'])
    try:
        # A changed payload is never covered by an earlier budget approval.
        for variant in budget['variants'].values():
            actual=[hashlib.sha256(json.dumps(provider.payload_for(VoiceDirection(**d)),sort_keys=True,ensure_ascii=False).encode()).hexdigest() for d in variant['directions']]
            if actual!=variant['payload_hashes']:raise VoiceBudgetError('Synthesis payload changed after budget approval')
        dest=ROOT/'output/Prosody-ABC';dest.mkdir(parents=True,exist_ok=True);reports={}
        for profile,variant in budget['variants'].items():
            folder=p/profile
            for name in ('audio','narration'):(folder/name).mkdir(parents=True,exist_ok=True)
            if (folder/'narration/complete.json').exists():
                reports[profile]=read(folder/'narration/complete.json');continue
            directions=[VoiceDirection(**d) for d in variant['directions']]
            results=[]
            for index,direction in enumerate(directions):
                result=provider.synthesize_segment(direction);results.append(result)
                shutil.copy2(result['audio'],folder/f'audio/minimax-{index}.mp3')
                save(folder/f'narration/provider-{index}.json',{k:v for k,v in result.items() if k!='audio'})
            timing=assemble_narration(directions,results,folder,imageio_ffmpeg.get_ffmpeg_exe())
            caps=build_captions(folder)
            report={'profile':profile,'duration':timing['duration'],'caption_count':len(caps),'voice_id':provider.voice_id,'model':provider.model,
                    'billed_characters_for_audio':sum(result.get('billed_characters') or 0 for result in results),
                    'new_synthesis_requests_this_invocation':sum(not result['cache_hit'] for result in results),
                    'duration_within_preview_range':12<=timing['duration']<=20,'subjective_acceptance':'awaiting user listening; never inferred from timing'}
            save(folder/'narration/complete.json',report);reports[profile]=report
            shutil.copy2(folder/'audio/narration.wav',dest/f'{profile}.wav')
            shutil.copy2(folder/'narration/prosody.json',dest/f'{profile}-prosody.json')
            shutil.copy2(folder/'narration/captions.srt',dest/f'{profile}.srt')
        save(dest/'comparison-report.json',{'versions':reports,'default_selected':False,'no_automatic_regeneration':True,'account_balance':None})
        state=read(p/'task.json');state.update(state='awaiting_user_listening',updated_at=now());save(p/'task.json',state)
        print(json.dumps({'delivery':str(dest),'versions':reports},ensure_ascii=False,indent=2))
    finally:provider.client.close()


def select(profile):
    p=Path(read(CURRENT)['workspace'])
    if not all((p/name/'narration/complete.json').exists() for name in ('A','B','C')):raise VoiceError('Generate and listen to all three variants before choosing the default')
    path=ROOT/'minimax-settings.json';settings=read(path);settings['prosody_profile']=profile;save(path,settings)
    save(p/'requirements/user-selection.json',{'profile':profile,'selected_at':now(),'source':'explicit user listening choice'})
    print('Default prosody profile saved: '+profile+'; no synthesis requested')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['prepare','generate','select']);parser.add_argument('--profile',choices=['A','B','C']);args=parser.parse_args()
    if args.action=='prepare':asyncio.run(prepare())
    elif args.action=='generate':generate()
    else:
        if not args.profile:parser.error('select requires --profile')
        select(args.profile)


if __name__=='__main__':main()
