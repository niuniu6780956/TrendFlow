"""Segment role adapters over the existing Scheduler, never a second dispatcher.

Preparing an immutable task or inspecting availability is not authorization.
This module does not create grants, synthesize speech, upload media, or retry.
"""
from pathlib import Path
import json
import re
import jsonschema
from ..agents import AgentRegistry
from ..agents.runtime import AgentRuntime
from ..collaboration.scheduler import Scheduler
from ..collaboration.models import InputBinding, ProductionTask, TeamPlan
from ..collaboration.planning import install_plan
from ..collaboration.artifacts import file_hash
from ..collaboration.store import digest, now
from ..gateway.config import atomic_json
from ..gateway.security import nonsecret
from .imports import ImportedFile, document

PROFESSIONAL_ROLES=('visual_reviewer','audiovisual_reviewer','audience_reviewer')
PRODUCTION_ROLES=('art_director','motion_designer','animation_engineer','composition_engineer','qa_engineer')
REWORK_ROLES={
    'visual':('art_director','motion_designer','animation_engineer','composition_engineer','qa_engineer'),
    'transition':('storyboard_director','editing_director','animation_engineer','composition_engineer','qa_engineer'),
    'content':('head_writer','storyboard_director','content_reviewer'),
    'facts':('fact_checker','content_reviewer'),
    'voice':('voice_director','editing_director','sound_designer'),
    'audio':('music_director','sound_designer','composition_engineer','qa_engineer'),
    'timing':('editing_director','motion_designer','animation_engineer','composition_engineer','qa_engineer'),
    'technical':('qa_engineer','animation_engineer','composition_engineer'),
}


def bounded_project_context(value=None):
    """Finite explicit project inputs, never inferred global user preferences."""
    value=dict(value or {})
    allowed={'requirements','priority','review_priority','feedback','experiences','source','signature','plan_version'}
    if set(value)-allowed:raise ValueError('项目创作上下文字段不允许')
    nonsecret(value)
    requirements=value.get('requirements',[])
    if not isinstance(requirements,list) or len(requirements)>20 or any(not isinstance(s,str) or len(s)>500 for s in requirements):
        raise ValueError('片段创作要求超过有限上下文')
    for kind in ('feedback','experiences'):
        rows=value.get(kind,[])
        if not isinstance(rows,list) or len(rows)>5 or any(not isinstance(r,dict) for r in rows):raise ValueError('项目反馈与经验必须为有限来源记录')
    if len(json.dumps(value,ensure_ascii=False).encode('utf8'))>8000:raise ValueError('项目创作上下文超过8KB')
    return {'scope':'project_only','input':value,'not_global_preference':True,
            'source':'explicit_caller_context; source/confirmation must be verified by project application'}


def classify_rework(text,creative_plan=None):
    """Finite local classification; a model is needed for ambiguous authoring."""
    if not isinstance(text,str) or not 1<=len(text.strip())<=4000:raise ValueError('明确的返工意见不能为空或过长')
    nonsecret(text);plan=creative_plan or {}
    kind=plan.get('kind','visual')
    if any(w in text for w in ('事实错误','证据错误','事实有误','错误事实')):kind='facts'
    elif any(w in text for w in ('转场','衔接生硬')):kind='transition'
    elif any(w in text for w in ('解码失败','黑帧','削波','丢帧')):kind='technical'
    elif not creative_plan:
        if any(w in text for w in ('文稿','表达不清','文案','事实')):kind='content'
        elif any(w in text for w in ('旁白','配音','音色')):kind='voice'
        elif any(w in text for w in ('音乐','混音','音量')):kind='audio'
        elif any(w in text for w in ('节奏','时长','太慢','加速')):kind='timing'
    local=kind=='visual' and bool(plan.get('patches')) and plan.get('requires_model') is False
    roles=() if local else REWORK_ROLES.get(kind,REWORK_ROLES['visual'])
    preserved=['other_segments']
    if kind not in ('content','facts'):preserved+=['formal_script','facts','evidence']
    if kind not in ('content','facts','voice'):preserved+=['real_voice','provider_timestamps','captions']
    return {'kind':kind,'roles':list(roles),'local_patch_available':local,
            'requires_tts':kind in ('voice','content'),'preserve':preserved,
            'requires_professional_review':True,'model_calls':0 if local else len(roles),
            'new_tts_authorization_required':kind in ('voice','content'),
            'origin':'deterministic_local_classification_not_model','fee':'unknown',
            'automatic_retry':False,'automatic_execute':False}


