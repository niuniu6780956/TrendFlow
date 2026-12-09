"""Read-only preflight; reuses original content/voice/scene validators."""
import json
import os
from pathlib import Path
import sqlite3
from jsonschema.exceptions import ValidationError as SchemaError
from ..collaboration.store import digest
from ..collaboration.artifacts import file_hash
from ..studio.chapters import ImportManifest,ChapterProductionApp
from ..studio.imports import ImportedFile,document,review_coverage,validate_voice
from ..studio.components import catalog
from .security import bounded_path


def check(config,root,creative=None,web_pid='',*,operation='run',patch=None,chapter=None,resources=True):
    from .security import storage_roots
    root=Path(root);roots=[*storage_roots(root),root/'examples']
    issues=[];inputs=[];assets=[];state={'revisions':{},'chapters':{}}
    if (Path(config.output_dir)/'registry/collaboration.sqlite3').is_file():
        p=bounded_path(Path(config.output_dir)/'registry/collaboration.sqlite3',roots)
        db=sqlite3.connect(f'{p.as_uri()}?mode=ro',uri=True)
        try:
            row=db.execute('SELECT body FROM productions LIMIT 1').fetchone()
            if row:state=json.loads(row[0]).get('chapter_engine',state)
        finally:db.close()
    if not config.import_manifest:return {'executable':False,'issues':['没有本地工程导入清单；此项目请使用正式生产计划与独立授权入口。'],'signature':digest(config.model_dump()),'assets':[]}
    path=bounded_path(config.import_manifest,roots);manifest=ImportManifest.model_validate(json.loads(path.read_text(encoding='utf8')))
    segment_plan=None
    if config.production_mode=='manual_segments' and (Path(config.output_dir)/'segment-plans.sqlite3').is_file():
        from ..studio.segment_planning import EditableSegmentPlan,apply_plan
        segment_plan=EditableSegmentPlan(config.output_dir,config,manifest).read()
        if not segment_plan['confirmed']:issues.append('最新分段计划尚未由用户确认')
        if not segment_plan['executable']:issues.extend(segment_plan['blocked'])
        if segment_plan['confirmed'] and segment_plan['executable']:config,manifest=apply_plan(config.output_dir,config,manifest)
    probe=ChapterProductionApp.__new__(ChapterProductionApp);probe.config=config;probe.manifest=manifest;probe.state=lambda:state
    from ..agents import AgentRegistry
    registry=AgentRegistry() if any(c.files for c in manifest.chapters) else None
    if manifest.entry_stage!=config.entry_stage:issues.append('入口与清单不一致')
    if abs(sum(c.duration for c in manifest.chapters)-config.duration)>1/config.fps:issues.append('章节总时间不匹配')
    if len({c.id for c in manifest.chapters})!=len(manifest.chapters):issues.append('章节ID重复')
    if operation=='revise':
        from ..studio.patches import validate_visual_patch
        target=next((c for c in manifest.chapters if c.id==chapter),None)
        if not target or not patch:issues.append('修订缺少有效章节和补丁')
        else:
            validate_visual_patch(target,patch)
            for raw in patch.get('source_files',{}).values():
                ref=ImportedFile.model_validate(raw);bounded_path(ref.path,roots);ref.verify()
            for raw in [patch.get('source_approval'),manifest.component_approval]:
                if raw:
                    ref=ImportedFile.model_validate(raw);bounded_path(ref.path,roots);approval=document(ref)
                    if approval.get('safety_report'):
                        proof=ImportedFile.model_validate(approval['safety_report']);bounded_path(proof.path,roots);proof.verify()
    if manifest.component_approval:
        approval=document(manifest.component_approval)
        if approval.get('safety_report'):
            proof=ImportedFile.model_validate(approval['safety_report']);bounded_path(proof.path,roots);proof.verify()
    for ch in manifest.chapters:
        try:
            for name,ref in [*ch.files.items(),*ch.source_files.items()]:
                p=bounded_path(ref.path,roots);ref.verify();inputs.append([ch.id,name,ref.sha256])
                if ref.registry:bounded_path(Path(ref.registry)/'collaboration.sqlite3',roots)
            if manifest.entry_stage=='video':
                if 'video' not in ch.files:issues.append(ch.id+' 缺少video')
                continue
            missing={'script','narration','board','review','voice','timeline','captions','voice_receipt'}-set(ch.files)
            if missing:issues.append(ch.id+' 缺少 '+', '.join(sorted(missing)));continue
            script=document(ch.files['script'],registry);narr=document(ch.files['narration'],registry);document(ch.files['board'],registry)
            if '\n'.join(x['text'] for x in script['segments']).strip()!=narr.strip():raise ValueError('双稿不一致')
            if not review_coverage(ch.files['review'],[ch.files[x].sha256 for x in ('script','narration','board')],registry):raise ValueError('原审核父级闭包未覆盖实际双稿/分镜')
            duration=validate_voice(ch.files['voice'],ch.files['timeline'],ch.files['captions'],narr)
            if duration>ch.duration-1.5:raise ValueError('实测旁白不能容纳于章节')
            if document(ch.files['voice_receipt'])['audio_sha256']!=ch.files['voice'].sha256:raise ValueError('语音收据哈希不一致')
            if manifest.entry_stage=='source':
                if 'src/index.html' not in ch.source_files:raise ValueError('缺少真实源码入口')
                for name in ch.source_files:
                    p=Path(name)
                    if p.is_absolute() or '..' in p.parts or p.parts[0] not in ('src','assets'):raise ValueError('源码目录越界')
            else:probe.chapter_plan(ch)
            if not manifest.fixture and not probe.component_approval_valid(ch):raise ValueError('候选组件缺少用户认可与安全证据')
        except (ValueError,KeyError,OSError,sqlite3.Error,SchemaError) as exc:issues.append(ch.id+' 校验失败：'+type(exc).__name__)
    for cid,old in state.get('chapters',{}).items():
        try:
            for name,h in old.get('files',{}).items():
                p=bounded_path(Path(old['workspace'])/name.replace('\\','/'),roots)
                if file_hash(p)!=h:raise ValueError('缓存内容哈希变化')
        except (ValueError,OSError,KeyError):issues.append(cid+' 已登记缓存损坏或缺失，不能静默复用')
    lib=None;profile=None
    try:
        if creative:
            from ..creative_memory import CreativeLibrary
            lib=CreativeLibrary(creative)
            # Every eligible asset version, profile and existing selection affect this execution.
            for a in lib.store.assets():
                if a['metadata']['rights']=='allowed' and a['metadata']['lifecycle']!='archived':
                    lib.file(a['id']);assets.append([a['id'],a['version'],a['sha256'],a['metadata'],lib.quality(a)])
            for c in state.get('chapters',{}).values():
                for m in c.get('matching',{}).get('matches',[]):
                    if m.get('applied') and m.get('selected'):
                        a,_=lib.file(m['selected']['id'])
                        if a['metadata']['rights']!='allowed' or a['metadata']['lifecycle']=='archived':issues.append('已应用素材授权已撤销')
            if operation=='revise' and patch:
                target=next((c for c in manifest.chapters if c.id==chapter),None)
                for sid,ref in patch.get('assets',{}).items():
                    if not target or sid not in {s['id'] for s in target.scenes if s['component']=='image_motion'}:raise ValueError('替换素材缺少实际图片镜头')
                    a,p=lib.file(ref['id'],ref['version'])
                    latest=lib.detail(ref['id'])
                    if latest['metadata']['rights']!='allowed' or latest['metadata']['lifecycle']=='archived':raise ValueError('替换素材当前许可已撤销')
                    if a['metadata']['rights']!='allowed' or a['metadata']['lifecycle']=='archived' or (not manifest.fixture and a['metadata']['lifecycle']!='active'):raise ValueError('替换素材未获生产认可或许可')
                    if p.suffix.lower() not in ('.png','.jpg','.jpeg','.svg','.webp'):raise ValueError('替换素材不是图片')
            choice=state.get('music_choice') or {}
            if choice.get('creative_id'):
                a,_=lib.file(choice['creative_id'])
                if a['metadata']['rights']!='allowed' or a['metadata']['lifecycle']!='active':issues.append('已选音乐许可已失效')
        profile=lib.profile_signature() if lib else None
    except (ValueError,OSError,sqlite3.Error,KeyError):issues.append('素材库校验失败：文件缺失、内容变化、版本或许可不符合；请先修复素材记录')
    finally:
        if lib:lib.close()
    if not issues and manifest.entry_stage!='video':
        try:
            from ..render_bridge import host_runtime
            runtime=host_runtime()
            if not all(Path(runtime[x]).exists() for x in ('node','ffmpeg','node_modules')):issues.append('本机渲染运行时不完整')
            chrome=[Path(os.getenv(v,''))/'Google/Chrome/Application/chrome.exe' for v in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA')]
            if os.name=='nt' and not any(p.is_file() for p in chrome):issues.append('未发现现有Chrome')
            from ..music.library import AssetLibrary
            music=AssetLibrary()
            try:
                tracks=[t for t in music.search(professional_only=True) if t['metadata'].get('duration_seconds',0)>=config.duration+16]
                if not tracks:issues.append('缺少足够时长且已验证许可的背景音乐')
                assets.extend([['music',t['sha256'],t['metadata']] for t in tracks])
            finally:music.close()
        except Exception as exc:issues.append('渲染能力检查失败：'+type(exc).__name__)
    basis=digest({'config':config.model_dump(),'manifest':file_hash(path),'inputs':inputs,'assets':assets,'profile':profile,
        **({'segment_plan':segment_plan['signature']} if segment_plan else {}),
        'components':catalog()['source_sha256'],'implementation':[(n,file_hash(root/'trendflow'/n)) for n in ('render.mjs','studio/chapter_media.py','studio/components.py') if (root/'trendflow'/n).is_file()],'revisions':state.get('revisions',{})})
    signature=digest({'basis':basis,'operation':operation,'patch':patch,'chapter':chapter})
    if resources:
        from ..resource_gate import HeavyWorkGate,ResourceBusy,active_external_renderers
        try:
            with HeavyWorkGate('studio-preflight',timeout=0):pass
            if active_external_renderers():issues.append('现有渲染进程占用资源')
        except ResourceBusy:issues.append('本地渲染/语义资源正在占用')
    return {'executable':not issues,'issues':issues,'signature':signature,'basis':basis,'assets':assets,'input_count':len(inputs)}
