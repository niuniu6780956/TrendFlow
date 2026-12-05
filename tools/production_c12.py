"""Bounded C.12 production: immutable inputs, one permit per role, no retries.

Uses the existing AgentRuntime (including normal narrated production QA), original
model bindings and ArtifactStore. Raw evidence and media remain local.
"""
import argparse,asyncio,hashlib,json,shutil
from pathlib import Path
import jsonschema
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry,AgentTask
from trendflow.agents.base import ArtifactInput
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.cli import existing_codex_factory
from trendflow.collaboration import CollaborationStore
from trendflow.collaboration.artifacts import ArtifactStore,file_hash
from trendflow.collaboration.store import digest
from trendflow.gateway.config import atomic_json

OUT=ROOT/'reports/collaboration/c12'
LIMITS={'creation':3,'correction':3,'preproduction':7,'timing':2,'technical':3,'review':4}
GROUPS={'creation':{'head_writer','storyboard_director','content_reviewer'},'correction':{'head_writer','storyboard_director','content_reviewer'},
 'preproduction':{'art_director','motion_designer','asset_researcher','music_director','voice_director','editing_director','sound_designer'},
 'timing':{'storyboard_director','content_reviewer'},'technical':{'animation_engineer','composition_engineer','qa_engineer'},
 'review':{'visual_reviewer','audiovisual_reviewer','audience_reviewer','content_reviewer'}}

def load(path):return json.loads(Path(path).read_text(encoding='utf8'))

def permit_matches(permit,current):
    return permit==current and permit['max_calls']==1 and permit['group'] in LIMITS

