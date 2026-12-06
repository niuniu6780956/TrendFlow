"""One explicitly confirmed text-only creative proposal, via the existing gateway."""
import asyncio
import json
import os
import time
from pathlib import Path
import psutil
from ..collaboration.store import digest,now
from .security import redacted

SCHEMA={'type':'object','additionalProperties':False,'required':['kind','summary','parameters'],
    'properties':{'kind':{'enum':['visual','content','voice','timing','audio','clarification']},
    'summary':{'type':'string','maxLength':2000},'parameters':{'type':'object','additionalProperties':False,'properties':{
        'size':{'type':'number','minimum':32,'maximum':180},'easing':{'enum':['linear','cubic','sine']},
        'entry':{'enum':['slide','fade','none']},'exit':{'enum':['slide','fade','none']},
        'colors':{'type':'array','minItems':4,'maxItems':8,'items':{'type':'string','pattern':'^#[a-fA-F0-9]{6}$'}}}}}}


def preview(message,project,snapshot):
    from ..agents import AgentRegistry
    from ..agents.runtime import AgentRuntime
    from ..collaboration.scheduler import Scheduler
    r=AgentRegistry();role=r.get('storyboard_director');binding=Scheduler(None,AgentRuntime(r)).binding({'role_id':role.role_id})
    state=AgentRuntime(r).availability(role)
    docs=snapshot.get('documents',{});data=docs.get('src/data.js') or {}
    context={'request':message['text'],'video_sha256':message['video_sha256'],'video_version':snapshot['version'],
        'interval':message['plan'].get('interval'),'coordinates':message['plan'].get('coordinates'),
        'captions':docs.get('narration/captions.json',{}).get('captions',[])[:80],
        'chapters':data.get('chapters',[])[:4],'tasks':[{'role':t['role'],'status':t['status']} for t in project['tasks'][:24]],
        'source_hashes':message['plan'].get('context_snapshot',{}).get('source_hashes',{}),
        'related_assets':message['plan'].get('related_assets',[])[:3],'preference_sources':message['plan'].get('preference_sources',[])[:5]}
    # Keep bounded content, never ship source files, credentials, private images or logs.
    text=json.dumps(context,ensure_ascii=False)
    if len(text)>16000:context['chapters']=[];context['captions']=context['captions'][:20];text=json.dumps(context,ensure_ascii=False)
    if len(text)>16000:raise ValueError('Creative context exceeds bounded text budget; narrow the interval')
    value={'message':message['id'],'model':binding,'context':context,'context_sha256':digest(context),'schema':SCHEMA,
        'max_calls':1,'output_tokens':1024,'read_timeout':60,'task_timeout':120,'media_uploads':0,'tts_calls':0,
        'cost':'unknown','automatic_retries':0,'blocked':state.get('status') in ('unavailable','disabled','unconfigured','capability_missing'),
        'availability':redacted(state),'implementation_sha256':__import__('hashlib').sha256(Path(__file__).read_bytes()).hexdigest()}
    value['signature']=digest(value);return value


async def generate(plan):
    from ..agents import AgentRegistry
    from ..gateway import HTTPModelProvider,Request
    r=AgentRegistry();alias=r.get('storyboard_director').model_alias
    provider=HTTPModelProvider(r.gateway,alias)
    result=await asyncio.wait_for(provider.generate(Request(messages=[{'role':'user','content':json.dumps(plan['context'],ensure_ascii=False)}],
        system='你是视频创作规划助手。只分析宿主给定的真实版本、事实和要求，不执行工具、不声称已修改视频、不新增事实。视觉参数只作待确认提案，内容/旁白/时间变化必须另行审核授权。输出符合Schema的唯一JSON。',
        schema=SCHEMA,max_tokens=1024,read_timeout=60,allow_paid=True,allow_media=False)),timeout=120)
    value=result.structured
    if value is None:
        from ..agents.validation import parse_object
        value=parse_object(result.text)
    import jsonschema
    jsonschema.validate(value,SCHEMA)
    return result,value