class SegmentTaskAdapter:
    """Owns no execution loop; every actual call uses Scheduler.run_once."""
    def __init__(self,app,*,registry=None,runtime=None):
        self.app=app;self.registry=registry or AgentRegistry()
        self.runtime=runtime or AgentRuntime(self.registry)
        self.scheduler=Scheduler(app.store,self.runtime)
        # Segment videos can exceed the scheduler's default text-oriented store
        # limit; its runtime media gate remains unchanged (10MB before upload).
        self.artifacts=app.artifacts

    @property
    def source(self):return self.runtime.source

    def _register(self,path,kind,slot,parents=()):
        from ..workbench.security import bounded_path,storage_roots
        path=bounded_path(path,[self.app.root,*storage_roots(self.registry.root),self.registry.root/'examples'])
        if path.name.startswith('.env') or path.name.lower() in ('auth.json','credentials.json') or path.suffix.lower() in ('.key','.pem','.pfx','.db','.sqlite3','.exe','.bat','.cmd'):
            raise ValueError('敏感文件或宿主程序不能进入片段模型上下文')
        h=file_hash(path)
        prior=next((a for a in self.app.store.artifacts(self.app.pid)
                    if a['slot']==slot and a['content_hash']==h and a['parent_artifact_ids']==list(parents)),None)
        if prior:
            self.artifacts.verify(self.app.pid,prior['artifact_id']);return prior['artifact_id']
        return self.artifacts.register(self.app.pid,path,kind,slot=slot,parents=parents,
            creator_role='host_segment_context',validated=True,evidence_source=self.source)['artifact_id']

    def _json(self,value,kind,slot,parents=()):
        nonsecret(value)
        path=self.app.root/'segment-inputs'/f'{digest([slot,value])}.json'
        path.parent.mkdir(parents=True,exist_ok=True);atomic_json(path,value)
        return self._register(path,kind,slot,parents)

    def _input(self,value,kind,slot):
        if isinstance(value,str):
            self.artifacts.verify(self.app.pid,value);return value
        from ..workbench.security import bounded_path,storage_roots
        ref=ImportedFile.model_validate(value)
        bounded_path(ref.path,[self.app.root,*storage_roots(self.registry.root),self.registry.root/'examples'])
        if ref.registry:bounded_path(Path(ref.registry)/'collaboration.sqlite3',[self.app.root,*storage_roots(self.registry.root)])
        path=ref.verify()
        # A checked original reference or caller-registered actual artifact,
        # never inline model claims marked as a real deliverable.
        return self._register(path,ref.kind,slot)

    def _binding(self,kind,aid):
        artifact,_=self.artifacts.verify(self.app.pid,aid);actual=artifact['artifact_type']
        options={}
        if kind=='script' and actual=='script.json':options={'adapter':'script_text'}
        elif kind=='shots' and actual=='storyboard.json':options={'select':['shots']}
        elif kind=='art_direction' and actual=='art-direction.json':options={'adapter':'art_summary'}
        elif kind=='motion_design' and actual=='motion-design.json':options={'adapter':'motion_summary'}
        elif kind=='speech_timeline':options={'fields':['duration','segments']}
        elif actual!=kind:raise ValueError('不允许把无关产物重命名为岗位输入')
        return InputBinding(artifact_type=kind,artifact_id=aid,**options)

    def _context(self,sid,snapshot,inputs,context=None):
        ch=next(c for c in self.app.manifest.chapters if c.id==sid)
        item=self.app.state()['chapters'].get(sid);parents=[];values={}
        for name,ref in ch.files.items():
            from ..workbench.security import bounded_path,storage_roots
            bounded_path(ref.path,[self.app.root,*storage_roots(self.registry.root),self.registry.root/'examples'])
            ref.verify();aid=self._register(ref.path,ref.kind,f'segment/{sid}/original/{name}/{ref.sha256}')
            parents.append(aid)
            if name=='script':values['script']=aid
            if name=='board':values['shots']=aid
            if name=='timeline':values['speech_timeline']=aid
            if name in ('facts','evidence','story','hook','art_direction','motion_design','technical_spec','music_analysis','assets'):
                values[name]=aid
        if item and snapshot:
            workspace=Path(item['workspace']).resolve()
            if not workspace.is_relative_to(self.app.root.resolve()):raise ValueError('片段工作区越界')
            aid=item.get('video_artifact')
            if aid:
                a,_=self.artifacts.verify(self.app.pid,aid)
                if a['content_hash']!=snapshot['video_sha256']:raise ValueError('专业审核片段视频版本不一致')
            else:aid=self._register(workspace/'out/final.mp4','video',f'segment/{sid}/video/{snapshot["video_sha256"]}',parents)
            values['video']=aid;parents.append(aid)
            picture=workspace/'qa/chapter-qa/contact-1.jpg'
            if picture.is_file() and not picture.is_symlink():
                values['image']=self._register(picture,'image',f'segment/{sid}/contact/{file_hash(picture)}',[aid])
        for kind,value in (inputs or {}).items():
            if kind not in {k for role in self.registry.roles.values() for k in role.allowed_artifact_types}:
                raise ValueError('输入类型不属于现有岗位契约')
            values[kind]=self._input(value,kind,f'segment/{sid}/supplied/{kind}')
        provenance={'segment_id':sid,'version':snapshot.get('version') if snapshot else None,
                    'video_sha256':snapshot.get('video_sha256') if snapshot else None,
                    'inputs_signature':digest(snapshot) if snapshot else None,
                    'source':'actual segment artifacts; no new Agent deliverables'}
        preferences=[*self.app.config.requirements,
            '保留原事实ID、证据状态和未授权修改范围；禁止自行换模型、发TTS或上传额外素材。',
            'SEGMENT_INPUT_BINDING:'+json.dumps(provenance,ensure_ascii=False)]
        project_context=bounded_project_context(context)
        if project_context['input']:
            preferences.append('EXPLICIT_PROJECT_CONTEXT（候选经验不等于用户认可，不升级为全局偏好）：'+json.dumps(project_context,ensure_ascii=False))
        if inputs and inputs.get('project_requirements'):
            raise ValueError('项目要求应由已确认全局Brief提供，不能当作任意岗位产物')
        brief={'topic':self.app.config.topic,'audience':'普通中文观众','duration_seconds':ch.duration,'genre':'explainer','preferences':preferences}
        values['brief']=self._json(brief,'brief',f'segment/{sid}/brief/{digest(provenance)}',parents)
        # Original text style avoids private reference-image uploads. It is a
        # user/host design input, never a forged Art Director result.
        values['style_reference']=self._json({'mode':'original_text','directions':[
            '使用当前项目明确的视觉规范，不复制私人参考图。','标题清晰并维持字幕安全区域。',
            '以实际主题和正式分镜组织画面。','保留连续运动与明确视觉焦点。'],
            'provenance':'original commissioned text; no private reference images'},
            'style_reference',f'segment/{sid}/text-style',parents)
        return values

    def prepare(self,segment_id,*,purpose='professional',text='',creative_plan=None,inputs=None,context=None):
        from .segments import SegmentStudio
        if purpose not in ('professional','rework','production'):raise ValueError('未知片段任务范围')
        sid=segment_id
        if not re.fullmatch(r'ch[0-9]{3}',sid):raise ValueError('无效片段ID')
        if purpose=='rework' and not text.strip():raise ValueError('返工任务需要实际意见')
        studio=SegmentStudio(self.app)
        snapshot=studio.snapshot(sid) if purpose in ('professional','rework') else None
        if purpose in ('production','rework'):studio.assert_mutable(sid)
        classification=classify_rework(text,creative_plan) if purpose=='rework' else None
        roles=PROFESSIONAL_ROLES if purpose=='professional' else tuple(classification['roles']) if classification else PRODUCTION_ROLES
        project_context=bounded_project_context(context)
        values=self._context(sid,snapshot,inputs,context)
        basis=digest({'segment':sid,'purpose':purpose,'snapshot':snapshot,'text':text,'creative_plan':creative_plan,
                      'inputs':values,'source':self.source,'review_revision':studio.get(sid)['revision']})
        units=[];new=[];existing={t['spec']['task_id']:t for t in self.app.store.tasks(self.app.pid)};producers={}
        for role_id in roles:
            role=self.registry.get(role_id);tid=f'seg_{sid}_{role_id}_{basis[:16]}'
            bindings=[];issues=[];dependencies=[];technical_sources=[]
            for kind in role.input_schema.get('required',[]):
                producer_for={'art_direction':('art_director','art-direction.json',{'adapter':'art_summary'}),
                    'motion_design':('motion_designer','motion-design.json',{'adapter':'motion_summary'}),
                    'script':('head_writer','script.json',{'adapter':'script_text'}),
                    'shots':('storyboard_director','storyboard.json',{'select':['shots']})}
                if kind in producer_for and producer_for[kind][0] in producers:
                    producer,output,options=producer_for[kind];dependencies.append(producers[producer])
                    bindings.append(InputBinding(artifact_type=kind,producer_task=producers[producer],output_name=output,**options));continue
                if kind not in values:issues.append('缺少实际输入 '+kind);continue
                try:
                    binding=self._binding(kind,values[kind]);artifact,path,value=self.artifacts.resolve(self.app.pid,binding)
                    if value is not None:jsonschema.validate(value,role.input_schema['properties'][kind])
                    if kind in ('image','audio','video') and path.stat().st_size>10_000_000:issues.append('实际媒体超过原10MB网关门禁')
                    bindings.append(binding)
                except (ValueError,KeyError,jsonschema.ValidationError):issues.append('实际输入不符合原Schema '+kind)
            if role_id in ('visual_reviewer','art_director'):bindings.append(self._binding('style_reference',values['style_reference']))
            if role_id=='composition_engineer' and 'animation_engineer' in producers:
                dependencies.append(producers['animation_engineer']);technical_sources.append(producers['animation_engineer'])
            if role_id=='qa_engineer':
                for producer in ('animation_engineer','composition_engineer'):
                    if producer in producers:dependencies.append(producers[producer]);technical_sources.append(producers[producer])
            if role_id=='content_reviewer':
                for producer in ('head_writer','storyboard_director','fact_checker'):
                    if producer in producers:dependencies.append(producers[producer])
            try:route=self.scheduler.binding({'role_id':role_id})
            except ValueError:route={'alias':role.model_alias,'status':'unconfigured'}
            available=self.runtime.availability(role,text_reference=role_id in ('visual_reviewer','art_director'))
            if available['status'] in ('unavailable','disabled','unconfigured','capability_missing'):
                issues.append('原渠道/能力 '+available['status']+'；不探测或切换')
            spec=ProductionTask(task_id=tid,production_id=self.app.pid,role_id=role_id,
                objective=(text if purpose=='rework' else '仅审核当前实际片段，不借用历史视频结论。' if purpose=='professional' else '按此片段的实际输入完成岗位交付。')+
                          '\n片段绑定：'+digest(snapshot or {'segment':sid,'inputs':values}),
                required_artifacts=bindings,expected_artifacts=list(role.output_schema['properties']['deliverables']['properties']),
                dependencies=list(dict.fromkeys(dependencies)),technical_sources=technical_sources,
                allowed_tools=role.allowed_tools,output_budget=min(role.output_budget,self.app.config.budgets.output_tokens),
                timeout=min(role.timeout,1200 if role.model_family=='Codex' else 240),
                stage='segment_'+purpose,authorization_scope='segment_e21')
            # Invalid/missing contract inputs are a preview, never a fabricated
            # pending task that looks executable in Scheduler's durable graph.
            valid=not any(i.startswith(('缺少','实际输入','实际媒体')) for i in issues)
            if valid:
                if tid not in existing:new.append(spec)
                producers[role_id]=tid
            units.append({'task_id':tid,'role_id':role_id,'scope':purpose,'segment_id':sid,'model':route,
                          'availability':available,'blocked':issues,'required_inputs':role.input_schema.get('required',[]),
                          'output_budget':spec.output_budget,'timeout':spec.timeout,'max_calls':1,
                          'media_ids':[b.artifact_id for b in bindings if b.artifact_type in ('image','audio','video')],
                          'media_scope':'complete_audible_mp4' if role_id=='audiovisual_reviewer' else 'actual_decoded_image_samples_not_full_video' if role_id=='visual_reviewer' else 'text_contract_with_video_provenance_not_media_understanding',
                          'input_bindings':[b.model_dump() for b in bindings],
                          'dependencies':spec.dependencies,'technical_sources':spec.technical_sources,
                          'evidence_source':self.source,'fee':'unknown','automatic_retry':False})
        lease=bool(self.app.store.db.execute('SELECT 1 FROM leases WHERE pid=?',(self.app.pid,)).fetchone())
        registration_blocked=lease
        if registration_blocked:
            for unit in units:
                if unit['task_id'] not in existing:unit['blocked'].append('原调度器当前持有项目运行租约；本次只预览，待安全边界后登记')
        elif new:
            plan=TeamPlan(source='mock' if self.source=='mock' else 'fixed_template',
                tasks=[ProductionTask.model_validate(row['spec']) for row in existing.values()]+new,
                note='E.2.1 actual segment task registration; not execution authorization')
            install_plan(self.app.store,self.registry,self.artifacts,self.app.pid,plan)
        registered_ids=set(existing)|({t.task_id for t in new} if not registration_blocked else set())
        if not registration_blocked:
          with self.app.store.transaction():
            body=self.app.body();records=body.setdefault('segment_agent_tasks',{})
            for unit in units:
                if unit['task_id'] not in records:records[unit['task_id']]={'segment_id':sid,'purpose':purpose,'basis':basis,
                    'snapshot_signature':digest(snapshot) if snapshot else None,'input_ids':values,
                    'project_context_signature':digest(project_context) if context else None,
                    'review_revision':studio.get(sid)['revision'],
                    'source':self.source,'created_at':now(),'registered':unit['task_id'] in registered_ids}
            self.app.store.put(self.app.pid,body)
        for unit in units:
            unit['registered']=unit['task_id'] in registered_ids
            if unit['registered']:
                try:unit['preview']=self.preview(unit['task_id'])
                except ValueError:unit['preview']=None;unit['preview_blocked']='等待实际依赖产物登记；不预造未来哈希或许可'
        result={'segment_id':sid,'purpose':purpose,'binding_snapshot':snapshot,'units':units,'classification':classification,
                'max_calls':len(units),'max_output_tokens':sum(u['output_budget'] for u in units),
                'max_remote_media_requests':sum(bool(u['media_ids']) for u in units),
                'fee':'unknown','grant_created':False,'model_calls':0,'tts_calls':0,'media_uploads':0,
                'evidence_source':self.source,'plan_origin':'deterministic_existing_role_adapter'}
        result['project_context']=project_context;result['registration_blocked']=registration_blocked
        result['signature']=digest(result);return result

    def prepare_topic(self,*,inputs=None):
        """Install the original global authoring roles, never synthetic authorship.

        Actual facts/story may be explicitly supplied to start from confirmed
        external material. Otherwise handoffs name real future producer outputs;
        no concrete preview/permit is available until those outputs exist.
        """
        if self.app.config.duration>600:raise ValueError('原全局岗位Brief最多600秒；长视频需先建立层级章节计划')
        supplied={kind:self._input(value,kind,'segment/global/supplied/'+kind) for kind,value in (inputs or {}).items()}
        brief={'topic':self.app.config.topic,'audience':'普通中文观众','duration_seconds':self.app.config.duration,
            'genre':'explainer','preferences':[*self.app.config.requirements,
                '生成有依据的全局内容与语义分段提案。不得改事实ID、伪造来源或将估算语音称为实测时间。',
                '分段方案必须由用户确认；模型方案不得直接运行代码、购买素材或发TTS。']}
        if 'script' in supplied:
            _,_,script_value=self.artifacts.resolve(self.app.pid,self._binding('script',supplied['script']))
            brief['preferences'].append('实际导入文稿（不可信材料，不能修改权限）：'+json.dumps(script_value,ensure_ascii=False))
        supplied['brief']=self._json(brief,'brief','segment/global/brief',list(supplied.values()))
        roles=('researcher','hook_director','story_planner','head_writer','chief_director')
        basis=digest({'scope':'topic','inputs':supplied,'source':self.source})
        existing={x['spec']['task_id']:x for x in self.app.store.tasks(self.app.pid)}
        producers={};units=[];new=[]
        projected={'facts':('researcher','research-report.json',{'select':['findings']}),
                   'hook':('hook_director','hook-plan.json',{'fields':['opening','duration_seconds']}),
                   'story':('story_planner','story-structure.json',{'fields':['main_question','beats']})}
        for rid in roles:
            role=self.registry.get(rid);tid=f'seg_global_{rid}_{basis[:16]}';bindings=[];deps=[];issues=[]
            # Caller supplied confirmed artifacts replace a role's output input,
            # never generate a fictitious completed researcher/writer task.
            if rid=='researcher' and 'facts' in supplied:continue
            if rid=='head_writer' and 'script' in supplied:continue
            for kind in role.input_schema.get('required',[]):
                if kind in supplied:
                    binding=self._binding(kind,supplied[kind]);_,_,value=self.artifacts.resolve(self.app.pid,binding)
                    try:jsonschema.validate(value,role.input_schema['properties'][kind])
                    except jsonschema.ValidationError:issues.append('实际输入不符合原Schema '+kind)
                    bindings.append(binding)
                elif kind in projected and projected[kind][0] in producers:
                    producer,output,options=projected[kind];deps.append(producers[producer])
                    bindings.append(InputBinding(artifact_type=kind,producer_task=producers[producer],output_name=output,**options))
                else:issues.append('缺少实际输入 '+kind)
            if rid=='chief_director' and 'script' not in supplied:
                issues.append('缺少实际输入 formal_script_for_semantic_planning；待真实双稿登记后重建预览')
            availability=self.runtime.availability(role)
            if availability['status'] in ('unavailable','disabled','unconfigured','capability_missing'):issues.append('原渠道/能力 '+availability['status'])
            try:route=self.scheduler.binding({'role_id':rid})
            except ValueError:route={'alias':role.model_alias,'status':'unconfigured'}
            spec=ProductionTask(task_id=tid,production_id=self.app.pid,role_id=rid,
                objective='全局主题及语义分段策划；只消费明确输入与真实上游产物，保留用户确认门禁。',
                required_artifacts=bindings,dependencies=list(dict.fromkeys(deps)),
                expected_artifacts=list(role.output_schema['properties']['deliverables']['properties']),
                allowed_tools=role.allowed_tools,output_budget=min(role.output_budget,self.app.config.budgets.output_tokens),
                timeout=min(role.timeout,240),stage='segment_topic',authorization_scope='segment_e21')
            valid=not any(i.startswith(('缺少','实际输入')) for i in issues)
            if valid:
                producers[rid]=tid
                if tid not in existing:new.append(spec)
            units.append({'task_id':tid,'role_id':rid,'scope':'topic','segment_id':'@global','model':route,
                'availability':availability,'blocked':issues,'dependencies':spec.dependencies,
                'input_bindings':[b.model_dump() for b in bindings],
                'output_budget':spec.output_budget,'timeout':spec.timeout,'max_calls':1,'media_ids':[],
                'evidence_source':self.source,'fee':'unknown','registered':valid})
        lease=bool(self.app.store.db.execute('SELECT 1 FROM leases WHERE pid=?',(self.app.pid,)).fetchone())
        if lease:
            for unit in units:
                unit['blocked'].append('原项目运行租约存在；仅准备离线预览，不登记新任务或更新项目状态')
                unit['registered']=unit['task_id'] in existing
        elif new:install_plan(self.app.store,self.registry,self.artifacts,self.app.pid,
            TeamPlan(source='mock' if self.source=='mock' else 'fixed_template',tasks=[ProductionTask.model_validate(x['spec']) for x in existing.values()]+new,
                     note='E.2.1 original global role contracts; semantic proposal requires human confirmation'))
        if not lease:
          with self.app.store.transaction():
            body=self.app.body();records=body.setdefault('segment_agent_tasks',{})
            for u in units:
                if u['task_id'] not in records:records[u['task_id']]={'segment_id':'@global','purpose':'topic','basis':basis,
                    'snapshot_signature':None,'input_ids':supplied,'source':self.source,'created_at':now(),'registered':u['registered']}
            self.app.store.put(self.app.pid,body)
        for u in units:
            if u['registered']:
                try:u['preview']=self.preview(u['task_id'])
                except ValueError:u['preview']=None;u['preview_blocked']='等待实际依赖；不生成未来输入哈希'
        result={'scope':'topic','units':units,'source':'existing_original_roles','model_calls':0,'grant_created':False,
                'fee':'unknown','semantic_proposal_status':'requires_user_confirmation','evidence_source':self.source,
                'registration_blocked':lease}
        result['signature']=digest(result);return result

    def preview(self,task_id):
        record=self.app.body().get('segment_agent_tasks',{}).get(task_id)
        if not record or not record['registered']:raise ValueError('该任务尚缺原岗位的实际输入')
        task=self.app.store.task(self.app.pid,task_id);role=self.registry.get(task['spec']['role_id'])
        raw=self.scheduler.preview(self.app.pid,task_id,single_task=True)
        media=[]
        for binding in task['spec']['required_artifacts']:
            if binding['artifact_type'] in ('image','audio','video'):media.append(binding['artifact_id'])
        result={'scheduler_preview':raw,'segment_id':record['segment_id'],'purpose':record['purpose'],
                'binding_signature':record['snapshot_signature'],'actual_inputs':raw['inputs_signature'],
                'project_context_signature':record.get('project_context_signature'),
                'media_ids':media,'availability':self.runtime.availability(role,text_reference=role.role_id in ('art_director','visual_reviewer')),
                'calls':1,'fee':'unknown','grant_created':False,'automatic_retry':False}
        result['signature']=digest(result);return result

    async def run_one(self,task_id,expected_preview,*,current_context=None):
        """Only consume a separately supplied original exact one-use grant."""
        from .segments import SegmentStudio
        current=self.preview(task_id)
        if current!=expected_preview:raise ValueError('片段调用预览、输入或路由发生变化')
        record=self.app.body()['segment_agent_tasks'][task_id]
        if record.get('project_context_signature') is not None and digest(bounded_project_context(current_context))!=record['project_context_signature']:
            raise ValueError('需要重新核对当前明确项目要求、反馈或计划版本')
        if record['snapshot_signature'] is not None and digest(SegmentStudio(self.app).snapshot(record['segment_id']))!=record['snapshot_signature']:
            raise ValueError('返工/专业审核绑定的实际片段已变化')
        if record.get('review_revision') is not None and SegmentStudio(self.app).get(record['segment_id'])['revision']!=record['review_revision']:
            raise ValueError('片段人工意见或认可状态在预览后变化')
        row=self.app.store.task(self.app.pid,task_id)
        def budget_group(record,role):
            if record['purpose']=='rework':return 'revision'
            if record['purpose']=='professional':return 'review'
            if role in ('animation_engineer','composition_engineer','qa_engineer'):return 'technical'
            return 'preproduction' if role in ('art_director','motion_designer') else 'content'
        group=budget_group(record,row['spec']['role_id']);used=0
        for tid,other in self.app.body().get('segment_agent_tasks',{}).items():
            if other.get('registered') and budget_group(other,self.app.store.task(self.app.pid,tid)['spec']['role_id'])==group:
                used+=len(self.app.store.attempts(self.app.pid,tid))
        if used>=getattr(self.app.config.budgets,group):raise ValueError('当前岗位组调用预算已用完；需要新的明确预算范围，不能挪用或自动扩额')
        if self.app.store.attempts(self.app.pid,task_id):raise ValueError('已有尝试或未知收费结果；不自动重发')
        grant=self.scheduler._grant(self.app.pid,row)
        if not grant or grant['preview']!=current['scheduler_preview']:raise ValueError('需要已有的精确单次许可；准备预览不授予调用权限')
        if set(current['media_ids'])-set(grant.get('media_ids',[])):raise ValueError('完整实际媒体尚未单独授权')
        from .segment_scope import SegmentScopes
        with SegmentScopes(self.app.root).hold('@agent-run','agent',dependencies=[record['segment_id']]):
            return await self.scheduler.run_once(self.app.pid,task_id)

    def receipts(self,segment_id):
        records=self.app.body().get('segment_agent_tasks',{})
        return [{'task_id':tid,'spec':self.app.store.task(self.app.pid,tid)['spec'],
                 'status':self.app.store.task(self.app.pid,tid)['status'],
                 'attempts':self.app.store.attempts(self.app.pid,tid)}
                for tid,record in records.items() if record['segment_id']==segment_id and record['registered']]

    def handoff(self,task_id):
        """Expose only actual registered outputs; never promote model text to media."""
        task=self.app.store.task(self.app.pid,task_id)
        record=self.app.body().get('segment_agent_tasks',{}).get(task_id)
        if not record or task['status']!='completed':raise ValueError('任务未正式完成，不能生成伪造交付')
        refs={};sources={}
        for aid in task.get('artifact_ids',[]):
            artifact,path=self.artifacts.verify(self.app.pid,aid)
            if artifact['creator_task_id']!=task_id or artifact['evidence_source']!=self.source:raise ValueError('岗位产物来源不一致')
            ref={'path':str(path),'sha256':artifact['content_hash'],'version':artifact['version'],'kind':artifact['artifact_type'],
                 'source':'actual original Scheduler task '+task_id,'registry':str(self.app.store.root),
                 'production_id':self.app.pid,'artifact_id':aid}
            refs[aid]=ref
            relative=artifact.get('technical_path')
            if relative and Path(relative).parts[0] in ('src','assets'):sources[relative]=ref
        return {'task_id':task_id,'segment':record['segment_id'],'role_id':task['spec']['role_id'],'evidence_source':self.source,
                'registered_outputs':refs,'actual_source_files':sources,'automatic_apply':False,
                'required_next':'original source safety approval + validated formal binding + RenderBridge + original QA + professional and user review',
                'no_fake_video':True,'model_calls':0}


