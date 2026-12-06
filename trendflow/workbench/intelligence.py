"""Additive local Studio routes; no model execution endpoint in this development round."""
from ..creative_intelligence import CreativeIntelligence
from ..creative_intelligence import remote
from .security import redacted


def install(app,library,database,context,agents):
    @app.get('/api/intelligence')
    def overview():
        with library() as lib:
            b=CreativeIntelligence(lib)
            from ..creative_intelligence.strategy import rules
            return redacted({'references':b.list('reference'),'techniques':b.list('technique'),'plans':b.list('plan')[:10],'revisions':b.list('revision')[:10],'growth':b.growth(),
                'rules':rules(lib.profile.resolve(include_ai_candidates=True)),'remote_execution_enabled':False})
    @app.post('/api/intelligence/references')
    def reference(value:dict):
        with library() as lib:return redacted(CreativeIntelligence(lib).reference(value))
    @app.post('/api/intelligence/references/{rid}/analyze')
    def analyze(rid:str):
        with library() as lib:return redacted(CreativeIntelligence(lib).analyze(rid))
    @app.post('/api/intelligence/techniques')
    def technique(value:dict):
        with library() as lib:return redacted(CreativeIntelligence(lib).technique(value))
    @app.post('/api/intelligence/records/{rid}/confirm')
    def confirm(rid:str,value:dict):
        if set(value)-{'version','confirmed','source','status'}:raise ValueError('Explicit confirmation fields only')
        with library() as lib:return redacted(CreativeIntelligence(lib).confirm(rid,value['version'],confirmed=value['confirmed'],source=value['source'],status=value.get('status')))
    @app.post('/api/intelligence/records/{rid}/rollback')
    def rollback(rid:str,value:dict):
        if set(value)!={'version','expected'}:raise ValueError('Exact historical and current versions required')
        with library() as lib:return redacted(CreativeIntelligence(lib).rollback(rid,value['version'],value['expected']))
    @app.post('/api/intelligence/records/{rid}/edit')
    def edit(rid:str,value:dict):
        if set(value)!={'expected','patch'}:raise ValueError('Versioned edit required')
        with library() as lib:return redacted(CreativeIntelligence(lib).edit(rid,value['expected'],value['patch']))
    @app.post('/api/intelligence/comparisons')
    def compare(value:dict):
        if set(value)!={'before','after'}:raise ValueError('Two actual plans required')
        with library() as lib:return redacted(CreativeIntelligence(lib).compare(value['before'],value['after']))
    @app.post('/api/intelligence/plans')
    def plan(value:dict):
        with library() as lib:return redacted(CreativeIntelligence(lib).plan(value,capabilities=agents()))
    @app.get('/api/intelligence/records/{rid}/remote-preview')
    def model_preview(rid:str,kind:str='planning'):
        with library() as lib:return redacted(remote.preview(CreativeIntelligence(lib),kind,rid))
    @app.post('/api/intelligence/design-check')
    def design(value:dict):
        from ..creative_intelligence.strategy import check_design
        return check_design(value['layout'],value['width'],value['height'])
    @app.post('/api/projects/{pid}/intelligence')
    def project_plan(pid:str,value:dict):
        value=dict(value);url=value.pop('video_url');value['project_id']=pid
        with database() as db:
            project,snapshot,sha,_=context(db,pid,url)
            video_path=db.execute('SELECT path FROM files WHERE id=?',(url.rsplit('/',1)[-1],)).fetchone()[0]
            body=db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()
            settings=db.execute('SELECT body FROM settings WHERE id=1').fetchone()
        if body:
            import json
            from ..studio.config import ProductionConfig
            from .resources import inspect
            config=ProductionConfig.model_validate(json.loads(body[0])['config'])
            value['budget']=config.budgets.model_dump();value['width']=config.width;value['height']=config.height
            value['resources']=inspect(config,app.state.data_root,json.loads(settings[0]).get('temporary_root') if settings else None)
        if not value.get('brief'):
            value['brief']=(snapshot.get('documents',{}).get('src/data.js') or {}).get('brief',{})
            value['brief_confirmed']=False
        snapshot={**snapshot,'video_sha256':sha,'project_id':pid,'video_file':{'path':video_path,'sha256':sha}}
        with library() as lib:return redacted(CreativeIntelligence(lib).plan(value,snapshot=snapshot,project=project,capabilities=agents()))
    @app.post('/api/projects/{pid}/intelligence/issues')
    def issue(pid:str,value:dict):
        value=dict(value);url=value.pop('video_url')
        with database() as db:_,snapshot,sha,_=context(db,pid,url)
        with library() as lib:return redacted(CreativeIntelligence(lib).issue(value,{**snapshot,'video_sha256':sha,'project_id':pid}))
    @app.post('/api/projects/{pid}/intelligence/inspect-quality')
    def inspect_quality(pid:str,value:dict):
        if set(value)!={'video_url'}:raise ValueError('Actual frozen video required')
        with database() as db:_,snapshot,sha,_=context(db,pid,value['video_url'])
        with library() as lib:return redacted(CreativeIntelligence(lib).inspect_quality({**snapshot,'video_sha256':sha,'project_id':pid}))
    @app.post('/api/projects/{pid}/intelligence/revisions')
    def revision(pid:str,value:dict):
        if set(value)!={'video_url','issue_id','text'}:raise ValueError('Actual issue and version required')
        with database() as db:_,snapshot,sha,_=context(db,pid,value['video_url'])
        with library() as lib:return redacted(CreativeIntelligence(lib).revision(value['issue_id'],value['text'],{**snapshot,'video_sha256':sha,'project_id':pid}))
    @app.post('/api/projects/{pid}/intelligence/collect-revision')
    def collect(pid:str,value:dict):
        import json
        from pathlib import Path
        if set(value)!={'video_url','revision_id'}:raise ValueError('Actual new video and revision required')
        with database() as db:
            project,snap,sha,cat=context(db,pid,value['video_url'])
            job=project.get('job') or {}
            if job.get('status')!='completed' or job.get('operation')!='revise' or not project.get('videos') or project['videos'][-1]['sha256']!=sha:raise ValueError('Completed current local revision required')
            # Only the private owned worker request is used; no model-reported execution.
            from .security import bounded_path,verified_stream
            request_path=bounded_path(job['request_path'],[Path(app.state.data_root)/'jobs'])
            if request_path.name!='request.local.json':raise ValueError('Unexpected worker request file')
            with verified_stream(request_path,[Path(app.state.data_root)/'jobs']) as (stream,_,_):request=json.loads(stream.read().decode('utf8'))
            if request['pid']!=pid or request['job']!=job['id']:raise ValueError('Worker request identity changed')
        with library() as lib:
            brain=CreativeIntelligence(lib);revision=brain.get(value['revision_id']);proposal=revision.get('proposal',{})
            if proposal.get('patches')!={request['chapter']:request['patch']}:raise ValueError('Actual executed patch differs from revision plan')
            return redacted(brain.deposit_revision(revision['issue_id'],revision['id'],project_id=pid,video_sha256=sha,
                source_hashes={k:v['sha256'] for k,v in snap['files'].items() if k.startswith('src/')},qa_passed=project.get('qa',{}).get('passed') is True,
                chapter_cache=[{'chapter':c['id'],'version':c['version'],'video_sha256':c.get('video',{}).get('sha256')} for c in project.get('chapters',[]) if c['id']!=request['chapter']]))
