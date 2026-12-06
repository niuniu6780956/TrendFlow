"""Read existing local project evidence without importing or rewriting history."""
import json
import sqlite3
import time
from pathlib import Path
from .security import bounded_path,identity,redacted,MEDIA,TEXT


def read(p):return json.loads(Path(p).read_text(encoding='utf8'))


class Catalog:
    def __init__(self,root,db):
        from .security import storage_roots
        self.root=Path(root);self.db=db;self.roots=storage_roots(root)
    def file_handle(self,path,context=None):
        from .security import verified_stream
        from ..collaboration.store import digest
        p=bounded_path(path,self.roots)
        if p.suffix.lower() not in MEDIA|TEXT|{'.ttf','.otf','.woff2'}:raise ValueError('File type is not exposed')
        from .security import public_name
        public_name(p,next(r for r in [self.root,*self.roots] if p.is_relative_to(r)))
        stat=p.stat();stamp=json.dumps([stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns])
        prior=self.db.execute('SELECT sha256 FROM files WHERE path=? AND stamp=? AND sha256 IS NOT NULL LIMIT 1',(str(p),stamp)).fetchone()
        if prior:h=prior[0]
        else:
            with verified_stream(p,self.roots) as (_,h,_):pass
        key=digest([str(p),h,context])[:32]
        self.db.execute('INSERT OR IGNORE INTO files(id,path,sha256,stamp,context) VALUES(?,?,?,?,?)',(key,str(p),h,stamp,json.dumps(context)))
        self.db.commit()
        return '/api/files/'+key
    def projects(self,refresh=False):
        from .project_index import rows
        return rows(self,refresh)
    def get(self,pid):
        # Indexed lookup avoids directory traversal on project polling.
        from .project_index import record
        own=self.db.execute('SELECT body FROM projects WHERE id=?',(pid,)).fetchone()
        if own:
            try:
                value=json.loads(own[0]);return record(self,value['config']['output_dir'],pid,value['config']['topic'],'studio',value)
            except (ValueError,KeyError,TypeError):return {'id':pid,'root':str(self.root/'reports/studio'/pid),'title':'损坏的项目记录','kind':'studio','state':{},'status':'corrupt','error':'项目请求损坏'}
        self.db.execute('CREATE TABLE IF NOT EXISTS project_index(id TEXT PRIMARY KEY,path TEXT UNIQUE)')
        row=self.db.execute('SELECT path FROM project_index WHERE id=?',(pid,)).fetchone()
        if row:return record(self,Path(row[0]).parent,pid)
        found=next((r for r in self.projects() if r['id']==pid),None)
        if not found:raise ValueError('Unknown local project')
        return found
    def video(self,p,version,label,expected=None,workspace=None,duration=None):
        try:
            from .versions import snapshot
            original=self.db.execute("SELECT sha256 FROM files WHERE path=? AND context IS NOT NULL AND context!='null' LIMIT 1",(str(Path(p).resolve()),)).fetchone()
            base=self.file_handle(p);h=self.db.execute('SELECT sha256 FROM files WHERE id=?',(base.rsplit('/',1)[-1],)).fetchone()[0]
            if not expected and original and original[0]!=h:raise ValueError('Historical video changed; import an explicit new version')
            if expected and h!=expected:raise ValueError('Video version content changed')
            prior=self.db.execute("SELECT context FROM files WHERE path=? AND sha256=? AND context IS NOT NULL AND context!='null' ORDER BY rowid LIMIT 1",(str(Path(p).resolve()),h)).fetchone()
            context=json.loads(prior[0]) if prior else None
            if not context or context.get('kind')!='video_version':context=snapshot(workspace or Path(p).parent.parent,self.roots,version,duration)
            return {'version':version,'label':label,'url':self.file_handle(p,context),'bytes':Path(p).stat().st_size,'sha256':h,'duration':duration}
        except (ValueError,OSError,json.JSONDecodeError):return None
    def summary(self,row,detail=False):
        s=row['state'];root=bounded_path(row['root'],self.roots,exists=False,directory=True);videos=[]
        for version in s.get('composition_versions',[]):
            v=self.video(version['video_path'],version['version'],'合成 v'+str(version['version']),version.get('video_sha256'),version.get('workspace'),version.get('duration'))
            if v:videos.append({**v,'duration':version.get('duration'),'qa_passed':version.get('qa',{}).get('passed'),'sha256':version.get('video_sha256')})
        if not videos:
            for p in ([root/'out/final.mp4'] if (root/'out/final.mp4').is_file() else []):
                v=self.video(p,1,'本地候选');
                if v:videos.append(v)
        if not videos and s.get('delivery',{}).get('video_path'):
            d=s['delivery'];v=self.video(d['video_path'],d.get('version',1),'最新候选',d.get('video_sha256'),d.get('workspace'),d.get('duration'))
            if v:videos.append(v)
        result={'id':row['id'],'title':row['title'],'status':row['status'],'kind':row['kind'],'videos':videos,
            'fixture':s.get('fixture',False),'duration':s.get('delivery',{}).get('duration'),'publication':s.get('publication','not_approved')}
        saved=self.db.execute('SELECT id,body FROM jobs WHERE project=? ORDER BY rowid DESC LIMIT 1',(row['id'],)).fetchone()
        job=json.loads(saved[1]) if saved else None
        if job and job['status'] in __import__('trendflow.workbench.jobs',fromlist=['ACTIVE']).ACTIVE:
            from .jobs import recover
            job=recover(self.db,job)
            result['status']=job['status'] if job['status']!='running' else row['status'] if row['status']!='planned' else 'running'
        result['job']=job
        if not detail:return result
        if row['status']=='corrupt':return {**result,'chapters':[],'captions':[],'events':[],'tasks':[],'usage':{'cost':None},'qa':None,'obligations':[],'reason':row.get('error'),'controls':{'pause':False,'cancel':False,'resume':False,'revise':False}}
        chapters=[]
        for cid,ch in s.get('chapters',{}).items() if isinstance(s.get('chapters'),dict) else []:
            w=bounded_path(ch.get('workspace',root),self.roots,directory=True);sources=[]
            for p in (w/'src').glob('*') if (w/'src').is_dir() else []:
                if p.is_file() and p.suffix in TEXT:
                    try:sources.append({'name':p.name,'url':self.file_handle(p)})
                    except ValueError:pass
            plan=read(bounded_path(w/'requirements/chapter-plan.json',self.roots)) if (w/'requirements/chapter-plan.json').is_file() else {}
            chapters.append({'id':cid,'version':ch.get('version'),'status':ch.get('status'),'duration':ch.get('duration'),'offset':ch.get('offset'),
                'scenes':redacted(plan.get('scenes',[])),'video':self.video(w/'out/final.mp4',ch.get('version',1),cid,ch.get('files',{}).get('out/final.mp4'),w,ch.get('duration')),'sources':sources,
                'qa':ch.get('qa',{}),'matching':redacted(ch.get('matching',{})),'professional_review':ch.get('professional_review')})
        captions=[];delivery=s.get('delivery',{});w=bounded_path(delivery.get('workspace',root),self.roots,exists=False,directory=True)
        if (w/'narration/captions.json').is_file():captions=read(bounded_path(w/'narration/captions.json',self.roots)).get('captions',[])
        registry=root/'registry/collaboration.sqlite3';events=[];tasks=[];usage={'cost':None,'reported_input_tokens':0,'reported_output_tokens':0,'attempts':0,'unknown_usage_attempts':0}
        if registry.is_file():
            registry=bounded_path(registry,self.roots)
            connection=sqlite3.connect(registry)
            try:
                for seq,body in connection.execute('SELECT seq,body FROM events ORDER BY seq DESC LIMIT 150'):
                    b=json.loads(body);events.append({'id':seq,'summary':b.get('summary'),'kind':b.get('event_type'),'at':b.get('timestamp'),'role':b.get('role_id')})
                for spec,state in connection.execute('SELECT spec,state FROM tasks'):
                    a=json.loads(spec);b=json.loads(state);tasks.append(redacted({'role':a.get('role_id'),'task':a.get('task_id'),'status':b.get('status'),'dependencies':a.get('dependencies',[]),'reason':b.get('reason'),'input':a.get('required_artifacts',[]),'output':b.get('artifact_ids',[]),'elapsed':None,'usage':None}))
                for attempt, in connection.execute('SELECT body FROM attempts'):
                    a=json.loads(attempt);u=a.get('result',{}).get('usage') or {};usage['attempts']+=1
                    usage['reported_input_tokens']+=u.get('input_tokens') or 0;usage['reported_output_tokens']+=u.get('output_tokens') or 0
                    if u.get('input_tokens') is None or u.get('output_tokens') is None:usage['unknown_usage_attempts']+=1
                    for task in tasks:
                        if task['task']==a.get('task_id'):task.update(elapsed=a.get('result',{}).get('duration'),usage=redacted(u),evidence_source=a.get('result',{}).get('evidence_source'))
            finally:connection.close()
        result.update(chapters=chapters,captions=captions,events=list(reversed(events)),tasks=tasks,usage=usage,
            qa=delivery.get('qa'),obligations=s.get('release_obligations',[]),reason=redacted(s.get('reason')),
            job=job,controls={'pause':False,'cancel':False,'resume':row['kind']=='studio','revise':row['kind']=='studio',
            'limitation':'暂停等待合法操作边界；取消只停止登记的本地进程；远程在途费用可能未知，不自动重发。'})
        return result
