"""Reusable application service; role execution delegates to the existing Scheduler.

The SQLite collaboration store owns truth. Host stage receipts are hash checked;
uncertain billable attempts are never replayed on resume. No production is published.
"""
import asyncio
import json
import shutil
from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph,START,END
from ..config import ROOT
from ..agents import AgentRegistry
from ..agents.runtime import AgentRuntime
from ..collaboration import CollaborationStore
from ..collaboration.artifacts import ArtifactStore,file_hash
from ..collaboration.models import ProductionTask,TeamPlan,InputBinding
from ..collaboration.planning import install_plan
from ..collaboration.scheduler import Scheduler
from ..collaboration.store import digest,now
from ..gateway.config import atomic_json
from .config import ProductionConfig
from .executor import codex_factory

STAGES=('sources','content','voice','design','source','render','technical','review','repair','deliver')
STAGE_CN=dict(zip(STAGES,('研究来源','内容规划与制作前审核','真实配音与时间轴','视觉及声音准备','动画源码开发','宿主视频渲染','独立技术验收','完整视频审片','局部定向修订','本地候选交付')))
TECH=('animation_engineer','composition_engineer','qa_engineer')
STYLE={
 'modern_editorial':['深色空间层次、克制青绿配色、大字强主次','连续运动转场，避免卡片堆叠'],
 'knowledge':['简明图示、概念逐步显现、图文安全区','使用原创几何元素解释机制'],
 'tech_documentary':['深蓝与暖白、电影式景深、线网结构','严禁装饰性伪数据'],
 'data_viz':['数据必须来自已核实输入，坐标与单位明确','用运动展示数值关系，禁止捏造趋势'],
 'custom':['以用户明确的创作要求为唯一风格依据']}


class ProductionBlocked(Exception):pass


class StudioRuntime(AgentRuntime):
    """Stage only host-registered, hash-bound technical inputs before normal runtime."""
    def __init__(self,app):
        self.app=app
        super().__init__(app.registry,codex_factory=codex_factory,technical_duration_limit=60,creative_memory=app.creative_memory)
    async def run(self,task,workspace,**permissions):
        if task.role_id in TECH:
            manifest=self.app.body().get('technical_inputs',{}).get(task.role_id,{})
            for name,aid in manifest.items():
                a,source=self.app.artifacts.verify(self.app.pid,aid)
                target=Path(workspace)/name
                if (Path(name).parts[0] not in ('src','assets','audio','out','qa','narration','storyboard')
                    or not target.resolve().is_relative_to(Path(workspace).resolve())):
                    raise ValueError('Unsafe technical handoff')
                target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
        result=await super().run(task,workspace,**permissions)
        if task.role_id in TECH:
            changed=[]
            for name,aid in manifest.items():
                if name.startswith(('audio/','narration/','storyboard/','assets/')) or (task.role_id!='animation_engineer' and name.startswith(('src/','out/'))):
                    a,_=self.app.artifacts.verify(self.app.pid,aid)
                    path=Path(workspace)/'technical'/name
                    if not path.is_file() or file_hash(path)!=a['content_hash']:changed.append(name)
            if changed:
                result.status='failed';result.error={'code':'PROTECTED_HANDOFF_CHANGED','files':changed};result.artifacts=[]
        return result