class Production:
    def __init__(self):
        OUT.mkdir(parents=True,exist_ok=True)
        self.store=CollaborationStore(OUT/'registry');self.artifacts=ArtifactStore(self.store)
        self.registry=AgentRegistry();self.runtime=AgentRuntime(self.registry,codex_factory=existing_codex_factory)
        info=OUT/'project.local.json'
        if not info.exists():
            pid=self.store.create('Ada Lovelace independent narrated 10s production test','manual',10)
            atomic_json(info,{'production_id':pid,'baseline':'6a30853','production_model':load(ROOT/'config/production.json')['model'],
              'bindings':{k:r.model_alias for k,r in self.registry.roles.items()},'tts_max':1,'release_authorized':False})
        self.info=load(info);self.pid=self.info['production_id']
        assert self.info['bindings']=={k:r.model_alias for k,r in self.registry.roles.items()}
        assert load(ROOT/'config/production.json')['model']==self.info['production_model']=='gpt-6.1-sol'
    def register(self,path,kind,slot,parents=(),creator='host',task=None):
        return self.artifacts.register(self.pid,path,kind,slot=slot,creator_role=creator,creator_task_id=task,parents=parents,validated=True)
    def seed(self,name,value):
        p=OUT/'seeds'/(name+'.json');p.parent.mkdir(exist_ok=True);atomic_json(p,value)
        return self.register(p,name,'seed/'+name)
    def formal(self,unit,name):
        receipt=load(OUT/unit/'receipt.local.json')
        if receipt['status']!='completed':raise ValueError('Required upstream did not complete: '+unit)
        aid=next(x['artifact_id'] for x in receipt['registered'] if x['artifact_type']==name)
        a,p=self.artifacts.verify(self.pid,aid)
        return a,(load(p) if p.suffix=='.json' else p.read_text(encoding='utf8'))
    def preproduction_passed(self):
        unit='preproduction_review_revision' if (OUT/'preproduction_review_revision/receipt.local.json').exists() else 'preproduction_review'
        try:return self.formal(unit,'content-review.json')[1]['verdict']=='pass' and not self.formal(unit,'content-review.json')[1]['issues']
        except (OSError,ValueError,StopIteration):return False
    def current_formal(self,unit,name):
        revised=unit+'_revision'
        return self.formal(revised if (OUT/revised/'receipt.local.json').exists() else unit,name)
    async def run(self,unit):
        w=OUT/unit;spec=load(w/'input.local.json');group=spec['group'];rid=spec['role']
        if rid not in GROUPS[group]:raise ValueError('Role not authorized in group')
        if group in ('preproduction','technical','review','timing') and not self.preproduction_passed():raise ValueError('Preproduction content gate closed')
        for dep in spec.get('dependencies',[]):
            if load(OUT/dep/'receipt.local.json')['status']!='completed':raise ValueError('Dependency not complete')
        role=self.registry.get(rid)
        for aid in spec.get('parents',[]):self.artifacts.verify(self.pid,aid)
        inputs=[ArtifactInput(**a) for a in spec['inputs']]
        for a in inputs:
            if a.path:
                p=w/a.path
                if not p.resolve().is_relative_to(w.resolve()) or file_hash(p)!=a.sha256:raise ValueError('Input media/file changed')
        handoff=load(w/'handoff-manifest.local.json') if (w/'handoff-manifest.local.json').exists() else {}
        for name,value in handoff.items():
            path=w/'technical'/name
            if not path.resolve().is_relative_to((w/'technical').resolve()) or file_hash(path)!=value:raise ValueError('Technical handoff changed')
        task=AgentTask(role_id=rid,production_id=self.pid,objective=spec['objective'],input_artifacts=inputs,
            max_output_tokens=spec.get('output_tokens',role.output_budget),timeout=600 if role.model_family=='Codex' else 240,
            read_timeout=None if role.model_family=='Codex' else 180,allowed_tools=list(role.allowed_tools))
        state=self.runtime.availability(role,retry_transient=True,text_reference=any(a.artifact_type=='style_reference' for a in inputs))
        binding={'alias':role.model_alias,'model':state.get('model_id'),'provider':state.get('provider'),'protocol':state.get('protocol')}
        if role.model_family=='Codex':binding['model']=self.info['production_model']
        permit={'unit':unit,'group':group,'role':rid,'model':binding,'task':task.model_dump(),
            'input_signature':digest(spec),'parent_hashes':{aid:self.artifacts.verify(self.pid,aid)[0]['content_hash'] for aid in spec.get('parents',[])},
            'technical_input_hashes':handoff,
            'max_calls':1,'cost':'unknown','automatic_retries':0,'full_video_uploads':sum(a.artifact_type=='video' for a in inputs)}
        # Save a concrete input-bound preview before the durable one-use reservation.
        atomic_json(w/'preview.local.json',permit)
        assert permit_matches(load(w/'preview.local.json'),permit)
        entries=list(OUT.glob('*/permit.local.json'))
        if len([p for p in entries if load(p)['group']==group])>=LIMITS[group]:raise ValueError('Group budget exhausted')
        if any(load(p)['group']==group and load(p)['role']==rid for p in entries):raise ValueError('Role already reserved in this authorized round')
        with (w/'permit.local.json').open('x',encoding='utf8') as f:json.dump(permit,f,ensure_ascii=False,indent=2)
        self.store.event(self.pid,'single_task_authorized','C.12批量授权中的独立单次许可；绑定实际输入，无重试。',unit,rid,signature=digest(permit))
        result=await self.runtime.run(task,w,allow_paid=True,allow_media=bool(spec.get('allow_media')),
            allow_codex=role.model_family=='Codex',retry_unavailable=True)
        value=self.runtime.sanitize(result.model_dump());atomic_json(w/'result.local.json',value)
        protected={name:sha for name,sha in handoff.items() if name.startswith('narration/') or name=='audio/narration.wav'
            or (rid in ('composition_engineer','qa_engineer') and name.startswith('src/'))
            or (rid=='qa_engineer' and (name.startswith('audio/') or name=='out/final.mp4'))}
        changed=[name for name,value in protected.items() if not (w/'technical'/name).is_file() or file_hash(w/'technical'/name)!=value]
        if changed:
            result.status='failed';result.error={'code':'PROTECTED_HANDOFF_CHANGED','files':changed}
        registered=[]
        if result.status=='completed':
            with self.store.transaction():
                for a in result.artifacts:
                    p=Path(a['path']);assert file_hash(p)==a['sha256']
                    kind=p.name if a['kind']=='validated_deliverable' else 'technical_file'
                    registered.append(self.register(p,kind,unit+'/'+p.relative_to(w).as_posix(),spec.get('parents',[]),rid,task.task_id))
        receipt={'unit':unit,'role':rid,'status':result.status,'error':result.error,'model':binding,
            'usage':result.usage,'duration':result.duration,'cost':'unknown','registered':registered,
            'calls_started':sum(load(p).get('calls_started',0) for p in (w/'agents').glob('*/attempt.json')),
            'original_qa_profile':not self.runtime.isolated_technical_acceptance,'warnings':result.warnings}
        receipt['protected_handoff_changes']=changed
        atomic_json(w/'receipt.local.json',receipt)
        self.store.event(self.pid,'agent_completed' if result.status=='completed' else 'agent_failed','C.12单次结果已记录，未自动重试。',unit,rid,status=result.status)
        print(json.dumps({k:receipt[k] for k in ('unit','status','error','model','usage','duration','calls_started')},ensure_ascii=False),flush=True)
        return receipt

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('unit');args=parser.parse_args()
    p=Production()
    try:asyncio.run(p.run(args.unit))
    finally:p.store.close()
