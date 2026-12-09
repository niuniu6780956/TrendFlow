"""Local chapter execution reuses LangGraph, collaboration truth, rendering and QA.

There is deliberately no paid dispatcher here. Missing creative inputs become
explicit pending tasks for the existing Agent system, never fake host reports.
"""
import asyncio
import copy
import json
import shutil
import subprocess
import wave
from pathlib import Path
from uuid import uuid4
from langgraph.graph import StateGraph,START,END
from typing import TypedDict,Literal
from pydantic import Field
from ..agents.base import Strict
from ..agents.technical import prepare_technical_workspace
from ..collaboration import CollaborationStore
from ..collaboration.artifacts import ArtifactStore,file_hash
from ..collaboration.store import digest,now
from ..gateway.config import atomic_json
from ..render_bridge import RenderBridge,host_runtime
from ..resource_gate import HeavyWorkGate
from ..creative_memory import CreativeLibrary
from .creative_brief import CreativeBrief
from .imports import ImportedFile,document,review_coverage,validate_voice,remaining_stages
from .matching import match_shots
from .components import generate,catalog


class ChapterInput(Strict):
    id: str = Field(pattern=r'^ch[0-9]{3}$')
    title: str
    duration: float = Field(gt=0,le=60)
    files: dict[str,ImportedFile]
    scenes: list[dict] = Field(default_factory=list,max_length=40)
    source_files: dict[str,ImportedFile] = Field(default_factory=dict,max_length=60)


class ImportManifest(Strict):
    version: Literal[1] = 1
    fixture: bool = False
    entry_stage: Literal['topic','research','script','storyboard','voice','source','video'] = 'voice'
    source: str = Field(min_length=1)
    creative_brief: CreativeBrief = Field(default_factory=CreativeBrief)
    chapters: list[ChapterInput] = Field(min_length=1,max_length=200)
    external_budget: int = Field(default=0,ge=0,le=0)
    component_approval: ImportedFile | None = None