class ProductionApp:
    def __init__(self,config:ProductionConfig,*,resume=False,allow_paid=False,allow_tts=False,allow_media=False,registry=None,creative_memory=None,authorizer=None):
        self.authorizer=authorizer
        self.config=config;self.root=Path(config.output_dir).resolve()
        self.root.mkdir(parents=True,exist_ok=True)
        self.store=CollaborationStore(self.root/'registry');self.artifacts=ArtifactStore(self.store)
        self.registry=registry or AgentRegistry();self.permissions=(allow_paid,allow_tts,allow_media)
        self.creative_memory=creative_memory
        identity=self.root/'project.local.json'
        if identity.exists():
            if not resume:raise ValueError('Project exists; use resume, never silently restart billing')
            info=json.loads(identity.read_text(encoding='utf8'))
            if info['config_hash']!=config.signature:raise ValueError('Resume configuration changed')
            self.pid=info['production_id']
        else:
            if resume:raise ValueError('No project to resume')
            self.pid=self.store.create(config.topic,'staged',config.duration)
            atomic_json(identity,{'production_id':self.pid,'config_hash':config.signature})
            body=self.body();body.update(studio={'version':'D.1','config':config.model_dump(),
                'stages':{},'units':{},'status':'planned','video_version':0,'publication':'not_authorized'},
                structure=config.structure(),single_task_usage_policy='record_only',budget_policy='record_only',
                bindings={k:r.model_alias for k,r in self.registry.roles.items()})
            self.store.put(self.pid,body)
        if self.body()['bindings']!={k:r.model_alias for k,r in self.registry.roles.items()}:
            raise ValueError('Original role bindings changed')
        self.runtime=StudioRuntime(self);self.scheduler=Scheduler(self.store,self.runtime)
        routes={rid:self.route(rid) for rid in self.registry.roles}
        body=self.body()
        if 'route_signatures' not in body['studio']:
            body['studio']['route_signatures']=routes;self.store.put(self.pid,body)
        elif body['studio']['route_signatures']!=routes:
            raise ValueError('Model, provider, protocol or role contract changed; new authorization required')
        self.workspace=Path(self.body()['studio'].get('workspace',str(self.root/'candidate-v1')))

    def body(self):return self.store.body(self.pid)
    def route(self,rid):
        role=self.registry.get(rid)
        if role.model_family!='Codex' and role.model_alias not in self.registry.gateway.models:
            return {'alias':role.model_alias,'status':'unconfigured'}
        return self.scheduler.binding({'role_id':rid})
    def close(self):self.store.close()
    def update(self,**values):
        body=self.body();body['studio'].update(values);self.store.put(self.pid,body)
    def event(self,kind,text,**details):
        self.store.event(self.pid,kind,text,**details)
        print(json.dumps({'event':kind,'message':text,**details},ensure_ascii=False),flush=True)

    def register(self,value,kind,slot,parents=()):
        path=self.root/'inputs'/f'{digest([slot,value])}.json';path.parent.mkdir(exist_ok=True)
        atomic_json(path,value)
        prior=[a for a in self.store.artifacts(self.pid) if a['slot']==slot]
        if prior:
            latest=max(prior,key=lambda a:a['version'])
            if latest['content_hash']==file_hash(path) and latest['parent_artifact_ids']==list(parents):
                self.artifacts.verify(self.pid,latest['artifact_id']);return latest['artifact_id']
        return self.artifacts.register(self.pid,path,kind,slot=slot,creator_role='host',parents=parents,validated=True)['artifact_id']

    def load(self,aid):
        a,p=self.artifacts.verify(self.pid,aid)
        return json.loads(p.read_text(encoding='utf8')) if p.suffix=='.json' else p.read_text(encoding='utf8')

    def output(self,task,name):
        row=self.store.task(self.pid,task)
        if row['status']!='completed':raise ProductionBlocked(task+':'+str(row.get('reason')))
        a=next(a for a in self.store.artifacts(self.pid) if a['artifact_id'] in row['artifact_ids'] and a['artifact_type']==name)
        return a['artifact_id'],self.load(a['artifact_id'])

    def capabilities(self):
        selected={'researcher','hook_director','head_writer','storyboard_director','content_reviewer',*TECH,'audiovisual_reviewer'}
        if self.config.prepared_content_manifest:
            from .prepared import SKIPPED_ROLES
            selected-=set(SKIPPED_ROLES)
        rows=[]
        for rid,role in self.registry.roles.items():
            state=self.runtime.availability(role)
            status=state.get('status','unknown')
            # Existing failed Claude routes remain explicitly excluded, without paid probes.
            known_unavailable=status in ('unavailable','disabled')
            rows.append({'role':rid,'alias':role.model_alias,'required':rid in selected,
                'state':'temporarily_unavailable' if known_unavailable else {'ready':'available','unconfigured':'missing_configuration','awaiting_authorization':'awaiting_authorization'}.get(status,status),
                'selection':'selected' if rid in selected else 'nonessential_skipped' if self.config.team=='reduced' else 'required',
                'evidence':'historical failed channel; no new probe' if known_unavailable else 'local availability only, not a fresh model test',
                'model_id':state.get('model_id'),'protocol':state.get('protocol')})
        return rows

    def reserve(self,key,group,preview):
        from ..workbench.control import checkpoint
        checkpoint()
        if self.authorizer:self.authorizer.consume(self,key,group,preview)
        if not self.authorizer and not self.permissions[0] and group!='tts':raise ProductionBlocked('Paid execution not authorized')
        if not self.authorizer and group=='tts' and not self.permissions[1]:raise ProductionBlocked('TTS not authorized')
        with self.store.transaction():
            body=self.body();units=body['studio']['units']
            if key in units:raise ProductionBlocked('Existing or uncertain one-use unit; never replay: '+key)
            if sum(u['group']==group for u in units.values())>=getattr(self.config.budgets,group):
                raise ProductionBlocked('Budget exhausted: '+group)
            units[key]={'group':group,'preview':preview,'reserved_at':now(),'cost':'unknown'}
            self.store.put(self.pid,body)
        atomic_json(self.root/'permits'/f'{key}.local.json',preview)

    async def role(self,key,rid,objective,inputs,*,deps=(),group='content',stage=None,media=()):
        from ..workbench.control import checkpoint
        checkpoint()
        if (not self.permissions[0] and not self.authorizer) or group not in ('content','preproduction','technical','review','revision'):
            raise ProductionBlocked('Agent execution requires its own paid-unit authorization; TTS permission is separate')
        if self.route(rid)!=self.body()['studio']['route_signatures'][rid]:
            raise ProductionBlocked('Route/contract changed before request')
        if self.route(rid).get('status')=='unconfigured':raise ProductionBlocked('Required role missing model configuration: '+rid)
        existing=next((t for t in self.store.tasks(self.pid) if t['spec']['task_id']==key),None)
        if existing:
            if existing['status']=='completed':return existing
            if self.store.attempts(self.pid,key) or key in self.body()['studio']['units']:
                raise ProductionBlocked('Failed/uncertain task retained; no automatic retry: '+key)
        role=self.registry.get(rid)
        availability=self.runtime.availability(role)
        if availability.get('status') in ('unavailable','disabled','unconfigured','capability_missing'):
            raise ProductionBlocked('Known unavailable or missing route, no paid probe: '+rid)
        inputs=dict(inputs)
        if not existing and self.creative_memory and 'brief' in inputs:
            from ..creative_memory.integration import bind_brief
            brief,context=bind_brief(self.creative_memory,rid,self.load(inputs['brief']),project_id=self.pid)
            snapshot=self.register(context,'creative_snapshot',key+'/creative-snapshot')
            inputs['brief']=self.register(brief,'brief',key+'/memory-bound-brief',[inputs['brief'],snapshot])
        bindings=[InputBinding(artifact_type=k,artifact_id=v) for k,v in inputs.items()]
        if not existing:
            task=ProductionTask(task_id=key,production_id=self.pid,role_id=rid,objective=objective,
                dependencies=list(deps),required_artifacts=bindings,expected_artifacts=list(role.output_schema['properties']['deliverables']['properties']),
                allowed_tools=role.allowed_tools,output_budget=min(role.output_budget,self.config.budgets.output_tokens),
                timeout=1200 if rid in TECH else 240,stage=stage or 'studio_'+group,authorization_scope='studio_d1')
            tasks=[ProductionTask.model_validate(t['spec']) for t in self.store.tasks(self.pid)]+[task]
            install_plan(self.store,self.registry,self.artifacts,self.pid,TeamPlan(source='user_approved',tasks=tasks,
                note='D.1 explicit reduced team, deterministic host planning/style; unchanged role bindings'))
        kwargs={} if rid in TECH else {'attempt_read_timeout':180,'attempt_timeout':240}
        preview=self.scheduler.preview(self.pid,key,single_task=True,**kwargs)
        preview_record={**preview,'cost':'unknown','media_ids':list(media),'automatic_retries':0}
        if media and not self.permissions[2]:raise ProductionBlocked('Full media upload not authorized')
        self.reserve(key,group,preview_record)
        self.scheduler.authorize(self.pid,key,preview,paid=rid not in TECH,codex=rid in TECH,
            media_ids=media,retry_transient=False if self.authorizer else True)
        self.event('studio_role','正在执行岗位；本任务最多一次。',role=rid,task=key)
        await self.scheduler.run_once(self.pid,key)
        checkpoint()
        row=self.store.task(self.pid,key)
        if row['status']!='completed':raise ProductionBlocked(key+':'+str(row.get('reason')))
        return row

    def brief(self,extra=()):
        return {'topic':self.config.topic,'audience':'普通中文观众','duration_seconds':min(self.config.duration,self.config.chapter_seconds),
            'genre':'explainer','preferences':[*STYLE[self.config.style],*self.config.requirements,*extra]}

    async def sources(self):
        if self.config.team!='reduced':
            blocked=[r['role'] for r in self.capabilities() if r['state'] in ('temporarily_unavailable','missing_configuration','capability_missing')]
            if blocked:raise ProductionBlocked('Full team unavailable; explicitly choose reduced team: '+','.join(blocked))
        if len(self.config.structure()['chapters'])>1:
            raise ProductionBlocked('Multi-chapter contract ready; automatic multi-chapter execution not yet accepted')
        if self.config.evidence_file:
            source=Path(self.config.evidence_file).resolve()
            data=json.loads(source.read_text(encoding='utf8'))
        else:
            from .sources import collect
            data=await collect(self)
        import jsonschema
        jsonschema.validate(data,self.registry.get('researcher').input_schema['properties']['evidence'])
        from ..gateway.security import nonsecret
        nonsecret(data)
        self.evidence=self.register(data,'evidence','evidence/raw')
        body=self.body();body['studio']['inputs']={'evidence':self.evidence};self.store.put(self.pid,body)
        self.event('sources_verified','已登记实际来源正文与哈希；来源存在不等于事实全部独立核验。')

    async def content(self):
        inputs=self.body()['studio']['inputs'];evidence=inputs['evidence']
        n=max(3,min(10,round(self.config.duration/5)))
        if self.config.prepared_content_manifest:
            from .prepared import load
            prepared=load(self.config.prepared_content_manifest,self.registry,root=ROOT,require_confirmed=True)
            if prepared['values']['evidence']!=self.load(evidence):raise ProductionBlocked('Prepared evidence differs from production source input')
            facts=self.register(prepared['values']['facts'],'facts','facts/external-confirmed',[evidence])
            s=prepared['values']['script'];text=prepared['values']['narration']
            script=self.register(s,'script.json','external/script',[facts,evidence])
            narration=self.register(text,'narration.md','external/narration',[script])
            b=self.register(self.brief(['用户已确认的外部双稿不可改写；开场采用用户确认的创作方案，不冒充研究员、开场导演或主编剧产物。']),'brief','brief/external-content')
            content_dependencies=[]
            self.update(external_content={'signature':prepared['signature'],'origin':prepared['origin'],'skipped_roles':prepared['skipped_roles'],'formal_Agent_deliverables':False})
            self.event('external_content_accepted','已核对用户确认的外部资料与双稿；未调用研究员、开场导演或主编剧。')
        else:
            brief=self.register(self.brief(['只使用给定来源，不添加来源外事实。所有来源陈述明确归因；不得将source_claim升级为verified。']), 'brief','brief/research')
            await self.role('research','researcher','研究给定主题，从实际输入提取少量可追溯事实。保留准确source_id和逐字quote；不要扩展新事实。',{'brief':brief,'evidence':evidence})
            research,report=self.output('research','research-report.json')
            facts=self.register(report['findings'],'facts','facts/current',[research,evidence])
            b=self.register(self.brief(), 'brief','brief/content')
            await self.role('hook','hook_director','设计三种开场并选择一种，主题在前2秒可见，只围绕原事实，不引入夸大断言。',{'brief':b,'facts':facts,'evidence':evidence},deps=['research'])
            hook,h=self.output('hook','hook-plan.json')
            hook_input=self.register({k:h[k] for k in ('opening','duration_seconds')},'hook','host/hook-adapter',[hook])
            n=max(3,min(10,round(self.config.duration/5)))
            story=self.register({'main_question':self.config.topic,'beats':[{'start':i*self.config.duration/n,'end':(i+1)*self.config.duration/n,
                'purpose':['直接提出问题','逐步解释机制','用图示归纳'][min(2,i//max(1,n//3))],
                'evidence_ids':[f['source_id'] for f in report['findings']]} for i in range(n)]},'story','host/director-plan',[facts])
            b=self.register(self.brief([f'目标口播约{int(self.config.duration*3)}至{int(self.config.duration*3.7)}汉字；预留至少2秒结尾，不加速口播。',
                '证据外结论不要写；source_claim必须来源限定前置。每句尽量短，利于字幕。',
                'narration.md只能是segments.text逐段换行拼接，不能有标题或说明。']), 'brief','brief/writer')
            await self.role('writer','head_writer','生成短小、清楚、可核对的中文解说双稿。严格保持事实ID，不制造额外历史或性能结论。',
                {'brief':b,'facts':facts,'evidence':evidence,'story':story,'hook':hook_input},deps=['hook','research'])
            script,s=self.output('writer','script.json');narration,text=self.output('writer','narration.md')
            if '\n'.join(seg['text'] for seg in s['segments']).strip()!=text.strip():raise ProductionBlocked('Double manuscript mismatch')
            content_dependencies=['writer']
        art=self.register({'visual_language':self.config.style,'rules':[*STYLE[self.config.style],*self.config.requirements,
            '字幕位于画面底部安全区，主视觉不与字幕重叠；禁止使用未授权私人图片。']},'art_direction','host/user-style')
        script_text=self.register({'text':text,'fact_ids':list(dict.fromkeys(f for seg in s['segments'] for f in seg['fact_ids']))},'script','host/script-adapter',[script,narration])
        await self.role('storyboard','storyboard_director',f'为{self.config.duration}秒原创程序动画规划{n}镜。时间轴从0到目标时长连续无空隙；每镜end严格大于start。证据ID使用source_id。不可新增事实。',
            {'brief':b,'script':script_text,'facts':facts,'art_direction':art},deps=content_dependencies)
        board,_=self.output('storyboard','storyboard.json')
        reviewbrief=self.register(self.brief(['本次为制作前内容审核：严格验证来源、事实ID、引用、双稿、分镜。尚未生成的媒体仅记limitations，不冒充通过。',
            '文稿、旁白与分镜均作为真实依赖附带，完整复核。']), 'brief','brief/preproduction-review')
        await self.role('content_review','content_reviewer','执行制作前内容审核，所有原始事实恰好审核一次，claim_id逐字复制。不能修改ID或降低证据要求。',
            {'brief':reviewbrief,'script':script_text,'facts':facts,'evidence':evidence},deps=[*content_dependencies,'storyboard'],stage='preproduction_review')
        review,r=self.output('content_review','content-review.json')
        if r['verdict']!='pass' or r['issues']:raise ProductionBlocked('Preproduction review not accepted: '+r['verdict'])
        self.artifacts.freeze(self.pid,[script,narration,board,review])
        inputs.update(facts=facts,script=script,narration=narration,script_text=script_text,board=board,art=art,review=review)
        body=self.body();body['studio']['inputs']=inputs;self.store.put(self.pid,body)
        self.event('content_accepted','制作前审核通过，已冻结文稿、分镜和报告的实际版本。')

    async def voice(self):
        from .host import synthesize
        inputs=self.body()['studio']['inputs']
        synthesize(self,inputs)

    async def design(self):
        from .host import prepare_design
        prepare_design(self)

    def technical_manifest(self,rid):
        allowed=('assets','audio','narration','storyboard','src')+ (('out','qa') if rid!='animation_engineer' else ())
        manifest={}
        for folder in allowed:
            for path in (self.workspace/folder).rglob('*'):
                if path.is_file() and path.stat().st_size<=20_000_000 and path.suffix.lower() in ('.json','.js','.mjs','.html','.css','.svg','.wav','.mp4','.png','.ttf','.txt'):
                    name=path.relative_to(self.workspace).as_posix()
                    h=file_hash(path)
                    source_parents=[a['artifact_id'] for a in self.store.artifacts(self.pid)
                        if a['content_hash']==h and a.get('creator_role') in TECH]
                    parents=list(dict.fromkeys([*self.body()['studio']['inputs'].values(),*source_parents]))
                    a=self.artifacts.register(self.pid,path,'technical_file',slot='handoff/'+rid+'/'+name,creator_role='host',parents=parents,validated=True)
                    manifest[name]=a['artifact_id']
        body=self.body();body.setdefault('technical_inputs',{})[rid]=manifest;self.store.put(self.pid,body)
        return manifest

    async def technical_role(self,rid,key,objective,group='technical'):
        i=self.body()['studio']['inputs'];board=self.load(i['board'])
        manifest=self.technical_manifest(rid)
        spec=self.register({'width':self.config.width,'height':self.config.height,'fps':self.config.fps,'duration':self.config.duration,
            'approved_commands':['node static checks','python tools/request_render.py --mode final'], 'input_files':list(manifest)},'technical_spec',key+'/spec',list(manifest.values()))
        brief=self.register(self.brief(['技术任务使用已冻结输入。只在src写源码，不修改配音、字幕、分镜、工具或审核。',
            '禁止在沙箱内启动Chrome，渲染仅调用现有RenderBridge；不得调用付费模型或TTS。',
            '动画必须实现window.READY=true和确定性window.render(t)，同一时间重复渲染逐字节一致，禁止随机数或依赖上一帧状态。',
            '字幕DOM必须唯一data-role=caption，按narration/captions.json实际时间显示，1080p字号至少40，底部安全区。']), 'brief',key+'/brief')
        values={'brief':brief,'technical_spec':spec}
        if rid in ('animation_engineer','composition_engineer'):
            values['shots']=self.register(board['shots'],'shots',key+'/shots',[i['board']])
        if rid=='animation_engineer':
            values.update(art_direction=i['art'],motion_design=self.register({'movements':['根据每镜内容创建原创可视化，连续缓动、有层次，无纸张模板硬编码','按真实字幕边界组织信息，语音结束后保留有意义的视觉总结'],
                'timing_basis':'narration/timeline.json measured PCM and provider timestamps'},'motion_design','host/user-motion',[i['board'],i['speech']]))
        if rid=='composition_engineer':values['speech_timeline']=i['speech']
        dependencies=['content_review']
        if rid!='animation_engineer':
            for task in self.store.tasks(self.pid):
                if task['status']=='completed' and task['spec']['role_id']=='animation_engineer':dependencies.append(task['spec']['task_id'])
        if rid=='qa_engineer':
            for task in self.store.tasks(self.pid):
                if task['status']=='completed' and task['spec']['role_id']=='composition_engineer':dependencies.append(task['spec']['task_id'])
        await self.role(key,rid,objective,values,deps=dependencies,group=group)
        return self.store.attempts(self.pid,key)[0]

    async def source(self):
        try:
            await self.technical_role('animation_engineer','animation','根据当前主题、真实分镜和语音时间轴编写完整原创HTML/CSS/JS动画源码。仅源码开发和Node静态检查，不启动Chrome。保存src/index.html及所有模块。输出正式构建报告，列明实际源码文件和确实执行的检查。')
        except ProductionBlocked:
            attempts=self.store.attempts(self.pid,'animation')
            checkpoint=Path(attempts[0]['workspace'])/'technical/src' if attempts else None
            if not checkpoint or not (checkpoint/'index.html').is_file():raise
            self.update(source_delivery='unvalidated_Codex_checkpoint_not_formal_build_report')
            self.event('source_checkpoint_retained','动画岗未通过，保留实际源码供宿主候选渲染，不冒充正式岗位通过。')
        attempt=self.store.attempts(self.pid,'animation')[0]
        actual=Path(attempt['workspace'])/'technical/src'
        if not (actual/'index.html').is_file():raise ProductionBlocked('No actual Codex animation source')
        shutil.copytree(actual,self.workspace/'src',dirs_exist_ok=True)
        self.event('source_delivered','已接收Codex真实源码；尚未将源码交付等同于视频渲染通过。')

    async def render(self):
        from ..render_bridge import RenderBridge
        from uuid import uuid4
        result=await asyncio.to_thread(RenderBridge(self.workspace).render,{'id':uuid4().hex,'mode':'final'})
        result['source_hashes']={str(p.relative_to(self.workspace)):file_hash(p) for p in (self.workspace/'src').rglob('*') if p.is_file()}
        result['renderer_sha256']=file_hash(self.workspace/'tools/render.mjs')
        atomic_json(self.root/'render.local.json',result)
        if not result.get('passed') or not (self.workspace/'out/final.mp4').exists():raise ProductionBlocked('Host render did not create validated MP4')
        self.update(video_version=1,workspace=str(self.workspace),video_path=str(self.workspace/'out/final.mp4'),delivery_grade='unreviewed_test_candidate')

    async def technical(self):
        from ..production.reviewer import technical_review,contact_sheets
        report,page=await asyncio.to_thread(technical_review,self.workspace,'v1')
        await asyncio.to_thread(contact_sheets,self.workspace,'v1',page)
        self.update(host_qa=report)
        # Independent roles never replace the host measurements. Failures remain explicit.
        for rid,key in [('composition_engineer','composition'),('qa_engineer','technical_qa')]:
            try:
                await self.technical_role(rid,key,'接收已经真实存在的源码、配音和MP4。独立核对'+('合成链路并输出render-report.json。保留源码和现有视频，不重新请求模型或TTS。' if rid=='composition_engineer' else '正常有口播生产技术指标，执行检查并输出technical-review.json。禁止使用恢复测试profile；未测项目必须明确记录。'))
            except ProductionBlocked as exc:self.event('independent_role_blocked',str(exc),role=rid)
        # A failed host QA still permits a labelled test candidate and full-video diagnosis.

    async def review(self):
        if self.authorizer and not self.authorizer.options().get('auto_review',False):
            self.update(film_review={'verdict':'unverified','reason':'User did not select automatic full-video model review; release remains blocked'})
            self.event('film_review_waiting','完整视频审片未选择执行；发布门禁仍阻塞。')
            return
        await self.review_video('film_review','review')

    async def review_video(self,key,group):
        path=self.workspace/'out/final.mp4'
        source_ids=[a['artifact_id'] for a in self.store.artifacts(self.pid) if a.get('creator_role')=='animation_engineer']
        a=self.artifacts.register(self.pid,path,'video',slot='video/final',creator_role='host_render',parents=list(self.body()['studio']['inputs'].values())+source_ids,validated=True)
        brief=self.register(self.brief(['接收的是完整有声MP4，不是抽帧。按实际时间检查开场、视觉层次、运动自然度、遮挡、字幕同步、转场、音乐及后半段节奏。',
            '每个问题在issue内注明严重度minor/major/blocking、起止秒，fix为可执行的局部修订。不要添加文稿外事实；只评当前实际文件。']), 'brief','brief/film-review')
        await self.role(key,'audiovisual_reviewer','对完整实际视频审片，具体说明观察到的画面与声音，问题对应时间段和严重度；不得只凭HTTP200判通过。',
            {'brief':brief,'video':a['artifact_id']},group=group,stage='studio_film_review',media=[a['artifact_id']])
        aid,report=self.output(key,'audiovisual-review.json')
        self.update(film_review=report,review_artifact=aid)

    async def repair(self):
        from ..production.reviewer import technical_review,contact_sheets
        from ..render_bridge import RenderBridge
        from uuid import uuid4
        for round_number in range(1,self.config.max_revisions+1):
            report=self.body()['studio'].get('film_review',{})
            if report.get('verdict')!='revise':return
            from .revisions import visual_revision_plan
            review_artifact=self.artifacts.verify(self.pid,self.body()['studio']['review_artifact'])[0]
            try:plan=visual_revision_plan(report,video_sha256=file_hash(self.workspace/'out/final.mp4'),
                report_sha256=review_artifact['content_hash'],duration=self.config.duration,
                round_number=round_number,max_rounds=self.config.max_revisions)
            except ValueError as exc:self.update(revision_blocked=str(exc));return
            text=json.dumps(plan,ensure_ascii=False)
            atomic_json(self.root/f'visual-revision-{round_number}.local.json',plan)
            prior=self.workspace
            target=self.root/f'candidate-v{round_number+1}'
            if target.exists():raise ProductionBlocked('Revision candidate already exists; no duplicate paid repair')
            shutil.copytree(prior,target,ignore=shutil.ignore_patterns('render-history','.render-requests','.render-results'))
            self.workspace=target
            key=f'visual_revision_{round_number}'
            await self.technical_role('animation_engineer',key,'只修复实际完整视频审核中指出的视觉或节奏问题。保留事实、文稿、配音、字幕时间、音乐及镜头边界，不执行研究或TTS。实际审核意见：'+text[:2200],group='revision')
            attempt=self.store.attempts(self.pid,key)[0]
            shutil.copytree(Path(attempt['workspace'])/'technical/src',target/'src',dirs_exist_ok=True)
            result=await asyncio.to_thread(RenderBridge(target).render,{'id':uuid4().hex,'mode':'final'})
            if not result.get('passed'):raise ProductionBlocked('Local revision render failed; original candidate preserved')
            measured,page=await asyncio.to_thread(technical_review,target,f'v{round_number+1}')
            await asyncio.to_thread(contact_sheets,target,f'v{round_number+1}',page)
            self.update(host_qa=measured,video_version=round_number+1,workspace=str(target),video_path=str(target/'out/final.mp4'))
            await self.review_video(f'film_revision_review_{round_number}','revision')
            self.event('local_revision_finished','已保存新版视频及复审；原视频、文稿和配音未覆盖。',round=round_number)

    async def deliver(self):
        body=self.body();studio=body['studio']
        studio['status']='test_candidate';studio['publication']='blocked_pending_complete_independent_reviews'
        studio['video_path']=str(self.workspace/'out/final.mp4')
        body['structure']['chapters'][0]['artifacts']=studio['inputs']
        body['structure']['chapters'][0].update(render='completed',review=studio.get('film_review',{}).get('verdict','unverified'))
        board=self.load(studio['inputs']['board'])
        body['structure']['chapters'][0]['scenes']=[{'id':'scene001','shots':[dict(s,visual_elements=[{'source':'original_programmatic','description':s['subject']}]) for s in board['shots']]}]
        self.store.put(self.pid,body)
        if self.creative_memory:
            candidates=[a['artifact_id'] for a in self.store.artifacts(self.pid)
                if a['creator_role'] in ('animation_engineer','host_render') and a['artifact_type'] in ('technical_file','video')][-12:]
            try:
                deposited=self.creative_memory.deposit_artifacts(self.store,self.pid,candidates,chapter_id='ch001')
                self.update(creative_candidates=[a['id'] for a in deposited])
            except (ValueError,OSError) as exc:
                self.event('creative_deposit_blocked','候选资产沉淀遇阻，不影响真实视频交付。',reason=str(exc))
        self.event('candidate_delivered','测试候选已交付；精简团队、缺失正式岗位及最终发布门禁继续保留。')

    def stage_cached(self,name):
        record=self.body()['studio']['stages'].get(name)
        if not record:return False
        if record['status']!='completed':raise ProductionBlocked('Unfinished stage requires diagnosis, no automatic replay: '+name)
        for aid in record.get('artifact_ids',[]):self.artifacts.verify(self.pid,aid)
        for relative,h in record.get('files',{}).items():
            path=self.root/relative
            if not path.is_file() or file_hash(path)!=h:raise ProductionBlocked('Cached stage output changed: '+relative)
        return True

    async def run(self):
        if self.config.production_mode=='manual_segments':
            raise ProductionBlocked('分段人工审核必须使用正式逐章输入和分段门禁；不运行原自动整图')
        # Separate application runner lease prevents simultaneous starts/resumes; Scheduler
        # retains its own existing per-task leases and provider/global concurrency limits.
        lock=self.root/'studio.running'
        import os,psutil
        if lock.exists():
            old=json.loads(lock.read_text())
            try:
                if old.get('created') and abs(psutil.Process(old['pid']).create_time()-old['created'])<.01:raise ProductionBlocked('Application runner already active')
            except psutil.NoSuchProcess:pass
            lock.unlink()
        with lock.open('x') as f:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time()},f)
        try:
            self.update(capabilities=self.capabilities())
            class Cursor(TypedDict):stage: str
            graph=StateGraph(Cursor)
            for index,name in enumerate(STAGES):
                async def step(state,name=name):
                    from ..workbench.control import checkpoint
                    checkpoint()
                    if self.stage_cached(name):
                        self.event('stage_reused','已核对产物哈希，复用完成阶段；未重新调用模型。',stage=name)
                        return {'stage':name}
                    self.update(current_stage=name,status='running')
                    self.event('stage_started','正在执行：'+STAGE_CN[name]+'。',stage=name)
                    await getattr(self,name)()
                    body=self.body();record={'status':'completed','at':now(),
                        'artifact_ids':[a['artifact_id'] for a in self.store.artifacts(self.pid)],'files':{}}
                    # Cache only outputs owned by this host stage, so later independent
                    # stage files do not make earlier receipts accidentally unverifiable.
                    if name in ('voice','source','render','technical','deliver'):
                        folders={'voice':['audio/narration.wav','narration/timeline.json','narration/captions.json'],
                            'source':['src/index.html'],'render':['out/final.mp4'],
                            'technical':['qa/v1/technical-review.json'],'deliver':['out/final.mp4']}[name]
                        if name=='source':folders=[str(p.relative_to(self.workspace)) for p in (self.workspace/'src').rglob('*') if p.is_file()]
                        record['files']={str((self.workspace/p).relative_to(self.root)):file_hash(self.workspace/p) for p in folders if (self.workspace/p).is_file()}
                    body['studio']['stages'][name]=record;self.store.put(self.pid,body)
                    return {'stage':name}
                graph.add_node(name,step)
                graph.add_edge(START if index==0 else STAGES[index-1],name)
            graph.add_edge(STAGES[-1],END)
            await graph.compile().ainvoke({'stage':'planning'})
        except Exception as exc:
            self.update(status='blocked',reason=self.runtime.sanitize(str(exc)))
            self.event('studio_blocked','生产遇阻，保留已完成产物和付费尝试；不会自动重试。',reason=self.runtime.sanitize(str(exc)))
        finally:
            lock.unlink(missing_ok=True)
            self.write_summary()
        return self.body()['studio']

    def write_summary(self):
        studio=self.body()['studio'];attempts=[]
        for task in self.store.tasks(self.pid):
            for a in self.store.attempts(self.pid,task['spec']['task_id']):
                attempts.append(a)
        atomic_json(self.root/'status.local.json',self.runtime.sanitize({'production_id':self.pid,**studio,'attempts':attempts}))