def install(app,database,context,event):
    with database() as db:
        db.execute('CREATE TABLE IF NOT EXISTS creative_model_calls(id TEXT PRIMARY KEY,project TEXT,message TEXT,body TEXT)')
        for cid,raw in db.execute('SELECT id,body FROM creative_model_calls').fetchall():
            old=json.loads(raw)
            if old['status']!='running':continue
            try:alive=abs(psutil.Process(old['pid']).create_time()-old['process_created'])<.01
            except psutil.Error:alive=False
            if not alive:
                old.update(status='interrupted',cost='unknown',reason='Host identity exited; no request replay');db.execute('UPDATE creative_model_calls SET body=? WHERE id=?',(json.dumps(old),cid))
    def public(value):return redacted({k:v for k,v in value.items() if k not in ('raw_response_base64','response_text')})
    def message(db,pid,mid):
        row=db.execute('SELECT body FROM creative_dialogue WHERE id=? AND project=?',(mid,pid)).fetchone()
        if not row:raise ValueError('Unknown actual dialogue')
        m=json.loads(row[0])
        if not m['request'].get('video_url'):raise ValueError('Actual video context required for this assistant scope')
        project,snap,sha,_=context(db,pid,m['request']['video_url'])
        if sha!=m['video_sha256']:raise ValueError('Actual video version changed')
        return m,project,snap
    @app.get('/api/projects/{pid}/dialogue/{mid}/agent-preview')
    def model_preview(pid:str,mid:str):
        with database() as db:m,p,s=message(db,pid,mid)
        return preview(m,p,s)
    @app.post('/api/projects/{pid}/dialogue/{mid}/agent-execute')
    async def execute(pid:str,mid:str,value:dict):
        if set(value)!={'signature','confirmed','idempotency_key'} or value['confirmed'] is not True:raise ValueError('Explicit one-call assistant authorization required')
        if not isinstance(value['idempotency_key'],str) or not 12<=len(value['idempotency_key'])<=100:raise ValueError('Persistent one-use key required')
        cid=digest([pid,value['idempotency_key']])[:32]
        with database() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT body FROM creative_model_calls WHERE id=?',(cid,)).fetchone()
            if old:
                old=json.loads(old[0])
                if old['signature']!=value['signature'] or old['message']!=mid:raise ValueError('Assistant idempotency scope changed')
                return public(old)
            m,p,s=message(db,pid,mid);plan=preview(m,p,s)
            if plan['signature']!=value['signature'] or plan['blocked']:raise ValueError('Current assistant preview changed or channel unavailable; no probe')
            from .jobs import ACTIVE
            if any(json.loads(r[0])['status'] in ACTIVE for r in db.execute('SELECT body FROM jobs')):raise ValueError('Production is active; this conservative assistant does not add parallel model calls')
            for rowid,body in db.execute('SELECT id,body FROM creative_model_calls'):
                running=json.loads(body)
                if running['status']=='running':
                    try:alive=abs(psutil.Process(running['pid']).create_time()-running['process_created'])<.01
                    except psutil.Error:alive=False
                    if alive:raise ValueError('An assistant request is already in flight')
                    running.update(status='interrupted',cost='unknown',reason='Host process exited; never replay');db.execute('UPDATE creative_model_calls SET body=? WHERE id=?',(json.dumps(running),rowid))
            receipt={'id':cid,'project':pid,'message':mid,'signature':plan['signature'],'preview':plan,'status':'running',
                'pid':os.getpid(),'process_created':psutil.Process().create_time(),'authorized_at':now(),'max_calls':1,'cost':'unknown','evidence_source':'real_gateway_when_executed'}
            db.execute('INSERT INTO creative_model_calls VALUES(?,?,?,?)',(cid,pid,mid,json.dumps(receipt,ensure_ascii=False)))
        started=time.monotonic()
        from ..gateway.observations import response_observer
        def observed(status,body):
            import base64
            receipt['raw_http_status']=status
            receipt['raw_response_base64']=base64.b64encode(body[:2_000_000]).decode()
            receipt['raw_response_truncated_for_storage']=len(body)>2_000_000
        observation=response_observer.set(observed)
        try:
            result,proposal=await generate(plan)
            receipt.update(status='completed',proposal=proposal,response_text=result.text,usage=result.usage,duration=time.monotonic()-started)
            with database() as db:
                current=json.loads(db.execute('SELECT body FROM creative_dialogue WHERE id=?',(mid,)).fetchone()[0]);current.setdefault('model_proposals',[]).append({'call':cid,'proposal':proposal})
                if proposal['kind']=='visual' and current['plan'].get('kind')=='visual':
                    from .dialogue import plan as local_plan
                    candidate=local_plan(current['text'],s,current['request']['start'],current['request']['end'],parameters=proposal['parameters'],scope=current['request'].get('scope','current'))
                    current.setdefault('prior_plans',[]).append(current['plan']);current['plan']=candidate
                db.execute('UPDATE creative_dialogue SET body=? WHERE id=?',(json.dumps(current,ensure_ascii=False),mid));event(db,pid,'assistant_proposal','模型已返回待确认建议；尚未执行修改。',message=mid)
        except BaseException as exc:
            receipt.update(status='interrupted' if isinstance(exc,asyncio.CancelledError) else 'failed',error_type=type(exc).__name__,duration=time.monotonic()-started,cost='unknown',reason='请求失败/截断/校验未通过；原计划保留，不自动重试')
        finally:
            response_observer.reset(observation)
            with database() as db:db.execute('UPDATE creative_model_calls SET body=? WHERE id=?',(json.dumps(receipt,ensure_ascii=False),cid))
        return public(receipt)
