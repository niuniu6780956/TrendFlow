"""Additive Studio application endpoints; no alternate production engine."""
import json
import sqlite3
from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException
from .security import bounded_path,redacted
from ..collaboration.store import digest,now


def install(app,root,data,creative,database,library,config_for,validate_config,agents,local_plan,launch):
    from . import authorization
    with database() as db:
        authorization.install(db)
        db.executescript('''CREATE TABLE IF NOT EXISTS creative_dialogue(id TEXT PRIMARY KEY,project TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS web_events(seq INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT,body TEXT);''')
    def event(db,pid,kind,summary,**more):
        db.execute('INSERT INTO web_events(project,body) VALUES(?,?)',(pid,json.dumps({'event_type':kind,'summary':summary,'timestamp':now(),'source':'host',**more},ensure_ascii=False)))
    def context(db,pid,url):
        from .catalog import Catalog
        from .versions import validate
        cat=Catalog(root,db);project=cat.summary(cat.get(pid),True)
        owned={v['url']:v for v in project['videos']}
        for c in project['chapters']:
            if c['video']:owned[c['video']['url']]=c['video']
        if url not in owned:raise ValueError('Video is not owned by selected project/version')
        fid=url.rsplit('/',1)[-1];row=db.execute('SELECT path,sha256,context FROM files WHERE id=?',(fid,)).fetchone()
        value=json.loads(row[2]);validate(value,cat.roots)
        from .security import verified_stream
        with verified_stream(row[0],cat.roots,row[1]):pass
        if not value.get('duration'):
            from ..agents.context_builder import inspect_media
            value['duration']=inspect_media(Path(row[0]),'video')['duration']
        return project,value,row[1],cat
    def formal(body,pid):
        config=validate_config(body['config'],pid)
        options={k:v for k,v in body.items() if k!='config'}
        with database() as db:
            row=db.execute('SELECT body FROM settings WHERE id=1').fetchone()
            temporary=json.loads(row[0]).get('temporary_root') if row else None
        return authorization.preview(config,root,creative,options,agents(),temporary)
    app.state.formal_plan=formal
    @app.get('/api/projects/{pid}/production-plan')
    def production_plan(pid:str):
        with database() as db:body=config_for(pid,db)
        return formal(body,pid)
    @app.post('/api/projects/{pid}/prepared-content/confirm')
    def confirm_prepared(pid:str,value:dict):
        if set(value)!={'signature','confirmed'} or value['confirmed'] is not True:raise ValueError('Explicit external manuscript confirmation required; no billing authorization')
        with database() as db:body=config_for(pid,db)
        config=validate_config(body['config'],pid)
        if not config.prepared_content_manifest:raise ValueError('No prepared research/manuscript package')
        from ..studio.prepared import confirm
        from ..agents import AgentRegistry
        result=confirm(config.prepared_content_manifest,AgentRegistry(),root=root,signature=value['signature'],source='Studio用户明确确认该版本外部研究资料与双稿；未授权收费调用')
        with database() as db:event(db,pid,'external_content_confirmed','已确认外部资料与双稿；尚未授权或调用模型/TTS。',signature=result['signature'])
        return {'confirmed':True,'signature':result['signature'],'billable_authorization':False,'model_calls':0,'tts_calls':0}
    @app.post('/api/projects/{pid}/authorize')
    def authorize(pid:str,value:dict):
        if set(value)!={'signature','scope','idempotency_key'}:raise ValueError('Explicit production scope required')
        if not isinstance(value['scope'],dict) or not isinstance(value['idempotency_key'],str):raise ValueError('Invalid authorization schema')
        with database() as db:body=config_for(pid,db)
        plan=formal(body,pid)
        if value['signature']!=plan['signature']:raise ValueError('Production plan changed before authorization')
        # Unavailable capabilities are displayed and may be previewed, never probed.
        with database() as db:
            db.execute('BEGIN IMMEDIATE');result=authorization.confirm(db,pid,plan,value['scope'],key=value['idempotency_key'])
            event(db,pid,'production_scope_confirmed','已保存本次有界生产授权；尚未调用模型。',authorization=result['id'])
        return {'id':result['id'],'signature':plan['signature'],'scope':result['scope'],'status':result['status'],'blocked':plan['blocked'],'model_calls':0}
    @app.get('/api/projects/{pid}/authorizations')
    def authorizations(pid:str):
        with database() as db:
            config_for(pid,db)
            return [redacted(json.loads(r[0])) for r in db.execute('SELECT body FROM production_authorizations WHERE project=? ORDER BY rowid',(pid,))]
    @app.post('/api/projects/{pid}/control')
    def control(pid:str,value:dict):
        from .jobs import load,recover
        from .control import request
        if set(value)!={'job','action'}:raise ValueError('Exact job identity required')
        if not isinstance(value['job'],str) or not isinstance(value['action'],str):raise ValueError('Invalid control schema')
        with database() as db:
            job=load(db,value['job'])
            if not job or job['project']!=pid:raise ValueError('Wrong job/project')
            job=recover(db,job);job=request(db,job['id'],value['action'])
            event(db,pid,'control_requested',{'pause':'已请求暂停后续调度，等待合法操作边界。','resume':'已请求恢复原Worker调度，不重发已登记请求。','cancel':'已请求取消；在途模型可能仍计费，须等实际结果。'}[value['action']],job=job['id'])
        return job
    @app.get('/api/projects/{pid}/timeline')
    def timeline(pid:str,video:str):
        from .timeline import build
        with database() as db:
            project,snapshot,sha,cat=context(db,pid,video);result=build(snapshot,cat.roots)
            result.update(sha256=sha,video_url=video)
            for raw, in db.execute('SELECT body FROM creative_dialogue WHERE project=?',(pid,)):
                b=json.loads(raw)
                if b.get('video_sha256')==sha:result['tracks'][-1]['items'].append({'start':b['plan']['interval']['start'],'end':b['plan']['interval']['end'],'label':b['text'],'id':b['id']})
        return result
    @app.get('/api/projects/{pid}/dialogue')
    def dialogue(pid:str):
        with database() as db:
            from .catalog import Catalog
            Catalog(root,db).get(pid)
            return [json.loads(r[0]) for r in db.execute('SELECT body FROM creative_dialogue WHERE project=? ORDER BY rowid DESC LIMIT 100',(pid,))][::-1]
    @app.post('/api/projects/{pid}/dialogue')
    def message(pid:str,value:dict):
        allowed={'text','video_url','start','end','parameters','scope','idempotency_key'}
        if set(value)-allowed or not isinstance(value.get('text'),str):raise ValueError('Invalid dialogue request')
        if not 1<=len(value['text'].strip())<=2000:raise ValueError('Creative request must be 1–2000 characters')
        if value.get('parameters') is not None and not isinstance(value['parameters'],dict):raise ValueError('Visual parameters must be a bounded object')
        if value.get('video_url'):
            import math
            if not isinstance(value['video_url'],str) or any(type(value.get(k)) not in (int,float) or not math.isfinite(value[k]) for k in ('start','end')):raise ValueError('Actual media URL and finite interval required')
        if value.get('idempotency_key') is not None and (not isinstance(value['idempotency_key'],str) or not 12<=len(value['idempotency_key'])<=100):raise ValueError('Invalid persistent dialogue key')
        key=value.get('idempotency_key') or uuid4().hex;mid=digest([pid,key])[:32]
        with database() as db:
            prior=db.execute('SELECT body FROM creative_dialogue WHERE id=?',(mid,)).fetchone()
            if prior:
                old=json.loads(prior[0])
                if old['request']!=value:raise ValueError('Dialogue key scope changed')
                return old
            from .dialogue import plan
            if not value.get('video_url'):
                body=config_for(pid,db);request_plan={'state':'needs_input_confirmation','kind':'creation','text':value['text'],
                    'explanation':'已记录当前项目创作要求；请核对生产计划、证据和独立授权，尚未执行。','requires_model':True,'patches':{}}
                sha=None
            else:
                actual_project,snapshot,sha,actual_catalog=context(db,pid,value['video_url'])
                request_plan=plan(value['text'],snapshot,value.get('start',0),value.get('end',1),parameters=value.get('parameters'),scope=value.get('scope','current'))
                request_plan['context_snapshot']={'video_sha256':sha,'source_hashes':{k:v['sha256'] for k,v in snapshot.get('files',{}).items()},'active_tasks':[{'task':t['task'],'status':t['status']} for t in actual_project.get('tasks',[])]}
                with library() as lib:
                    request_plan['related_assets']=[{'id':a['id'],'version':a['version'],'sha256':a['sha256'],'name':a['metadata']['name'],'reason':'本地关键词/标签匹配；授权及认可须另核对','rights':a['metadata']['rights'],'user_confirmed':a['metadata']['user_confirmed']} for a in lib.search(value['text'],mode='keyword',production=False,limit=3,project_id=pid)]
                    request_plan['preference_sources']=[{'id':p.get('id'),'source':p.get('source'),'scope':p.get('scope')} for p in lib.profile.resolve(project_id=pid)[:5]]
                request_plan['signature']=digest({k:v for k,v in request_plan.items() if k!='signature'})
            result={'id':mid,'request':value,'project':pid,'text':value['text'],'plan':request_plan,'video_sha256':sha,'created_at':now(),
                'speaker':'创作助手（本地规划）','status':'planned','model_calls':0,'version_source':'actual_frozen_video' if sha else 'current_project_request'}
            db.execute('INSERT INTO creative_dialogue VALUES(?,?,?)',(mid,pid,json.dumps(result,ensure_ascii=False)))
            event(db,pid,'creative_plan','已生成待确认的修改计划；未修改视频。',message=mid)
        return result
    @app.post('/api/projects/{pid}/dialogue/{mid}/execute')
    def execute_edit(pid:str,mid:str,value:dict):
        from .api import Launch
        if set(value)!={'signature','idempotency_key'}:raise ValueError('Explicit edit confirmation required')
        with database() as db:
            body=config_for(pid,db);row=db.execute('SELECT body FROM creative_dialogue WHERE id=? AND project=?',(mid,pid)).fetchone()
            if not row:raise ValueError('Unknown project edit')
            record=json.loads(row[0]);p=record['plan']
            if value['signature']!=p.get('signature') or p.get('requires_model'):raise ValueError('Edit requires clarification or separate model/content authorization')
            project,_,sha,_=context(db,pid,record['request']['video_url'])
            if sha!=record['video_sha256']:raise ValueError('Selected video changed')
            if not project['videos'] or project['videos'][-1]['sha256']!=sha:raise ValueError('历史版本不能直接改写当前生产；请明确导入为独立分支，保留其真实依赖')
            if len(p['patches'])!=1:raise ValueError('请逐章确认局部修改，本次选择跨多个章节')
            ch,patch=next(iter(p['patches'].items()));preview=local_plan(body,pid)
        result=launch(pid,Launch(preview_signature=preview['signature'],idempotency_key=value['idempotency_key'],operation='revise',chapter=ch,patch=patch))
        with database() as db:
            record.update(status='execution_registered',job=result['id']);db.execute('UPDATE creative_dialogue SET body=? WHERE id=?',(json.dumps(record,ensure_ascii=False),mid))
        return result
    @app.post('/api/projects/{pid}/active-version')
    def active_version(pid:str,value:dict):
        if set(value)!={'video_url'}:raise ValueError('Actual version capability required')
        with database() as db:
            body=config_for(pid,db);_,snap,sha,_=context(db,pid,value['video_url']);body['active_version']=value['video_url']
            db.execute('UPDATE projects SET body=? WHERE id=?',(json.dumps(body,ensure_ascii=False),pid));event(db,pid,'active_version_selected','已切换默认查看版本，未删除或覆盖历史产物。',sha256=sha)
        return {'saved':True,'video_url':value['video_url'],'sha256':sha,'version':snap['version']}
    @app.post('/api/projects/{pid}/dialogue/{mid}/preference')
    def preference(pid:str,mid:str,value:dict):
        if set(value)!={'scope','confirmed'} or value['scope'] not in ('project','global') or type(value['confirmed']) is not bool:raise ValueError('Explicit preference scope/confirmation required')
        with database() as db:
            row=db.execute('SELECT body FROM creative_dialogue WHERE id=? AND project=?',(mid,pid)).fetchone()
            if not row:raise ValueError('Unknown dialogue evidence')
            record=json.loads(row[0]);request=record['request']
            if not request.get('video_url'):raise ValueError('Preference must reference an actual video')
            _,snapshot,sha,_=context(db,pid,request['video_url'])
            if sha!=record['video_sha256']:raise ValueError('Feedback evidence changed')
        with library() as lib:
            result=lib.profile.add({'key':'studio-dialogue.'+mid,'text':record['text'],'scope':pid if value['scope']=='project' else '*',
                'origin':('user_project' if value['scope']=='project' else 'user_explicit') if value['confirmed'] else 'ai_inferred',
                'source':'Studio dialogue '+mid+'; video sha256 '+sha+'; interval '+json.dumps(record['plan'].get('interval'))+'; source snapshot '+digest(snapshot),
                'status':'active' if value['confirmed'] else 'candidate','confidence':1 if value['confirmed'] else .4})
        return result
    @app.get('/api/resources')
    def resources():
        from .resources import inspect
        from ..studio.config import ProductionConfig
        with database() as db:
            row=db.execute('SELECT body FROM settings WHERE id=1').fetchone();settings=json.loads(row[0]) if row else {}
        return inspect(ProductionConfig(topic='本机资源',output_dir=settings.get('workspace_root',str(root/'reports/studio'))),data,settings.get('temporary_root'))
    @app.post('/api/resources/temporary')
    def temporary(value:dict):
        if set(value)!={'path'}:raise ValueError('Dedicated temporary path required')
        p=Path(value['path']).absolute();allowed=[data/'temporary']
        if __import__('os').name=='nt':allowed.append(Path('D:/TrendFlowTemporary'))
        p=bounded_path(p,allowed,exists=False,directory=True)
        p.mkdir(parents=True,exist_ok=True)
        marker=p/'.trendflow-owned-temp'
        if any(p.iterdir()) and not marker.is_file():raise ValueError('Temporary folder is not empty/application-owned')
        marker.write_text('TrendFlow temporary only; never user asset storage',encoding='utf8')
        with database() as db:
            row=db.execute('SELECT body FROM settings WHERE id=1').fetchone();settings=json.loads(row[0]) if row else {}
            settings['temporary_root']=str(p);db.execute('INSERT OR REPLACE INTO settings VALUES(1,?)',(json.dumps(settings),))
        return {'saved':True,'path':str(p),'moved_files':0,'deleted_files':0}
    @app.post('/api/resources/workspace')
    def workspace(value:dict):
        if set(value)!={'path'}:raise ValueError('Explicit new-project directory required')
        p=Path(value['path']).absolute()
        allowed=[root/'reports/studio']
        if __import__('os').name=='nt':allowed.append(Path('D:/TrendFlowWorkspace'))
        p=bounded_path(p,allowed,exists=False,directory=True)
        managed=Path('D:/TrendFlowWorkspace') if p.is_relative_to(Path('D:/TrendFlowWorkspace')) else root/'reports/studio'
        managed.mkdir(parents=True,exist_ok=True)
        marker=managed/'.trendflow-owned-workspace'
        if managed!=root/'reports/studio' and any(managed.iterdir()) and not marker.is_file():raise ValueError('Dedicated workspace root must be empty/application-owned')
        marker.write_text('TrendFlow new projects only; existing user storage not moved',encoding='utf8');p.mkdir(parents=True,exist_ok=True)
        with database() as db:
            row=db.execute('SELECT body FROM settings WHERE id=1').fetchone();settings=json.loads(row[0]) if row else {}
            settings['workspace_root']=str(p);db.execute('INSERT OR REPLACE INTO settings VALUES(1,?)',(json.dumps(settings),))
        return {'saved':True,'new_projects_only':True,'path':str(p),'moved_files':0,'deleted_files':0}
    from .assistant import install as install_assistant
    install_assistant(app,database,context,event)

    from .intelligence import install as install_intelligence
    install_intelligence(app,library,database,context,agents)
