"""C.13 bounded quality branch. Real one-use roles, immutable C.12 inputs, no TTS."""
import argparse,asyncio,json,shutil
from pathlib import Path
from uuid import uuid4
from contextlib import asynccontextmanager
from tools.production_c12 import load
from trendflow.config import ROOT,Settings
from trendflow.agents import AgentRegistry,AgentTask
from trendflow.agents.base import ArtifactInput
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.technical import prepare_technical_workspace,stage_existing_skill
from trendflow.collaboration import CollaborationStore
from trendflow.collaboration.artifacts import ArtifactStore,file_hash
from trendflow.collaboration.store import digest
from trendflow.gateway.config import atomic_json
from trendflow.app_server import CodexAppServerExecutor
from trendflow.render_bridge import RenderBridge

OUT=ROOT/'reports/collaboration/c13'
TECH=('animation_engineer','composition_engineer','qa_engineer')
UNITS={'plan':('storyboard_director',240),**{f'{v}_{rid}':(rid,1200) for v in ('v2','v3') for rid in TECH},
 'v2_review':('audiovisual_reviewer',240),'v3_review':('audiovisual_reviewer',240)}

def authorize_unit(unit,used,review=None):
    if unit not in UNITS or unit in used or len(used)>=9:raise ValueError('One-use C.13 budget denied')
    if unit.startswith('v3_') and (not review or review.get('verdict')!='revise'):
        raise ValueError('Second round requires actual revision verdict')