class ChapterProductionApp:
    def __init__(self,config,*,resume=False,creative_memory=None):
        self.config=config;self.root=Path(config.output_dir).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.source_config=config
        self.store=CollaborationStore(self.root/'registry');self.artifacts=ArtifactStore(self.store,max_file_bytes=512*1024**2)
        self.memory=creative_memory;self.manifest=None
        if config.import_manifest:self.manifest=ImportManifest.model_validate(json.loads(Path(config.import_manifest).read_text(encoding='utf8')))
        self.source_manifest=self.manifest
        key=self.root/'chapter-project.local.json'
        if key.exists():
            if not resume:raise ValueError('Existing project requires resume')
            info=json.loads(key.read_text(encoding='utf8'));self.pid=info['pid']
            if info['config_hash']!=config.signature:raise ValueError('Resume config changed; use a bounded chapter revision')
            if info['manifest_hash']!=self.manifest_hash():raise ValueError('Import manifest changed')
        else:
            if resume:raise ValueError('No chapter project to resume')
            self.pid=self.store.create(config.topic,'manual',config.duration)
            body=self.body();body['chapter_engine']={'version':'D.4','status':'planned','fixture':bool(self.manifest and self.manifest.fixture),
                'chapters':{},'revisions':{},'composition_versions':[],'external_calls':0,'tts_calls':0,'media_uploads':0,'publication':'blocked'}
            self.store.put(self.pid,body)
            atomic_json(key,{'pid':self.pid,'config_hash':config.signature,'manifest_hash':self.manifest_hash()})
        if config.production_mode=='manual_segments' and self.manifest:
            from .segment_planning import apply_plan
            self.config,self.manifest=apply_plan(self.root,config,self.manifest)
    def manifest_hash(self):
        original=getattr(self,'source_manifest',self.manifest)
        value=original.model_dump() if original else None
        if value:
            if value['component_approval'] is None:value.pop('component_approval')
            for ch in value['chapters']:
                if not ch['source_files']:ch.pop('source_files')
        return digest(value)
    def close(self):self.store.close()
    def body(self):return self.store.body(self.pid)
    def state(self):return self.body()['chapter_engine']
    def update(self,**values):
        body=self.body();body['chapter_engine'].update(values);self.store.put(self.pid,body)
    def event(self,kind,text,**values):
        self.store.event(self.pid,kind,text,**values);print(json.dumps({'event':kind,'message':text,**values},ensure_ascii=False),flush=True)
    def verify_inputs(self):
        if not self.manifest:
            self.update(status='blocked_missing_inputs',remaining=remaining_stages(set()))
            return False
        if self.config.entry_stage!=self.manifest.entry_stage:raise ValueError('Entry stage and import manifest disagree')
        if abs(sum(c.duration for c in self.manifest.chapters)-self.config.duration)>1/self.config.fps:raise ValueError('Chapter clocks do not cover requested duration')
        if len({c.id for c in self.manifest.chapters})!=len(self.manifest.chapters):raise ValueError('Duplicate chapter ID')
        remaining={};provenance=[]
        for ch in self.manifest.chapters:
            from .source_revision import effective_chapter
            for name,ref in effective_chapter(self,ch).source_files.items():
                relative=Path(name)
                if relative.is_absolute() or '..' in relative.parts or relative.parts[0] not in ('src','assets'):raise ValueError('Imported source bundle path denied')
                source_path=ref.verify()
                if not any(a['slot']==ch.id+'/source/'+name and a['content_hash']==ref.sha256 for a in self.store.artifacts(self.pid)):
                    self.artifacts.register(self.pid,source_path,'imported_source',slot=ch.id+'/source/'+name,creator_role='user_import',validated=True)
            for name,ref in ch.files.items():
                p=ref.verify()
                if name in ('script','narration','board','review'):document(ref)
                # Freeze imported file versions in this independent project.
                slot=ch.id+'/import/'+name
                existing=[a for a in self.store.artifacts(self.pid) if a['slot']==slot]
                if existing:
                    a=existing[-1];self.artifacts.verify(self.pid,a['artifact_id'])
                    if a['content_hash']!=ref.sha256:raise ValueError('Frozen import changed')
                else:
                    a=self.artifacts.register(self.pid,p,'imported_'+ref.kind,slot=slot,creator_role='user_import',validated=True)
                provenance.append({'chapter':ch.id,'name':name,'artifact_id':a['artifact_id'],'sha256':ref.sha256,'source':ref.source,'version':ref.version})
            if 'video' in ch.files and self.manifest.entry_stage=='video':continue
            need={'script','narration','board','review','voice','timeline','captions','voice_receipt'}-set(ch.files)
            if need:remaining[ch.id]=sorted(need);continue
            script=document(ch.files['script']);narr=document(ch.files['narration']);board=document(ch.files['board'])
            if '\n'.join(s['text'] for s in script['segments']).strip()!=narr.strip():raise ValueError('Imported double manuscript mismatch')
            if not review_coverage(ch.files['review'],[ch.files['script'].sha256,ch.files['narration'].sha256,ch.files['board'].sha256]):raise ValueError('No real passing review covering exact imported content')
            duration=validate_voice(ch.files['voice'],ch.files['timeline'],ch.files['captions'],narr)
            receipt=document(ch.files['voice_receipt'])
            if receipt['audio_sha256']!=ch.files['voice'].sha256:raise ValueError('Voice receipt hash mismatch')
            if duration>ch.duration-1.5:raise ValueError('Voice exceeds chapter and original normal-QA end hold')
            if self.manifest.entry_stage=='source' and 'src/index.html' not in effective_chapter(self,ch).source_files:remaining[ch.id]=['actual_source_bundle']
            if not ch.scenes and self.manifest.entry_stage!='source':remaining[ch.id]=['visual_scenes_or_source']
            if not self.manifest.fixture and not self.component_approval_valid(ch):remaining[ch.id]=sorted(set(remaining.get(ch.id,[]))|{'user_component_approval'})
        self.update(imports=provenance,remaining=remaining,creative_brief=self.manifest.creative_brief.model_dump(),
            release_obligations=['new chapter visual/content obligations','independent technical roles','full-video professional review','final publication approval'])
        if remaining:self.update(status='blocked_missing_inputs');return False
        return True
    def component_approval_valid(self,ch):
        from .source_revision import effective_chapter
        ch=effective_chapter(self,ch)
        ref=self.state()['revisions'].get(ch.id,{}).get('source_approval') or self.manifest.component_approval
        if not ref:return False
        approval=document(ref)
        target=catalog()['source_sha256'] if self.manifest.entry_stage!='source' else digest({n:r.sha256 for n,r in ch.source_files.items()})
        if approval.get('confirmed_by_user') is not True or not approval.get('source') or approval.get('target_hash')!=target:return False
        proof=ImportedFile.model_validate(approval['safety_report']);report=document(proof)
        return report.get('passed') is True and report.get('source_sha256')==target
    def chapter_plan(self,ch):
        overlay=self.state()['revisions'].get(ch.id,{})
        scenes=copy.deepcopy(ch.scenes)
        for scene in scenes:
            patch=overlay.get('scenes',{}).get(scene['id'],{})
            if set(patch)-{'params','component','text'}:raise ValueError('Revision may only alter local visual parameters')
            if 'text' in patch:raise ValueError('Text/content revision requires new content review, not a visual patch')
            if 'component' in patch:scene['component']=patch['component']
            scene['params']={**scene.get('params',{}),**patch.get('params',{})}
        cursor=0
        for s in scenes:
            if abs(s['start']-cursor)>.001 or s['end']<=s['start']:raise ValueError('Scene timeline must be positive and contiguous')
            cursor=s['end']
        if scenes and abs(cursor-ch.duration)>.001:raise ValueError('Scene timeline end mismatch')
        return {'id':ch.id,'title':ch.title,'duration':ch.duration,'scenes':scenes,'captions':document(ch.files['captions'])['captions'],'style_tags':[self.config.style]}
    def key(self,ch):
        from .chapter_media import chapter_fingerprint
        old=self.state()['chapters'].get(ch.id)
        if self.config.production_mode=='manual_segments' and old:
            if old.get('input_key')==self.input_key(ch):return old['key']
            # Legacy host-component versions did not record input_key. Recover
            # equivalence from the immutable import and actual generated scene
            # document; never rerender frozen media merely for a tool update.
            if not old.get('input_key') and self.manifest.entry_stage=='voice':
                original=next((c for c in self.source_manifest.chapters if c.id==ch.id),None)
                data=Path(old['workspace'])/'src/data.js'
                try:
                    raw=data.read_text(encoding='utf8')
                    value=json.loads(raw.removeprefix('export default ').strip().removesuffix(';'))
                    actual=value['chapters'][0];expected=self.chapter_plan(ch)
                    if original and ch.model_dump()==original.model_dump() and actual['scenes']==expected['scenes'] and actual['captions']==expected['captions'] and value['brief']==self.manifest.creative_brief.model_dump() and (value['width'],value['height'],value['fps'])==(self.config.width,self.config.height,self.config.fps):return old['key']
                except (OSError,ValueError,KeyError,IndexError):pass
        return digest({'inputs':ch.model_dump(),'revision':{k:v for k,v in self.state()['revisions'].get(ch.id,{}).items() if k in ('scenes','assets','source_files','source_approval')},
            'brief':self.manifest.creative_brief.model_dump(),'components':catalog()['source_sha256'],
            'renderer':file_hash(Path(__file__).parents[1]/'render.mjs'),
            'chapter_media':chapter_fingerprint(),
            'generator':file_hash(Path(__file__).with_name('components.py')),'spec':[self.config.width,self.config.height,self.config.fps]})
    def input_key(self,ch):
        return digest({'chapter':ch.model_dump(),'revision':{k:v for k,v in self.state()['revisions'].get(ch.id,{}).items() if k in ('scenes','assets','source_files','source_approval')},
                       'brief':self.manifest.creative_brief.model_dump(),'spec':[self.config.width,self.config.height,self.config.fps]})
    def cached(self,ch,key,*,emit=True):
        old=self.state()['chapters'].get(ch.id)
        if not old or old['key']!=key or old['status']!='completed':return False
        for name,h in old['files'].items():
            p=Path(old['workspace'])/name
            if not p.is_file() or file_hash(p)!=h:raise ValueError('Cached chapter file changed')
        if self.memory:
            for m in old.get('matching',{}).get('matches',[]):
                if m['selected']:
                    a,_=self.memory.file(m['selected']['id'])
                    if a['metadata']['rights']!='allowed' or a['metadata']['lifecycle']=='archived':raise ValueError('Cached material authorization revoked')
        if emit:self.event('chapter_cache_hit','章节缓存哈希已核对，不重新渲染。',chapter=ch.id)
        return True
    def prepare(self,ch,workspace,global_start):
        from .chapter_media import prepare_chapter
        from .source_revision import effective_chapter
        return prepare_chapter(self,effective_chapter(self,ch),workspace,global_start)
    async def execute_chapter(self,ch,offset):
        if self.config.production_mode=='manual_segments':
            from .segment_scope import SegmentScopes
            with SegmentScopes(self.root).hold(ch.id,'render'):
                return await self._execute_chapter(ch,offset)
        return await self._execute_chapter(ch,offset)
    async def _execute_chapter(self,ch,offset):
        from ..workbench.control import checkpoint
        checkpoint()
        key=self.key(ch)
        if self.cached(ch,key):return
        if self.config.production_mode=='manual_segments':
            from .segments import SegmentStudio
            studio=SegmentStudio(self);studio.assert_mutable(ch.id);studio.phase(ch.id,'producing')
        version=1+len([a for a in self.store.artifacts(self.pid) if a['slot']==ch.id+'/video'])
        workspace=self.root/'chapters'/ch.id/f'v{version}-{key[:10]}'
        if workspace.exists():
            if any(p.is_symlink() or not p.resolve().is_relative_to(workspace.resolve()) for p in workspace.rglob('*')):raise ValueError('Unsafe chapter workspace path')
            # An incomplete local render can resume safely; never reuse a partial MP4 as complete.
            self.event('local_render_resume','本地未完成编码可重做，没有付费请求。',chapter=ch.id)
        workspace=prepare_technical_workspace(workspace)
        self.update(current_chapter=ch.id,status='rendering')
        matching=self.prepare(ch,workspace,offset)
        self.event('chapter_render_started','开始章节真实Chrome/FFmpeg渲染。',chapter=ch.id)
        result=await asyncio.to_thread(RenderBridge(workspace).render,{'id':uuid4().hex,'mode':'final'})
        if self.config.production_mode=='manual_segments':
            from .segment_queue import SegmentQueue
            await SegmentQueue(self.root).checkpoint(ch.id)
        checkpoint()
        if not result.get('passed'):raise ValueError('Chapter render failed; original version retained')
        if self.config.production_mode=='manual_segments':studio.phase(ch.id,'technical_review','真实编码已完成；执行原有口播技术QA')
        from ..production.reviewer import technical_review,contact_sheets
        qa,page=await asyncio.to_thread(technical_review,workspace,'chapter-qa')
        await asyncio.to_thread(contact_sheets,workspace,'chapter-qa',page)
        if not qa['passed']:raise ValueError('Original narrated chapter QA failed; inspect retained report')
        imported=[a['artifact_id'] for a in self.store.artifacts(self.pid) if a['slot'].startswith(ch.id+'/import/')]
        a=self.artifacts.register(self.pid,workspace/'out/final.mp4','video',slot=ch.id+'/video',creator_role='host_chapter_render',parents=imported,validated=True)
        files={p.relative_to(workspace).as_posix():file_hash(p) for folder in ('src','narration','audio') for p in (workspace/folder).rglob('*') if p.is_file()}
        files['out/final.mp4']=a['content_hash'];files['qa/chapter-qa/technical-review.json']=file_hash(workspace/'qa/chapter-qa/technical-review.json')
        body=self.body();body['chapter_engine']['chapters'][ch.id]={'status':'completed','key':key,'input_key':self.input_key(ch),'version':version,'workspace':str(workspace),
            'files':files,'video_artifact':a['artifact_id'],'qa':qa,'matching':matching,'offset':offset,'duration':ch.duration,
            'professional_review':'pending','fixture':self.manifest.fixture}
        self.store.put(self.pid,body);self.event('chapter_render_completed','章节技术QA通过；专业审片仍未完成。',chapter=ch.id,version=version)
        if self.config.production_mode=='manual_segments':studio.phase(ch.id,'awaiting_user_review','技术QA已通过，专业审片尚未授权；等待人工观看')
        if self.memory:self.deposit_candidates(ch.id)
        if ch.id in self.state().get('failures',{}):
            body=self.body();reason=body['chapter_engine']['failures'].pop(ch.id)
            body['chapter_engine'].setdefault('resolved_failures',[]).append({'chapter':ch.id,'reason':reason,'resolved_version':version})
            self.store.put(self.pid,body)
    def deposit_candidates(self,chapter_id):
        """Actual successful local code/lesson, never automatic aesthetic approval."""
        chapter=self.state()['chapters'][chapter_id];workspace=Path(chapter['workspace']);deposits=[]
        for p in (workspace/'src').rglob('*'):
            if not p.is_file() or p.suffix not in ('.js','.mjs','.html','.css'):continue
            a=self.memory.import_file(p,{'kind':'animation','name':chapter_id+'/'+p.name,'source':'D.4 verified host source, not Agent delivery',
                'rights':'allowed','license_note':'Repository-authored local engineering component; project LICENSE undecided, no external redistribution grant',
                'lifecycle':'candidate','description':'Technically rendered source; user aesthetic approval remains pending',
                'projects':[{'project_id':self.pid,'chapter_id':chapter_id,'version':chapter['version'],'video_sha256':chapter['files']['out/final.mp4']}]})
            deposits.append({'id':a['id'],'sha256':a['sha256'],'status':'candidate'})
        revision=self.state()['revisions'].get(chapter_id)
        if revision:
            note=workspace/'qa/visual-revision-experience.json'
            atomic_json(note,{'revision':revision,'chapter':chapter_id,'version':chapter['version'],'video_sha256':chapter['files']['out/final.mp4'],
                'technical_qa_passed':chapter['qa']['passed'],'user_aesthetic_approval':False,'professional_review':'pending'})
            a=self.memory.import_file(note,{'kind':'experience','name':chapter_id+' visual revision candidate','source':'actual local revision and retained QA',
                'rights':'allowed','license_note':'Local project engineering evidence','lifecycle':'candidate','description':revision['reason']})
            deposits.append({'id':a['id'],'sha256':a['sha256'],'status':'candidate'})
        body=self.body();body['chapter_engine']['chapters'][chapter_id]['deposits']=deposits;self.store.put(self.pid,body)
    async def compose(self,*,engineering=False):
        if self.config.production_mode=='manual_segments':
            from .segment_scope import SegmentScopes
            with self.store.runner_lease(self.pid),SegmentScopes(self.root).hold('@compose','compose'):
                return await self._compose(engineering=engineering)
        return await self._compose(engineering=engineering)
    async def _compose(self,*,engineering=False):
        from ..workbench.control import checkpoint
        checkpoint()
        if self.config.production_mode=='manual_segments':
            from ..workbench.resources import inspect
            import os
            resource=inspect(self.config,self.root,os.environ.get('TMP'))
            if resource['issues']:raise ValueError('合成资源不足：'+'；'.join(resource['issues']))
        if self.config.production_mode=='manual_segments':
            from .segments import SegmentStudio
            gate=SegmentStudio(self).gate(engineering=engineering)
            if not gate['allowed']:raise ValueError('分段合成门禁：'+'；'.join(gate['blockers']))
            if engineering and not self.manifest.fixture:raise ValueError('工程预览仅限明确标记的隔离夹具')
        from .chapter_media import compose_project
        if self.memory:
            for ch in self.state()['chapters'].values():
                for m in ch.get('matching',{}).get('matches',[]):
                    if m.get('applied') and m['selected']:
                        a,_=self.memory.file(m['selected']['id'])
                        if a['metadata']['rights']!='allowed' or a['metadata']['lifecycle']=='archived':raise ValueError('Material authorization revoked before composition')
        self.update(status='composing')
        if self.config.production_mode=='manual_segments':
            from contextlib import ExitStack
            from ..workbench.security import verified_stream
            with ExitStack() as locks:
                # Windows read handles deny writes/deletion while the approved
                # files are consumed; the existing stream guard checks junctions.
                for item in self.state()['chapters'].values():
                    workspace=Path(item['workspace'])
                    for name,expected in item['files'].items():
                        locks.enter_context(verified_stream(workspace/name,[workspace],expected))
                result=await compose_project(self)
                gate=SegmentStudio(self).gate(engineering=engineering)
                if not gate['allowed']:raise ValueError('合成期间依赖变化；保留候选，不登记正式交付')
        else:result=await compose_project(self)
        self.update(status='test_fixture_candidate' if self.manifest.fixture else 'production_candidate_pending_review',delivery=result,publication='blocked',external_calls=0,reason=None)
        atomic_json(self.root/'status.local.json',self.state())
    async def run(self,chapter_id=None,chapter_ids=None):
        if self.config.production_mode=='manual_segments' and (self.root/'segment-plans.sqlite3').is_file():
            from .segment_planning import EditableSegmentPlan
            latest=EditableSegmentPlan(self.root,self.config,self.source_manifest).read()
            if not latest['confirmed'] or not latest['executable']:raise ValueError('最新分段计划需确认并补齐正式输入，历史产物仍保留')
        selected=set(chapter_ids if chapter_ids is not None else ([chapter_id] if chapter_id else [c.id for c in self.manifest.chapters] if self.manifest else []))
        if chapter_ids is not None and not selected:raise ValueError('Empty segment selection')
        if self.manifest and not selected<={ch.id for ch in self.manifest.chapters}:raise ValueError('Unknown segment selection')
        if chapter_id and chapter_id not in {ch.id for ch in self.manifest.chapters}:raise ValueError('Unknown segment')
        class Cursor(TypedDict):phase:str
        graph=StateGraph(Cursor)
        async def imported(state):
            valid=self.verify_inputs();return {'phase':('video' if self.manifest and self.manifest.entry_stage=='video' else 'ready') if valid else 'blocked'}
        async def video_review(state):
            from ..agents.context_builder import inspect_media
            records=[]
            for ch in self.manifest.chapters:
                ref=ch.files['video'];p=ref.verify();info=await asyncio.to_thread(inspect_media,p,'video')
                records.append({'chapter':ch.id,'sha256':ref.sha256,'properties':info,'technical_decode':'passed','professional_review':'awaiting_separate_authorization',
                    'optimization':'needs imported source bundle and explicit scoped patch; no invented media understanding'})
            self.update(status='video_ready_for_review',video_review=records,release_obligations=['professional full-video review','source needed for visual editing'])
            return {'phase':'video_ready'}
        async def chapters(state):
            offset=0
            offsets={};cursor=0
            for ch in self.manifest.chapters:offsets[ch.id]=cursor;cursor+=ch.duration
            from .segment_queue import SegmentQueue,SegmentCancelled
            queue=SegmentQueue(self.root)
            priority={r['segment']:r['priority'] for r in queue.items()} if self.config.production_mode=='manual_segments' else {}
            for ch in sorted(self.manifest.chapters,key=lambda c:-priority.get(c.id,0)):
                from ..workbench.control import checkpoint
                checkpoint()
                if ch.id not in selected:
                    offset+=ch.duration;continue
                if self.config.production_mode=='manual_segments':
                    from .segment_queue import SegmentQueue
                    queue=SegmentQueue(self.root)
                    if queue.state(ch.id)=='paused':continue
                try:
                    if self.config.production_mode=='manual_segments':await queue.checkpoint(ch.id)
                    await self.execute_chapter(ch,offsets[ch.id])
                    if self.config.production_mode=='manual_segments':queue.update(ch.id,'completed')
                except SegmentCancelled as exc:
                    from .segments import SegmentStudio
                    SegmentStudio(self).phase(ch.id,'cancelled',str(exc))
                    self.event('segment_cancelled',str(exc),chapter=ch.id)
                except __import__('trendflow.studio.segment_scope',fromlist=['ScopeBusy']).ScopeBusy as exc:
                    queue.update(ch.id,'queued',str(exc));self.event('segment_waiting_review','当前片段正在人工审核，保留队列并继续独立片段。',chapter=ch.id)
                except Exception as exc:
                    if self.config.production_mode=='manual_segments':
                        from .segments import SegmentStudio
                        SegmentStudio(self).phase(ch.id,'failed',type(exc).__name__)
                    self.event('chapter_failed','章节失败，保留证据并继续独立章节。',chapter=ch.id,reason=str(exc))
                    body=self.body();body['chapter_engine'].setdefault('failures',{})[ch.id]=str(exc);self.store.put(self.pid,body)
                offset+=ch.duration
            complete=all(c.id in self.state()['chapters'] and self.state()['chapters'][c.id]['key']==self.key(c) for c in self.manifest.chapters)
            if self.config.production_mode=='manual_segments':
                self.update(status='awaiting_user_review' if complete else 'blocked')
                return {'phase':'awaiting_user_review'}
            return {'phase':'compose' if complete else 'blocked'}
        async def composed(state):await self.compose();return {'phase':'done'}
        graph.add_node('imports',imported);graph.add_node('chapters',chapters);graph.add_node('compose',composed);graph.add_node('video_review',video_review)
        graph.add_edge(START,'imports');graph.add_conditional_edges('imports',lambda s:'chapters' if s['phase']=='ready' else 'video_review' if s['phase']=='video' else END)
        graph.add_edge('video_review',END)
        graph.add_conditional_edges('chapters',lambda s:'compose' if s['phase']=='compose' else END);graph.add_edge('compose',END)
        try:
            with self.store.runner_lease(self.pid):
                if self.config.production_mode=='manual_segments':
                    from .segment_scope import SegmentScopes
                    with SegmentScopes(self.root).hold('@host-run','host'):await graph.compile().ainvoke({'phase':'start'})
                else:await graph.compile().ainvoke({'phase':'start'})
        except Exception as exc:self.update(status='blocked',reason=str(exc));self.event('project_blocked','生产遇阻，未调用外部服务。',reason=str(exc))
        finally:
            if self.state()['status'] not in ('awaiting_user_review','test_fixture_candidate','production_candidate_pending_review','video_ready_for_review','blocked_missing_inputs','blocked'):self.update(status='blocked')
            atomic_json(self.root/'status.local.json',self.state())
            if self.manifest and self.state()['status'] in ('test_fixture_candidate','production_candidate_pending_review'):
                from .structure import hierarchy
                atomic_json(self.root/'hierarchy.local.json',hierarchy(self))
        return self.state()
    def revise(self,chapter_id,patch):
        if self.config.production_mode=='manual_segments':
            from .segments import SegmentStudio
            SegmentStudio(self).assert_mutable(chapter_id)
        if chapter_id not in {c.id for c in self.manifest.chapters}:raise ValueError('Unknown chapter')
        if set(patch)-{'scenes','assets','source_files','source_approval','reason'} or not patch.get('reason'):raise ValueError('Scoped visual patch and explicit reason required')
        from .patches import validate_visual_patch
        ch=next(c for c in self.manifest.chapters if c.id==chapter_id)
        validate_visual_patch(ch,patch)
        if patch.get('source_files'):
            if self.manifest.entry_stage!='source':raise ValueError('Source patch requires an imported source project')
            from .source_revision import source_files
            source_files(self,ch,patch)
            if not self.manifest.fixture and not patch.get('source_approval'):raise ValueError('Changed source needs a new explicit user approval and safety proof')
        for sid,ref in patch.get('assets',{}).items():
            if sid not in {s['id'] for s in ch.scenes if s['component']=='image_motion'} or not self.memory:raise ValueError('Asset replacement requires an actual image shot and creative library')
            a,p=self.memory.file(ref['id'],ref['version'])
            if a['metadata']['rights']!='allowed' or a['metadata']['lifecycle']=='archived' or (not self.manifest.fixture and a['metadata']['lifecycle']!='active'):
                raise ValueError('Replacement material is not eligible')
            if p.suffix.lower() not in ('.png','.jpg','.jpeg','.svg','.webp'):raise ValueError('Replacement is not an image')
        body=self.body();old=body['chapter_engine']['revisions'].get(chapter_id,{})
        revision={**old,'scenes':{**old.get('scenes',{}),**patch.get('scenes',{})},'assets':{**old.get('assets',{}),**patch.get('assets',{})},'reason':patch['reason']}
        if patch.get('source_files'):revision['source_files']={**old.get('source_files',{}),**patch['source_files']}
        if patch.get('source_approval'):revision['source_approval']=patch['source_approval']
        fields=('scenes','assets','source_files','source_approval')
        if {k:v for k,v in revision.items() if k in fields}=={k:v for k,v in old.items() if k in fields}:return
        history=body['chapter_engine'].setdefault('revision_history',[])
        if self.config.production_mode!='manual_segments' and sum(r['chapter']==chapter_id for r in history)>=self.config.max_revisions:raise ValueError('Bounded chapter revision limit reached')
        history.append({'chapter':chapter_id,'previous':old,'new':revision,'at':now()})
        body['chapter_engine']['revisions'][chapter_id]=revision;self.store.put(self.pid,body)
        self.chapter_plan(next(ch for ch in self.manifest.chapters if ch.id==chapter_id))
        self.event('chapter_revision','只使受影响章节及全局合成失效，文稿、配音与其他章节不重做。',chapter=chapter_id,reason=patch['reason'])
