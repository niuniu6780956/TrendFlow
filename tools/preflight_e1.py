"""E.1 preparation only. Reuse Studio APIs and Creative Intelligence; never execute jobs."""
import json
import hashlib
import sqlite3
from pathlib import Path
from fastapi.testclient import TestClient
from trendflow.config import ROOT,Settings
from trendflow.collaboration.artifacts import file_hash
from trendflow.collaboration.store import digest
from trendflow.creative_memory.service import CreativeLibrary
from trendflow.creative_intelligence import CreativeIntelligence
from trendflow.workbench.api import create_app
from trendflow.studio.config import ProductionConfig
from trendflow.studio.host import licensed_music
from trendflow.gateway.config import atomic_json


def main():
    out=ROOT/'reports/studio/e1';out.mkdir(parents=True,exist_ok=True)
    app=create_app(allow_worker=False)
    with TestClient(app) as client:
        client.headers['X-Studio-Token']=client.get('/api/session').json()['token']
        def post(route,value):
            response=client.post('/api/'+route,json=value)
            if not response.is_success:raise ValueError('Preparation API rejected '+route+': '+response.text)
            return response.json()
        # Existing dedicated application roots; only new projects and temporary work change.
        post('resources/workspace',{'path':'D:/TrendFlowWorkspace/e1-production'})
        post('resources/temporary',{'path':'D:/TrendFlowTemporary/e1-production'})
        raw=json.loads((ROOT/'examples/production/e1/production.json').read_text(encoding='utf8'))
        marker=out/'project.local.json'
        if marker.exists():
            pid=json.loads(marker.read_text())['project']
            # This preparation-only project's explicit brief may evolve before any job/grant.
            # Preserve prior requests; never mutate an executing/authorized production.
            with sqlite3.connect(app.state.data_root/'studio.sqlite3') as db:
                old=json.loads(db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()[0]);updated={**raw,'output_dir':old['config']['output_dir']}
                if old['config']!=updated:
                    if db.execute('SELECT 1 FROM jobs WHERE project=? LIMIT 1',(pid,)).fetchone() or db.execute('SELECT 1 FROM production_authorizations WHERE project=? LIMIT 1',(pid,)).fetchone():raise ValueError('Cannot change an executed/authorized project brief; create a new explicit production version')
                    old.setdefault('preparation_history',[]).append({'config':old['config'],'reason':'E1 user requirements and exact source/visual plan clarified before any fee authorization'})
                    old['config']=ProductionConfig.model_validate(updated).model_dump()
                    db.execute('UPDATE projects SET body=? WHERE id=?',(json.dumps(old,ensure_ascii=False),pid))
        else:
            result=post('projects',{'config':raw,'use_memory':True,'auto_review':True,'music_direction':'专业器乐、克制、人声优先','video_type':'编程知识教学'})
            pid=result['id'];atomic_json(marker,{'project':pid,'stage':'E.1','no_paid_authorization':True})
        preview=client.get('/api/projects/'+pid+'/production-plan').json()
        roles=client.get('/api/agents').json()
    with sqlite3.connect(app.state.data_root/'studio.sqlite3') as db:
        saved=json.loads(db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()[0]);counts={t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ('jobs','production_authorizations','creative_model_calls')}
    config=ProductionConfig.model_validate(saved['config'])
    request='直接展示重复计算问题；大字突出三的平方；用连续对象运动展示缓存写入与命中旁路；避免PPT卡片、装饰小字和图文遮挡；专业器乐，人声优先；不承诺固定加速倍数。'
    lib=CreativeLibrary()
    try:
        brain=CreativeIntelligence(lib)
        plan=brain.plan({'request':request,'topic':config.topic,'strategy':'programming','duration':30,'project_id':pid,
            'width':1920,'height':1080,'budget':config.budgets.model_dump(),'resources':preview['resources'],'memory_enabled':True,'retrieval_mode':'keyword'},capabilities=roles)
        memory={'profile_signature':lib.profile_signature(),'preferences':lib.profile.resolve(project_id=pid),'confirmed_techniques':brain.techniques(config.topic+' '+request),
            'selected_assets':lib.search(config.topic+' '+request,production=True,mode='keyword',limit=5,project_id=pid),
            'unapproved_history':[{'id':a['id'],'sha256':a['sha256'],'kind':a['metadata']['kind'],'reason':'candidate; not user-confirmed production input'} for a in lib.store.assets() if a['metadata']['lifecycle']=='candidate']}
    finally:lib.close()
    music=licensed_music();fonts=[p for p in (ROOT/'output').glob('*/assets/fonts/NotoSansSC.ttf') if (p.parent/'OFL.txt').is_file()]
    from trendflow.minimax_voice import MiniMaxProvider
    from trendflow.voice import VoiceDirection
    from trendflow.credentials import minimax_key
    import httpx
    voice=MiniMaxProvider(Path(config.output_dir)/'tts-preview',allow_paid=False,request_budget=1,client=httpx.Client(trust_env=False))
    try:
        text=preview['prepared_content']['narration'];payload=voice.payload_for(VoiceDirection(text,pace=1.,pause_after_ms=0))
        tts={'model':voice.model,'region':voice.region,'voice_configured':bool(voice.voice_id),'credential_present':bool(minimax_key()),
            'voice_fingerprint':hashlib.sha256((voice.voice_id or '').encode()).hexdigest(),'payload_sha256':digest(payload),'raw_narration_characters':len(text),
            'max_calls':1,'speed':1.,'subtitle_enable':True,'timing':'future real PCM and provider word timestamps; not measured yet','fees':'unknown'}
    finally:voice.client.close()
    result={'stage':'V0.6.0-E.1','project':pid,'config':config.model_dump(),'formal_preview':preview,'creative_plan':plan,'memory':memory,
        'all_role_states':roles,'music':{'id':music['id'],'sha256':music['sha256'],'name':music['metadata'].get('name'),'license':music['metadata'].get('license_name'),'source_url':music['metadata'].get('source_url'),'selection':'existing host deterministic licensed library, not Music Director output'},
        'font':{'sha256':file_hash(fonts[0]),'license_sha256':file_hash(fonts[0].parent/'OFL.txt'),'license':'OFL-1.1'} if fonts else {'blocked':'reviewed font missing'},
        'tts_preview':tts,'source_provenance':'official Python docs + actual local cache probe + unconfirmed external draft; not paid Agent output',
        'actual_calls':{'models':0,'codex':0,'tts':0,'uploads':0},'web_counts':counts,'route':'A requested by user; assistant sourced public material at user request; draft awaits user confirmation'}
    atomic_json(out/'preparation.local.json',result)
    public={'stage':'E.1','project':pid,'route':'A','confirmed':preview['prepared_content']['confirmed'],'formal_inputs':preview['snapshot']['inputs'],
        'roles':preview['roles'],'routes':preview['snapshot']['routes'],'formal_signature':preview['signature'],
        'prepared_signature':preview['prepared_content']['signature'],'max_scope':{'agent_units':11,'content':5,'technical':3,'review':1,'revision':2,'tts':1,'complete_video_uploads':2,'output_tokens_per_request':4096},
        'actual_A_plan':{'content':2,'technical':3,'first_review':1,'revision_and_review':2,'max_agent_units':8,'skipped':['researcher','hook_director','head_writer'],'unused_budget':'not reassigned'},
        'tts':{k:v for k,v in tts.items() if k not in ('voice_fingerprint','payload_sha256')},'font':result['font'],'music':result['music'],
        'memory':{'retrieved_preference_count':len(memory['preferences']),'bounded_context_preferences':len(plan['context']['preferences']),'confirmed_techniques':len(memory['confirmed_techniques']),'selected_assets':len(memory['selected_assets']),'actual_model_use':'none; proposal references only','private_detail':'local preparation report only'},
        'resources':{k:v for k,v in preview['resources'].items() if k!='temporary'},'blocked':preview['blocked'],'executable':preview['executable'],
        'source_policy':'No upstream facts, script, TTS, media or Agent success is fabricated','actual_calls':result['actual_calls'],'fees':'unknown; request parameters are not bill limits'}
    public['formal_inputs']=[{k:v for k,v in f.items() if k!='path'} for f in public['formal_inputs']]
    atomic_json(ROOT/'docs/production/e1-preview.json',public)
    print('Prepared actual Studio project',pid,'draft confirmed:',preview['prepared_content']['confirmed'],'blockers:',len(preview['blocked']),'calls:0')


if __name__=='__main__':main()
