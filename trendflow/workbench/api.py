"""Local-only HTTP adapter over the existing production and creative APIs."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import time
from uuid import uuid4
from contextlib import contextmanager
from urllib.parse import urlsplit
from fastapi import FastAPI,HTTPException,Request,UploadFile,File,Form
from fastapi.responses import JSONResponse,StreamingResponse,FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,ConfigDict,Field
from ..config import ROOT
from ..studio.config import ProductionConfig
from ..studio.chapters import ImportManifest
from ..collaboration.store import digest,now
from ..collaboration.artifacts import file_hash
from ..gateway.config import atomic_json
from ..gateway.security import nonsecret
from ..creative_memory import CreativeLibrary
from .catalog import Catalog,read
from .security import bounded_path,redacted,UPLOAD,MEDIA,TEXT


class Strict(BaseModel):model_config=ConfigDict(extra='forbid')
class ProjectRequest(Strict):
    config: dict
    use_memory: bool=True
    auto_review: bool=False
    music_direction: str='专业背景音乐，人声优先'
    video_type: str='知识解说'
    def model_post_init(self,__context):
        self.config.setdefault('production_mode','manual_segments')
class Launch(Strict):
    preview_signature: str
    idempotency_key: str=Field(min_length=12,max_length=100)
    operation: str='run'
    chapter: str|None=None
    chapters: list[str]|None=Field(default=None,min_length=1,max_length=200)
    patch: dict|None=None
    authorization_id: str|None=None
    segment_signature: str|None=None
class Mutation(Strict):
    action: str
    patch: dict=Field(default_factory=dict)
    version: int|None=None
class PreferenceRequest(Strict):
    text: str=Field(min_length=1,max_length=1000)
    scope: str='*'
    confirmed: bool=False
    polarity: str='like'
    dimension: str='general'
class FeedbackRequest(Strict):
    project: str
    video_url: str
    text: str=Field(min_length=1,max_length=4000)
    start: float=Field(ge=0)
    end: float=Field(gt=0)
    rating: float|None=Field(default=None,ge=1,le=5)


def create_app(root=ROOT,*,data_root=None,creative_root=None,allow_worker=True):
    root=Path(root).resolve();data=Path(data_root or root/'data/studio').resolve();data.mkdir(parents=True,exist_ok=True)
    creative=Path(creative_root or root/'data/creative').resolve()
    db_path=data/'studio.sqlite3';token=secrets.token_urlsafe(32)
    @contextmanager
    def database():
        con=sqlite3.connect(db_path,timeout=20);con.row_factory=sqlite3.Row;con.execute('PRAGMA busy_timeout=20000')
        try:yield con;con.commit()
        finally:con.close()
    with database() as db:
        db.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,path TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,project TEXT,request_key TEXT UNIQUE,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS upload_staging(path TEXT PRIMARY KEY,body TEXT NOT NULL);
        ''')
    with database() as db:
        columns={r[1] for r in db.execute('PRAGMA table_info(files)')}
        for name in ('sha256','stamp','context'):
            if name not in columns:db.execute('ALTER TABLE files ADD COLUMN '+name+' TEXT')
    app=FastAPI(title='TrendFlow Studio',version='0.6.0-e.2.1',docs_url=None,redoc_url=None,openapi_url=None)
    app.state.csrf=token;app.state.data_root=data
    app.state.allow_worker=allow_worker
    @contextmanager
    def library():
        lib=CreativeLibrary(creative)
        try:yield lib
        finally:lib.close()
    def err(message,code=409):raise HTTPException(code,message)
    def cfg_for(pid,db):
        row=db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()
        if not row:err('历史项目只读；请导入为独立本地工程。')
        return json.loads(row[0])
    def validate_config(raw,pid=None):
        raw=dict(raw);default=root/'reports/studio'
        with database() as db:
            saved=db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone() if pid else None
            settings=db.execute('SELECT body FROM settings WHERE id=1').fetchone()
        if saved:target=Path(json.loads(saved[0])['config']['output_dir'])
        else:
            base=Path(json.loads(settings[0]).get('workspace_root',default)) if settings else default
            target=base/str(pid or 'preview')
        from .security import storage_roots
        raw['output_dir']=str(bounded_path(target,storage_roots(root),exists=False,directory=True))
        config=ProductionConfig.model_validate(raw)
        if config.prepared_content_manifest:
            from ..studio.prepared import load
            from ..agents import AgentRegistry
            load(config.prepared_content_manifest,AgentRegistry(),root=root)
        if config.import_manifest:
            p=bounded_path(config.import_manifest,[root/'reports',root/'data/studio',root/'examples'])
            manifest=ImportManifest.model_validate(read(p))
            if manifest.entry_stage!=config.entry_stage:raise ValueError('入口与导入清单不一致')
            for ch in manifest.chapters:
                for ref in [*ch.files.values(),*ch.source_files.values()]:
                    bounded_path(ref.path,storage_roots(root));ref.verify()
                    if ref.registry:bounded_path(Path(ref.registry)/'collaboration.sqlite3',[root/'reports',root/'data/studio'])
            if manifest.component_approval:bounded_path(manifest.component_approval.path,[root/'reports',root/'data/studio'])
        return config
    def plan(body,pid=None):
        config=validate_config(body['config'],pid);manifest=ImportManifest.model_validate(read(config.import_manifest)) if config.import_manifest else None
        inputs=[]
        if manifest:
            inputs=[{'chapter':c.id,'files':{n:r.sha256 for n,r in c.files.items()},'sources':{n:r.sha256 for n,r in c.source_files.items()}} for c in manifest.chapters]
        roles=agents()
        reuse=[]
        if body.get('use_memory'):
            with library() as lib:
                reuse=[{'id':a['id'],'name':a['metadata']['name'],'version':a['version'],'sha256':a['sha256'],'rights':a['metadata']['rights']} for a in lib.search(config.topic,production=True,mode='keyword',limit=3,project_id=pid or '')]
        from .preflight import check
        checked=check(config,root,creative if body.get('use_memory') else None,pid or '')
        return {'signature':digest({'preflight':checked['signature'],'options':{k:v for k,v in body.items() if k!='config'}}),'input_signature':checked['signature'],'input_basis':checked.get('basis'),'missing':checked['issues'],
            'topic':config.topic,'duration':config.duration,'chapters':len(manifest.chapters) if manifest else len(config.structure()['chapters']),
            'stages':['校验导入与原审核','章节素材与动画','本地渲染','合成与技术QA','专业审核待授权'],
            'roles':roles,'configured_agent_limit':sum(getattr(config.budgets,k) for k in ('content','preproduction','technical','review','revision')),
            'execution_agent_limit':0,'tts_limit':0,'upload_limit':0,'cost':'本地工程执行不产生模型费用；未来付费制作费用未知，须另行授权',
            'executable':checked['executable'],'fixture':manifest.fixture if manifest else False,'inputs':inputs,
            'authorization':'确认只启动本地导入工程；本轮付费生产不可从网页执行','memory_enabled':body.get('use_memory',True),
            'asset_plan':'按实际镜头检索本地已授权资产，选择理由在章节产物生成后展示' if body.get('use_memory') else '不接入个人审美记忆','reuse_candidates':reuse,
            'user_asset_shortlist':body.get('asset_shortlist',[]),
            'limitations':['暂停/取消编码未实现','自动专业审片需单独调用授权','不重试任何付费失败请求']}
    def agents():
        from ..agents import AgentRegistry
        from ..agents.runtime import AgentRuntime
        registry=AgentRegistry();runtime=AgentRuntime(registry);out=[]
        for r in registry.roles.values():
            state=runtime.availability(r);m=registry.gateway.models.get(r.model_alias)
            out.append({'id':r.role_id,'name':r.display_name,'department':r.department,'responsibilities':r.responsibilities,
                'alias':r.model_alias,'family':r.model_family,'model':getattr(m,'model_id',None),'provider':state.get('provider'),
                'protocol':state.get('protocol'),'availability':redacted(state),'timeout':r.timeout,'output_budget':r.output_budget})
        return out
    @app.middleware('http')
    async def local_guard(request,call_next):
        host=request.headers.get('host','')
        try:
            parsed=urlsplit('http://'+host)
            port=parsed.port
            if parsed.username is not None or parsed.password is not None or parsed.path or parsed.query or parsed.fragment:raise ValueError('Invalid Host')
        except ValueError:return JSONResponse({'detail':'本地服务Host格式无效'},403)
        if parsed.hostname not in ('127.0.0.1','localhost','testserver') or request.client and request.client.host not in ('127.0.0.1','::1','testclient'):
            return JSONResponse({'detail':'仅允许本机访问'},403)
        origin=request.headers.get('origin')
        if origin and origin not in ('http://'+host,'https://'+host):return JSONResponse({'detail':'跨站访问已拒绝'},403)
        if request.headers.get('sec-fetch-site')=='cross-site':return JSONResponse({'detail':'跨站访问已拒绝'},403)
        if request.method not in ('GET','HEAD','OPTIONS') and not secrets.compare_digest(request.headers.get('x-studio-token',''),token):return JSONResponse({'detail':'需要当前本机页面的操作令牌'},403)
        length=request.headers.get('content-length','0')
        if not length.isdigit() or len(length)>12:return JSONResponse({'detail':'Invalid content length'},400)
        if int(length)>220*1024**2:return JSONResponse({'detail':'上传超过本地限制'},413)
        response=await call_next(request)
        response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='no-referrer';response.headers['Cache-Control']='no-store'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        return response
    @app.exception_handler(ValueError)
    async def invalid(request,exc):return JSONResponse({'detail':'本地数据校验未通过，请核对文件、格式、版本或哈希。','error_type':type(exc).__name__},422)
    @app.exception_handler(OSError)
    async def os_error(request,exc):return JSONResponse({'detail':'本地文件操作失败，请核对路径、权限和资源占用。'},409)
    @app.exception_handler(sqlite3.Error)
    async def database_error(request,exc):return JSONResponse({'detail':'本地数据库暂不可用或正被占用；请核对状态后手动重试。'},503)
    from ..resource_gate import ResourceBusy
    @app.exception_handler(ResourceBusy)
    async def resource_busy(request,exc):return JSONResponse({'detail':'本地渲染或分析正在占用资源，请稍后再执行这项操作。'},409)
    from fastapi.exceptions import RequestValidationError
    @app.exception_handler(RequestValidationError)
    async def validation_error(request,exc):return JSONResponse({'detail':'输入字段、类型或范围不符合接口契约，请核对表单。'},422)
    @app.get('/api/session')
    def session():return {'token':token,'version':'0.6.0-E.2.1','segment_studio':True,'segment_planning':True,'paid_execution':False,'media_upload_to_models':False,'scoped_production_authorization':True}
    @app.get('/api/projects')
    def projects(offset:int=0,limit:int=100,refresh:bool=False):
        if offset<0 or not 1<=limit<=200:err('分页范围无效',422)
        with database() as db:
            cat=Catalog(root,db);rows=cat.projects(refresh);result=[]
            for row in rows[offset:offset+limit]:
                try:result.append(cat.summary(row))
                except (ValueError,OSError,sqlite3.Error,KeyError,TypeError,AttributeError):result.append({'id':row['id'],'title':row['title'],'status':'corrupt','kind':row['kind'],'videos':[],'error':'该项目损坏或不可访问；其他项目未受影响。'})
            return JSONResponse(result,headers={'X-Total-Count':str(len(rows)),'X-Has-More':str(offset+limit<len(rows)).lower()})
    @app.get('/api/projects/{pid}')
    def project(pid:str,video:str|None=None):
        with database() as db:
            catalog=Catalog(root,db)
            try:result=catalog.summary(catalog.get(pid),True)
            except (KeyError,TypeError,AttributeError):err('该项目记录字段不完整或类型不符，请核对本地证据；其他项目不受影响。',422)
            saved_version=db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()
            if not video and saved_version:
                default=json.loads(saved_version[0]).get('active_version')
                if default:video=default.rsplit('/',1)[-1]
            if video:
                if video not in {v['url'].rsplit('/',1)[-1] for v in result['videos']}|{c['video']['url'].rsplit('/',1)[-1] for c in result['chapters'] if c['video']}:err('视频不属于此项目',409)
                context=json.loads(db.execute('SELECT context FROM files WHERE id=?',(video,)).fetchone()[0])
                from .versions import validate
                validate(context,catalog.roots)
                result['captions']=context.get('documents',{}).get('narration/captions.json',{}).get('captions',[])
                result['selected_version']=context['version'];result['selected_source_hashes']={k:v['sha256'] for k,v in context.get('files',{}).items()}
                current_workspace=catalog.get(pid)['state'].get('delivery',{}).get('workspace')
                is_current=context['workspace']==current_workspace or any(context['workspace']==c.get('workspace') for c in catalog.get(pid)['state'].get('chapters',{}).values())
                if not is_current:result['chapters']=[]
                result['frozen_sources']=[{'name':k,'url':catalog.file_handle(v['path'])} for k,v in context.get('files',{}).items() if k.startswith('src/')]
                result['qa']=None;result['version_scope']='所选版本的冻结字幕/源码；不借用最新章节或QA'
                docs=context.get('documents',{});result['qa']=docs.get('qa/global-qa/technical-review.json') or docs.get('qa/chapter-qa/technical-review.json')
            row=db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()
            if row and result['status']!='corrupt':
                from .jobs import ACTIVE
                if result.get('job') and result['job']['status'] in ACTIVE:
                    result['preview']={'executable':False,'signature':None,'missing':['已有Worker正在执行或暂停；当前只能控制同一任务，不创建新执行。']}
                else:result['preview']=plan(json.loads(row[0]),pid)
            result['events'].extend({'id':'web-'+str(r[0]),**redacted(json.loads(r[1]))} for r in db.execute('SELECT seq,body FROM web_events WHERE project=? ORDER BY seq LIMIT 100',(pid,)))
            for e in result['events']:
                if 'summary' not in e:e['summary']=e.get('message')
                if 'at' not in e:e['at']=e.get('timestamp')
            if row:result['active_version']=json.loads(row[0]).get('active_version')
            assistant_calls=[json.loads(r[0]) for r in db.execute('SELECT body FROM creative_model_calls WHERE project=?',(pid,))]
            result['assistant_usage']={'calls':len(assistant_calls),'cost':'unknown' if assistant_calls else 0,
                'receipts':[{'id':r['id'],'status':r['status'],'usage':redacted(r.get('usage')),'duration':r.get('duration'),'error_type':r.get('error_type')} for r in assistant_calls]}
            return result
    @app.post('/api/projects/{pid}/assets')
    def project_asset(pid:str,value:dict):
        if set(value)!={'asset_id','version'}:err('需要实际素材ID与版本',422)
        with library() as lib:
            a,_=lib.file(value['asset_id'],int(value['version']));current=lib.detail(a['id'])
            if current['metadata']['rights']!='allowed' or current['metadata']['lifecycle']!='active':err('只有许可明确且已正式认可的素材可加入项目备选')
            if a['metadata']['kind']=='animation':err('动画组件仍需独立安全检查')
            item={'id':a['id'],'version':a['version'],'sha256':a['sha256'],'name':a['metadata']['name'],'status':'shortlisted_not_applied'}
        with database() as db:
            body=cfg_for(pid,db);items=body.setdefault('asset_shortlist',[])
            if item not in items:items.append(item)
            if len(items)>30:err('项目备选素材最多30项')
            db.execute('UPDATE projects SET body=? WHERE id=?',(json.dumps(body,ensure_ascii=False),pid))
        return {'saved':True,'item':item,'note':'素材备选不等于镜头应用；需在具体章节的局部素材补丁中指定，仍执行原许可校验'}
    @app.post('/api/preview')
    def preview(req:ProjectRequest):return plan(req.model_dump())
    @app.post('/api/projects')
    def create(req:ProjectRequest):
        pid=uuid4().hex;body=req.model_dump();body['config']=validate_config(body['config'],pid).model_dump();nonsecret(body)
        with database() as db:db.execute('INSERT INTO projects VALUES(?,?)',(pid,json.dumps(body,ensure_ascii=False)))
        return {'id':pid,'preview':plan(body,pid)}
    @app.post('/api/projects/{pid}/execute')
    def execute(pid:str,req:Launch):
        if not allow_worker:err('Worker disabled in this test server')
        if req.operation not in ('run','resume','revise','compose','produce','produce_resume'):err('Unsupported operation',422)
        with database() as db:
            db.execute('BEGIN IMMEDIATE')
            repeated=db.execute('SELECT project,body FROM jobs WHERE request_key=?',(req.idempotency_key,)).fetchone()
            if repeated:
                if repeated[0]!=pid:err('幂等键已属于另一项目')
                old=json.loads(repeated[1])
                if old.get('request_signature') and old['request_signature']!=digest(req.model_dump(exclude={'idempotency_key'})):err('同一幂等键对应的操作范围发生变化')
                return {**old,'deduplicated':True}
            body=cfg_for(pid,db)
            if any(json.loads(r[0])['status']=='running' for r in db.execute('SELECT body FROM creative_model_calls')):err('有创作助手请求在途；先核对结果，不并发新增生产任务。')
            if req.operation in ('produce','produce_resume'):
                preview=app.state.formal_plan(body,pid)
                if req.preview_signature!=preview['signature'] or not req.authorization_id:err('正式生产需要当前预览与独立授权')
                from .authorization import Authorizer
                consent=Authorizer(db_path,req.authorization_id,pid).record(db)
                if consent['request']['plan']!=preview['signature']:err('授权绑定的输入/路由已变更')
                if preview['blocked']:err('；'.join(preview['blocked']))
                preview={**preview,'input_basis':preview['signature']}
            else:preview=plan(body,pid)
            if req.preview_signature!=preview['signature']:err('预览或输入版本已变化，请重新核对。')
            if not preview['executable']:err('缺少已审核内容/真实语音等导入输入；付费入口本轮未开放。')
            from .jobs import recover
            for row in db.execute('SELECT body FROM jobs').fetchall():
                job=recover(db,json.loads(row[0]))
                if job['status'] in __import__('trendflow.workbench.jobs',fromlist=['ACTIVE']).ACTIVE:err('已有本地生产在执行或暂停，稍后恢复。')
            # Recovery may commit; reserve under a new immediate lock and recheck.
            if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
            for row in db.execute('SELECT body FROM jobs'):
                if json.loads(row[0])['status'] in __import__('trendflow.workbench.jobs',fromlist=['ACTIVE']).ACTIVE:err('已有本地生产在执行或暂停，稍后恢复。')
            if req.operation=='revise' and (not req.chapter or not req.patch):err('需要具体章节及局部补丁',422)
            jid=uuid4().hex;folder=data/'jobs'/jid
            config=validate_config(body['config'],pid)
            if req.operation=='compose':
                if config.production_mode!='manual_segments':err('该入口仅用于分段人工审核模式')
                from ..studio.service import open_production
                from ..studio.segments import SegmentStudio
                with library() as lib:
                    engine=open_production(config,resume=True,creative_memory=lib if body['use_memory'] else None)
                    try:gate=SegmentStudio(engine).gate()
                    finally:engine.close()
                if not gate['allowed']:err('正式合成门禁：'+'；'.join(gate['blockers']))
                if req.segment_signature!=gate['signature']:err('分段认可或合成输入已变化，请重新核对')
            from .preflight import check
            execution={'executable':True,'basis':preview['signature'],'signature':preview['signature']} if req.operation in ('produce','produce_resume') else check(config,root,creative if body['use_memory'] else None,pid,operation=req.operation,patch=req.patch,chapter=req.chapter)
            if not execution['executable']:err('执行检查未通过：'+'；'.join(execution['issues']))
            if execution.get('basis')!=preview.get('input_basis'):err('预检期间实际输入发生变化，请重新确认计划。')
            folder.mkdir(parents=True);atomic_json(folder/'config.local.json',config.model_dump())
            job={'id':jid,'project':pid,'status':'reserved','reserved_at':time.time(),'operation':req.operation,'model_calls':0,'tts_calls':0,'media_uploads':0,
                'request_signature':digest(req.model_dump(exclude={'idempotency_key'})),'request_path':str((folder/'request.local.json').resolve())}
            payload={'root':str(root),'creative':str(creative) if body['use_memory'] else None,'config':str(folder/'config.local.json'),
                'input_signature':execution['signature'],'pid':pid,'job':jid,'db':str(db_path),'operation':req.operation,'chapter':req.chapter,'patch':req.patch}
            payload['authorization_id']=req.authorization_id
            payload['segment_signature']=req.segment_signature
            payload['chapters']=req.chapters
            settings=db.execute('SELECT body FROM settings WHERE id=1').fetchone()
            temporary=json.loads(settings[0]).get('temporary_root') if settings else None
            from .resources import inspect
            resource=inspect(config,data,temporary)
            if resource['issues']:err('；'.join(resource['issues']))
            atomic_json(folder/'request.local.json',payload)
            db.execute('INSERT INTO jobs VALUES(?,?,?,?)',(jid,pid,req.idempotency_key,json.dumps(job)));db.commit()
            try:
                with (folder/'worker.local.log').open('wb') as log:
                    process=subprocess.Popen([sys.executable,'-m','trendflow.workbench.worker',str(folder/'request.local.json')],cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env={**os.environ,'PYTHONUTF8':'1',**({'TEMP':temporary,'TMP':temporary} if temporary else {})})
                from .jobs import transition,identity,load
                try:job=transition(db,jid,'running',**identity(process.pid,folder/'request.local.json'))
                except __import__('psutil').NoSuchProcess:job=load(db,jid)
                return job
            except Exception:
                from .jobs import transition
                job=transition(db,jid,'failed',reason='本地Worker启动失败；未重试。',error_code='WORKER_START_FAILED');return job
            return job
    @app.get('/api/projects/{pid}/events')
    async def events(pid:str,request:Request,after:int=0):
        last=request.headers.get('last-event-id','0') or '0'
        if not last.isdigit() or len(last)>16:err('Invalid event cursor',422)
        cursor=max(after,int(last))
        with database() as db:row=Catalog(root,db).get(pid)
        registry=Path(row['root'])/'registry/collaboration.sqlite3'
        if registry.is_file():registry=bounded_path(registry,Catalog(root,db).roots)
        async def stream():
            nonlocal cursor
            while not await request.is_disconnected():
                if registry.is_file():
                    from .security import storage_roots
                    safe_registry=bounded_path(registry,storage_roots(root))
                    con=sqlite3.connect(safe_registry)
                    try:
                        records=con.execute('SELECT seq,body FROM events WHERE seq>? ORDER BY seq LIMIT 100',(cursor,)).fetchall()
                        for seq,body in records:
                            cursor=seq
                            try:
                                b=json.loads(body)
                                if not isinstance(b,dict):raise ValueError('Invalid event')
                            except ValueError:
                                yield 'id: '+str(seq)+'\nevent: diagnostic\ndata: '+json.dumps({'id':seq,'summary':'一条事件损坏，已隔离；请核对任务状态。'},ensure_ascii=False)+'\n\n'
                                continue
                            yield 'id: '+str(seq)+'\ndata: '+json.dumps(redacted({'id':seq,'kind':b.get('event_type'),'summary':b.get('summary'),'at':b.get('timestamp'),'role':b.get('role_id')}),ensure_ascii=False)+'\n\n'
                    except sqlite3.Error:
                        yield 'event: diagnostic\ndata: '+json.dumps({'summary':'事件注册库暂不可读，请核对任务状态。'},ensure_ascii=False)+'\n\n'
                        return
                    finally:con.close()
                yield ': heartbeat\n\n';await asyncio.sleep(1)
        return StreamingResponse(stream(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no'})
    @app.api_route('/api/files/{fid}',methods=['GET','HEAD'])
    def media(fid:str,request:Request):
        from .security import verified_stream
        with database() as db:
            row=db.execute('SELECT path,sha256 FROM files WHERE id=?',(fid,)).fetchone()
            if not row:err('Unknown file capability',404)
            if not row[1]:err('旧文件能力已失效，请刷新页面。',410)
            catalog=Catalog(root,db);path=bounded_path(row[0],catalog.roots)
            from .security import public_name
            public_name(path,next(r for r in [root,*catalog.roots] if path.is_relative_to(r)))
        context=verified_stream(path,catalog.roots,row[1])
        try:stream,_,path=context.__enter__()
        except (ValueError,OSError):err('该文件已被替换、移动或正被写入，请刷新并选择有效版本。',410)
        size=__import__('os').fstat(stream.fileno()).st_size
        start=0;end=size-1;status=200
        import re,mimetypes
        range_header=request.headers.get('range')
        if range_header:
            m=re.fullmatch(r'bytes=(\d*)-(\d*)',range_header)
            if not m or not any(m.groups()):context.__exit__(None,None,None);return JSONResponse({'detail':'Invalid range'},416,headers={'Content-Range':f'bytes */{size}'})
            if m[1]:start=int(m[1]);end=min(int(m[2]) if m[2] else size-1,size-1)
            else:start=max(0,size-int(m[2]))
            if start> end or start>=size:context.__exit__(None,None,None);return JSONResponse({'detail':'Range outside media'},416,headers={'Content-Range':f'bytes */{size}'})
            status=206
        mime=mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        if path.suffix.lower() in TEXT:mime='text/plain; charset=utf-8'
        headers={'Accept-Ranges':'bytes','Content-Length':str(end-start+1),'Content-Disposition':"inline; filename=\"local-media"+path.suffix+'\"'}
        if status==206:headers['Content-Range']=f'bytes {start}-{end}/{size}'
        def chunks():
            try:
                if request.method=='HEAD':return
                stream.seek(start);remaining=end-start+1
                while remaining>0:
                    chunk=stream.read(min(256*1024,remaining))
                    if not chunk:break
                    remaining-=len(chunk);yield chunk
            finally:context.__exit__(None,None,None)
        from starlette.background import BackgroundTask
        return StreamingResponse(chunks(),status_code=status,media_type=mime,headers=headers,background=BackgroundTask(context.__exit__,None,None,None))
    @app.get('/api/agents')
    def roles():return agents()
    @app.get('/api/components')
    def components():
        from ..studio.components import catalog
        return catalog()
    @app.get('/api/component-module')
    def component_module():
        return FileResponse(root/'trendflow/studio/components/renderers.js',media_type='text/javascript')
    @app.get('/api/assets')
    def assets(q:str='',kind:str|None=None,mode:str='keyword',rights:str|None=None,offset:int=0,limit:int=100):
        with library() as lib,database() as db:
            if offset<0 or not 1<=limit<=200:err('分页范围无效',422)
            if q:
                matched=lib.search(q,kind=kind,production=False,mode=mode,rights=rights,limit=20);total=len(matched);rows=matched[offset:offset+limit]
            else:
                where=[];params=[]
                for key,value in (('kind',kind),('rights',rights)):
                    if value:where.append("json_extract(v.body,'$.metadata."+key+"')=?");params.append(value)
                clause=(' WHERE '+' AND '.join(where)) if where else ''
                sql=' FROM creative_assets a JOIN creative_versions v ON v.asset_id=a.id AND v.version=a.current_version'+clause
                total=lib.store.db.execute('SELECT COUNT(*)'+sql,params).fetchone()[0]
                rows=[json.loads(r[0]) for r in lib.store.db.execute('SELECT v.body'+sql+' ORDER BY a.id LIMIT ? OFFSET ?',[*params,limit,offset])]
            catalog=Catalog(root,db);result=[]
            for a in rows:
                if kind and a['metadata']['kind']!=kind or rights and a['metadata']['rights']!=rights:continue
                import mimetypes
                a=dict(a)
                try:_,p=lib.file(a['id'])
                except (ValueError,OSError):
                    result.append({'id':a['id'],'version':a['version'],'metadata':a['metadata'],'url':None,'unavailable':True,'error':'素材文件缺失或损坏','previews':[]});continue
                a['url']=catalog.file_handle(p) if p.suffix.lower() in MEDIA|TEXT else None;a['mime']='text/plain' if p.suffix.lower() in TEXT else mimetypes.guess_type(p.name)[0] or ''
                a.pop('local_path',None);a.pop('original_path',None);a.pop('artifact_id',None)
                a['quality']=lib.quality(a);a['usage']=lib.stats(a['id']);a['previews']=[]
                for v in a.get('analysis',{}).get('previews',[]):
                    try:a['previews'].append(catalog.file_handle(v['path']))
                    except ValueError:pass
                result.append(redacted(a))
            return JSONResponse(result,headers={'X-Total-Count':str(total),'X-Has-More':str(offset+limit<total).lower()})
    @app.get('/api/assets/{aid}')
    def asset(aid:str):
        with library() as lib:
            a=lib.describe(aid);a.pop('local_path',None);a.pop('original_path',None)
            return redacted(a)
    @app.post('/api/assets/{aid}')
    def update_asset(aid:str,req:Mutation):
        with library() as lib:
            if req.action=='favorite':return lib.update(aid,{'favorite':bool(req.patch.get('favorite',True))})['version']
            if req.action=='archive':return lib.update(aid,{'lifecycle':'archived'})['version']
            if req.action=='rate':lib.rate(aid,float(req.patch['score']),note='Explicit user Studio rating');return {'saved':True}
            if req.action=='rollback':return lib.rollback(aid,req.version)['version']
            if req.action=='analyze':return redacted(lib.analyze(aid)['analysis'])
            if req.action=='approve':
                if req.patch.get('confirmed') is not True:err('需要明确认可')
                a,p=lib.file(aid)
                if a['metadata']['rights']!='allowed':err('许可不明确，不能正式认可使用')
                if a['metadata']['kind']=='animation':err('动画源码需独立安全检查，不能仅靠点击投入生产')
                return lib.update(aid,{'user_confirmed':True,'lifecycle':'active'})['version']
            err('Unsupported asset operation',422)
    @app.post('/api/import-asset')
    async def import_asset(file:UploadFile=File(...),metadata:str=Form(...)):
        ext=Path(file.filename or '').suffix.lower()
        if ext not in UPLOAD:err('不支持该文件类型',422)
        m=json.loads(metadata);m['lifecycle']='candidate';m['user_confirmed']=False;m['source']=m.get('source') or 'User local browser import; no remote upload'
        p=data/'staging'/(uuid4().hex+ext);p.parent.mkdir(parents=True,exist_ok=True);size=0
        import psutil
        with database() as db:db.execute('INSERT INTO upload_staging VALUES(?,?)',(str(p),json.dumps({'path':str(p),'status':'writing','pid':os.getpid(),'created':psutil.Process().create_time()})))
        try:
            with p.open('wb') as dest:
                while chunk:=await file.read(1024*1024):
                    size+=len(chunk)
                    if size>200*1024**2:err('文件超过200MiB',413)
                    dest.write(chunk)
            m['parameters']={**m.get('parameters',{}),'studio_ephemeral_upload':True,'original_filename':Path(file.filename or 'file').name}
            def ingest():
                from .storage import validate_upload
                validate_upload(p)
                with library() as lib:
                    a=lib.import_file(p,m)
                    # Repeated uploads do not redo an existing successful analysis.
                    current=lib.detail(a['id'])
                    if not current.get('analysis'):
                        try:lib.analyze(a['id'])
                        except Exception:lib.store.audit('studio_analysis_deferred',{'asset_id':a['id'],'reason':'local analysis unavailable; explicit retry only'})
                    return {'id':a['id'],'version':lib.detail(a['id'])['version'],'sha256':a['sha256'],'status':a['metadata']['lifecycle'],'deduplicated':a.get('deduplicated',False),'remote_model_uploads':0}
            return await asyncio.to_thread(ingest)
        finally:
            p.unlink(missing_ok=True)
            with database() as db:db.execute('DELETE FROM upload_staging WHERE path=?',(str(p),))
            await file.close()
    @app.get('/api/storage')
    def storage():
        from .storage import preview
        with database() as db:return preview(data,creative,db,root)
    @app.post('/api/storage/cleanup')
    def storage_cleanup(value:dict):
        from .storage import clean
        with database() as db:
            db.execute('BEGIN IMMEDIATE')
            return clean(data,creative,db,value.get('signature'),root)
    @app.post('/api/import-manifest')
    async def import_manifest(file:UploadFile=File(...)):
        raw=await file.read(2_000_001)
        if len(raw)>2_000_000:err('Manifest exceeds2MB',413)
        value=json.loads(raw);ImportManifest.model_validate(value);nonsecret(value)
        p=data/'uploads'/(uuid4().hex+'.json');p.parent.mkdir(parents=True,exist_ok=True);atomic_json(p,value)
        return {'path':str(p)}
    @app.get('/api/preferences')
    def preferences():
        with library() as lib:return lib.profile.list()
    @app.post('/api/preferences')
    def add_preference(req:PreferenceRequest):
        if not req.scope.strip():err('Scope required',422)
        if req.scope!='*':
            with database() as db:Catalog(root,db).get(req.scope)
        with library() as lib:
            tags=sorted({tag for a in lib.store.assets() for tag in a['metadata']['tags'] if tag in req.text})[:20]
            return lib.profile.add({'key':'studio.'+uuid4().hex,'text':req.text,'scope':req.scope,'polarity':req.polarity,'dimension':req.dimension,'tags':tags,
                'origin':'user_project' if req.confirmed and req.scope!='*' else 'user_explicit' if req.confirmed else 'ai_inferred','status':'active' if req.confirmed else 'candidate',
                'source':'Explicit local Studio entry; tags are literal mentions of existing asset tags' if req.confirmed else 'Studio preference candidate pending user confirmation','confidence':1 if req.confirmed else .4})
    @app.post('/api/preferences/{mid}')
    def update_preference(mid:str,req:Mutation):
        with library() as lib:
            p=lib.profile
            if req.action=='edit':
                patch=dict(req.patch)
                if 'text' in patch:patch['tags']=sorted({tag for a in lib.store.assets() for tag in a['metadata']['tags'] if tag in patch['text']})[:20]
                return p.edit(mid,patch)
            if req.action=='disable':return p.disable(mid)
            if req.action=='delete':return p.delete(mid)
            if req.action=='confirm':return p.confirm(mid,source='User explicitly confirmed in Studio')
            if req.action=='rollback':return p.rollback(mid,req.version)
            err('Unsupported memory operation',422)
    @app.get('/api/feedback')
    def feedback_list():
        with library() as lib:return [redacted(json.loads(r[0])) for r in lib.store.db.execute('SELECT body FROM creative_feedback ORDER BY rowid DESC LIMIT 30')]
    @app.post('/api/feedback')
    def feedback(req:FeedbackRequest):
        from ..creative_memory.feedback_text import submit_text
        from ..studio.review_mapping import locate
        with database() as db:
            cat=Catalog(root,db);row=cat.get(req.project);summary=cat.summary(row,True)
            owned={v['url'] for v in summary['videos']}|{c['video']['url'] for c in summary['chapters'] if c['video']}
            if req.video_url not in owned:err('反馈必须绑定此项目实际视频版本')
            fid=req.video_url.rsplit('/',1)[-1];record=db.execute('SELECT path,sha256,context FROM files WHERE id=?',(fid,)).fetchone();path=Path(record[0])
            from .versions import validate,locate as locate_version
            context=json.loads(record[2]);validate(context,cat.roots)
            from .security import verified_stream
            with verified_stream(path,cat.roots,record[1]):pass
            coords=locate_version(context,req.start,req.end)
        with library() as lib,verified_stream(path,cat.roots,record[1]):
            a=lib.import_file(path,{'kind':'visual','name':row['title'],'source':'actual Studio project video version','rights':'restricted',
                'license_note':'Local feedback reference, not a production reuse grant','lifecycle':'candidate','projects':[{'project_id':req.project}]})
            if req.project not in {p.get('project_id') for p in a['metadata']['projects']}:
                a=lib.update(a['id'],{'projects':[*a['metadata']['projects'],{'project_id':req.project}]})
            if a['sha256']!=record[1]:err('反馈登记前视频内容发生变化，请重新核对。',409)
            result=submit_text(lib,a['id'],req.text,source='User feedback submitted in local Studio',scope='current',
                project_id=req.project,intervals=[{'start':req.start,'end':req.end,'text':req.text}],coordinates=coords)
            if req.rating is not None:lib.rate(a['id'],req.rating,note='Explicit user rating of actual Studio video')
            return {'saved':True,'feedback_id':result['feedback']['id'],'asset':a['id'],'memory':'current_video_only','coordinates':coords}
    @app.get('/api/settings')
    def settings():
        with database() as db:r=db.execute('SELECT body FROM settings WHERE id=1').fetchone()
        return {'roles':agents(),'local':json.loads(r[0]) if r else {'max_concurrency':1,'output_directory':'reports/studio','default_budget':0},
            'secrets':'Windows Credential Manager；网页不读取或保存密钥','model_management':'本轮模型绑定只读；使用原中文配置向导管理凭据/渠道','paid_enabled':False,
            'codex':'原执行器绑定与隔离不变','minimax':'配置状态只读；本轮TTS禁用'}
    @app.post('/api/settings')
    def save_settings(value:dict):
        if set(value)-{'max_concurrency','default_budget','output_directory'}:err('设置字段不允许',422)
        if value.get('max_concurrency',1)!=1 or value.get('default_budget',0)!=0 or value.get('output_directory','reports/studio')!='reports/studio':err('本轮只允许本地单任务、预算0和受控输出目录')
        with database() as db:
            prior=db.execute('SELECT body FROM settings WHERE id=1').fetchone();settings=json.loads(prior[0]) if prior else {}
            settings.update(value);db.execute('INSERT OR REPLACE INTO settings VALUES(1,?)',(json.dumps(settings),))
        return {'saved':True}
    from .f3 import install as install_f3
    install_f3(app,root,data,creative,database,library,cfg_for,validate_config,agents,plan,execute)
    from .segments import install as install_segments
    install_segments(app,root,database,library,cfg_for,validate_config,plan,execute)
    dist=root/'frontend/dist'
    if dist.is_dir():app.mount('/',StaticFiles(directory=dist,html=True),name='studio')
    return app