class Project:
    def __init__(self):
        OUT.mkdir(parents=True,exist_ok=True);self.registry=AgentRegistry()
        self.store=CollaborationStore(OUT/'registry');self.artifacts=ArtifactStore(self.store)
        path=OUT/'project.local.json'
        if not path.exists():
            pid=self.store.create('C13 Ada10s independent video quality optimization','manual',10)
            atomic_json(path,{'pid':pid,'baseline':'0c294ba','model':'gpt-6.1-sol','bindings':{k:r.model_alias for k,r in self.registry.roles.items()},'max_units':9,'TTS':0,'release':False})
        self.info=load(path);self.pid=self.info['pid']
        assert self.info['bindings']=={k:r.model_alias for k,r in self.registry.roles.items()}
        assert load(ROOT/'config/production.json')['model']==self.info['model']=='gpt-6.1-sol'
    def register(self,path,kind,slot,parents=(),creator='host',task=None):
        return self.artifacts.register(self.pid,path,kind,slot=slot,parents=parents,creator_role=creator,creator_task_id=task,validated=True)
    def formal(self,unit,name):
        r=load(OUT/unit/'receipt.local.json')
        if r['status']!='completed':raise ValueError('Formal producer failed: '+unit)
        a=next(a for a in r['registered'] if a['artifact_type']==name);a,path=self.artifacts.verify(self.pid,a['artifact_id'])
        return a,load(path)
    async def run(self,unit):
        w=OUT/unit;spec=load(w/'input.local.json');rid,timeout=UNITS[unit];assert rid==spec['role']
        used={p.parent.name for p in OUT.glob('*/permit.local.json')}
        review=self.formal('v2_review','audiovisual-review.json')[1] if unit.startswith('v3_') else None
        authorize_unit(unit,used,review)
        for dep in spec.get('dependencies',[]):
            if load(OUT/dep/'receipt.local.json')['status']!='completed':raise ValueError('Required formal role did not complete')
        for aid in spec.get('parents',[]):self.artifacts.verify(self.pid,aid)
        handoff=spec.get('technical_hashes',{})
        for name,h in handoff.items():
            path=w/'technical'/name
            if not path.resolve().is_relative_to((w/'technical').resolve()) or file_hash(path)!=h:raise ValueError('Technical handoff changed')
        role=self.registry.get(rid);inputs=[ArtifactInput(**a) for a in spec['inputs']]
        for item in inputs:
            if item.path:
                path=w/item.path
                if not path.resolve().is_relative_to(w.resolve()) or file_hash(path)!=item.sha256:raise ValueError('Actual media changed')
        task=AgentTask(role_id=rid,production_id=self.pid,objective=spec['objective'],input_artifacts=inputs,
            max_output_tokens=4096,timeout=timeout,read_timeout=None if rid in TECH else 180,allowed_tools=list(role.allowed_tools),output_schema=spec.get('additional_output_schema'))
        runtime=None
        @asynccontextmanager
        async def factory(workspace,event,definition):
            settings=Settings(model='gpt-6.1-sol',timeout=timeout,voice_provider='none')
            assert settings.execution_environment=='wsl'
            stage_existing_skill(settings,workspace,definition)
            def safe(payload):
                method=payload.get('method');params=payload.get('params') or {}
                if method=='thread/tokenUsage/updated':atomic_json(w/'observed-usage.local.json',params.get('tokenUsage') or {})
                detail={'method':method}
                if method=='error':
                    from trendflow.diagnostics import classify
                    detail['error_category']=classify((params.get('error') or {}).get('message',''))
                    detail['will_retry']=params.get('willRetry')
                    if params.get('willRetry') is True:
                        atomic_json(w/'backend-retry-stop.local.json',{'reason':'Backend announced retry; user prohibits automatic failed-request retries','action':'interrupt existing turn; no replacement request','actual_backend_retry_count':'unknown'})
                        asyncio.create_task(executor.interrupt())
                if method=='turn/completed':
                    turn=params.get('turn') or {};detail['turn_status']=turn.get('status')
                    if turn.get('error'):
                        from trendflow.diagnostics import classify
                        detail['failure_category']=classify(str(turn['error']))
                event('codex_metadata',detail)
            async with CodexAppServerExecutor(settings,workspace,safe).connect() as executor:
                await executor.start()
                watch=asyncio.create_task(RenderBridge(workspace).watch()) if 'render_existing_scene' in definition.allowed_tools else None
                try:yield executor
                finally:
                    if watch:
                        watch.cancel()
                        try:await watch
                        except asyncio.CancelledError:pass
        runtime=AgentRuntime(self.registry,codex_factory=factory)
        state=runtime.availability(role,retry_transient=True)
        model={'alias':role.model_alias,'model_id':'gpt-6.1-sol' if rid in TECH else state.get('model_id'),'provider':state.get('provider'),'protocol':state.get('protocol')}
        permit={'unit':unit,'task':task.model_dump(),'model':model,'max_calls':1,'automatic_retries':0,'cost':'unknown',
            'input_hash':digest(spec),'parents':{a:self.artifacts.verify(self.pid,a)[0]['content_hash'] for a in spec.get('parents',[])},'technical_hashes':handoff,'full_video_uploads':sum(a.artifact_type=='video' for a in inputs)}
        atomic_json(w/'preview.local.json',permit)
        with (w/'permit.local.json').open('x',encoding='utf8') as f:json.dump(permit,f,ensure_ascii=False,indent=2)
        result=await runtime.run(task,w,allow_paid=True,allow_media=bool(spec.get('allow_media')),allow_codex=rid in TECH,retry_unavailable=True)
        atomic_json(w/'result.local.json',runtime.sanitize(result.model_dump()))
        protected={n:h for n,h in handoff.items() if n.startswith('narration/') or n=='audio/narration.wav' or n=='audio/final.wav' or (rid!='animation_engineer' and n.startswith('src/')) or (rid=='qa_engineer' and n=='out/final.mp4')}
        changed=[n for n,h in protected.items() if not (w/'technical'/n).is_file() or file_hash(w/'technical'/n)!=h]
        if changed:result.status='failed';result.error={'code':'PROTECTED_HANDOFF_CHANGED','files':changed}
        registered=[]
        if result.status=='completed':
            with self.store.transaction():
                for a in result.artifacts:
                    path=Path(a['path']);assert file_hash(path)==a['sha256']
                    kind=path.name if a['kind']=='validated_deliverable' else 'technical_file'
                    registered.append(self.register(path,kind,unit+'/'+path.relative_to(w).as_posix(),spec.get('parents',[]),rid,task.task_id))
        usage=result.usage
        if (w/'observed-usage.local.json').exists():usage={'observed_codex_usage':load(w/'observed-usage.local.json'),'runtime_usage':usage}
        receipt={'unit':unit,'role':rid,'status':result.status,'model':model,'error':result.error,'usage':usage,'seconds':result.duration,
            'calls_started':sum(load(x).get('calls_started',0) for x in (w/'agents').glob('*/attempt.json')),'registered':registered,
            'cost':'unknown','protected_changes':changed,'original_narrated_QA':True,'warnings':result.warnings}
        atomic_json(w/'receipt.local.json',receipt)
        print(json.dumps({k:receipt[k] for k in ('unit','status','error','seconds','calls_started','usage')},ensure_ascii=False),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('unit',choices=UNITS);args=parser.parse_args();project=Project()
    try:asyncio.run(project.run(args.unit))
    finally:project.store.close()