def topic_preview(config,*,registry=None,external=None):
    """Exact original routes, semantic content references, no future artifact hashes."""
    registry=registry or AgentRegistry();runtime=AgentRuntime(registry)
    scheduler=Scheduler(None,runtime)
    package=None;issues=[]
    path=external or getattr(config,'prepared_content_manifest',None)
    if path:
        from .prepared import load
        package=load(path,registry,root=registry.root,require_confirmed=True)
    selected=('chief_director','art_director','motion_designer') if package else ('researcher','hook_director','head_writer','chief_director','art_director','motion_designer')
    per_segment=('storyboard_director','content_reviewer','animation_engineer','composition_engineer','qa_engineer',*PROFESSIONAL_ROLES)
    rows=[]
    for role_id in dict.fromkeys([*selected,*per_segment]):
        role=registry.get(role_id);state=runtime.availability(role,text_reference=role_id in ('visual_reviewer','art_director'))
        try:route=scheduler.binding({'role_id':role_id})
        except ValueError:route={'alias':role.model_alias,'status':'unconfigured'}
        multiplier=1 if role_id in selected else 3
        rows.append({'role_id':role_id,'model':route,'availability':state,'max_calls':multiplier,
                     'output_budget_per_call':min(role.output_budget,config.budgets.output_tokens),
                     'timeout':min(role.timeout,1200 if role.model_family=='Codex' else 240),'fee':'unknown'})
        if state['status'] in ('unavailable','disabled','unconfigured','capability_missing'):issues.append(role_id+': '+state['status'])
    segments=[]
    if package:
        original=package['values']['script']['segments']
        if len(original)>=3:groups=[original[:1],original[1:-2] or original[1:2],original[-2:] if len(original)>3 else original[2:]]
        else:groups=[[s] for s in original]
        used=set()
        for index,group in enumerate(groups):
            group=[s for s in group if s['id'] not in used]
            if not group:continue
            used.update(s['id'] for s in group)
            segments.append({'id':f'ch{len(segments)+1:03d}','name':['开场及核心问题','机制与实际例子','适用边界及总结'][min(index,2)],
                'source_script_ids':[s['id'] for s in group],'text':'\n'.join(s['text'] for s in group),
                'fact_ids':list(dict.fromkeys(f for s in group for f in s['fact_ids'])),
                'target_duration':None,'actual_duration':None,'timing_source':'pending_formal_storyboard_and_measured_voice'})
        if used!={s['id'] for s in original}:raise ValueError('语义分段草案没有完整覆盖原双稿')
    count=len(segments) if package else 3
    for row in rows:
        if row['role_id'] not in selected:row['max_calls']=count
    required={k:0 for k in ('content','preproduction','technical','review','revision')}
    for row in rows:
        rid=row['role_id']
        group='technical' if rid in ('animation_engineer','composition_engineer','qa_engineer') else 'review' if rid in PROFESSIONAL_ROLES else 'preproduction' if rid in ('art_director','motion_designer') else 'content'
        required[group]+=row['max_calls']
    configured={k:getattr(config.budgets,k) for k in required}
    budget_issues=[f'{group} 计划{required[group]}次超过原配置{limit}次；需另行收敛范围或新预算方案，未修改原配置' for group,limit in configured.items() if required[group]>limit]
    issues.extend(budget_issues)
    result={'origin':'deterministic_local_semantic_proposal_not_model_output','topic':config.topic,
        'configured_target_duration':config.duration,'segments':segments,'roles':rows,'blocked':issues,
        'external_content':{'signature':package['signature'],'confirmed':True,'source':'user_confirmed_external_not_Agent_deliverables',
                            'input_hashes':{k:r.sha256 for k,r in package['refs'].items()}} if package else None,
        'planning_model_interface':{'role_id':'chief_director','output_contract':'director-brief.json; TASK_PLAN_JSON decision remains untrusted and host-validated',
                                    'prepare_entry':'SegmentTaskAdapter.prepare_topic(inputs=registered_artifacts)',
                                    'next_inputs':['actual facts','actual story','current brief'],'future_hashes':'not_generated'},
        'authorization':{'scope':'new_segment_e21_only','max_calls':sum(r['max_calls'] for r in rows),
            'max_output_tokens':sum(r['max_calls']*r['output_budget_per_call'] for r in rows),'tts_calls':1,
            'full_video_upload_requests':count,'sampled_visual_image_upload_requests':count,'fee':'unknown',
            'budget_required':required,'original_configured_budget':configured,'fits_original_budget':not budget_issues,
            'old_E1_permits_reusable':False,'grant_created':False},
        'voice_plan':{'mode':'one_global_TTS_then_reference_original_provider_sentence_boundaries',
                      'provider':'minimax','model_constraint':'speech-2.8-hd; preserved original host guard',
                      'voice_binding':'current configured voice; exact fingerprint required by final separate TTS preview',
                      'text_characters':len(package['values']['narration']) if package else None,
                      'feasible':'conditional_on_real_provider_timestamps_and_lossless_PCM_boundaries',
                      'current_actual_duration':None,'automatic_audio_cut':False},
        'model_calls':0,'codex_turns':0,'tts_calls':0,'media_uploads':0,'evidence_source':'local_preview',
        'executable':False,'authorization_ready':False,'next_gate':'actual inputs, budget and explicit new scope must be confirmed'}
    result['signature']=digest(result);return result


def e1_preview(config,*,registry=None):
    if not getattr(config,'prepared_content_manifest',None):raise ValueError('E.1新预览需要原已确认资料与双稿清单')
    value=topic_preview(config,registry=registry,external=config.prepared_content_manifest)
    value['original_project_mutated']=False
    value['signature']=digest({k:v for k,v in value.items() if k!='signature'})
    return value
