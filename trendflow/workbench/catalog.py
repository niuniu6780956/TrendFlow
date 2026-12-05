"""Read existing local project evidence without importing or rewriting history."""
import json
import sqlite3
import time
from pathlib import Path
from .security import bounded_path,identity,redacted,MEDIA,TEXT


def read(p):return json.loads(Path(p).read_text(encoding='utf8'))


class Catalog:
    def __init__(self,root,db):self.root=Path(root);self.db=db;self.roots=[self.root/'reports',self.root/'output',self.root/'data/creative',self.root/'data/studio']
    def file_handle(self,path):
        p=bounded_path(path,self.roots)
        if p.suffix.lower() not in MEDIA|TEXT|{'.ttf','.otf','.woff2'}:raise ValueError('File type is not exposed')
        if any(part in ('logs','config','.git') for part in p.relative_to(self.root).parts) or p.name in ('auth.json','credentials.json'):raise ValueError('Private file denied')
        key=identity(p)
        self.db.execute('INSERT OR IGNORE INTO files VALUES(?,?)',(key,str(p)));self.db.commit()
        return '/api/files/'+key
    def projects(self):
        rows=[]
        for folder in ('reports/production','reports/collaboration/c12','reports/collaboration/c13'):
            base=self.root/folder
            if not base.exists():continue
            # Only known state files; no recursive arbitrary log ingestion.
            for p in base.rglob('status.local.json'):
                try:
                    bounded_path(p,self.roots);s=read(p)
                    if not isinstance(s,dict):continue
                    title=s.get('topic') or s.get('objective')
                    registry=p.parent/'registry/collaboration.sqlite3'
                    if not title and registry.is_file():
                        registry=bounded_path(registry,self.roots)
                        connection=sqlite3.connect(registry)
                        try:
                            first=connection.execute('SELECT body FROM productions LIMIT 1').fetchone()
                            if first:title=json.loads(first[0]).get('user_objective')
                        finally:connection.close()
                    rows.append({'id':identity(p.parent),'root':str(p.parent),'title':title or p.parent.name,
                        'status':s.get('status','unknown'),'kind':'chapter' if 'chapters' in s else 'production','state':s})
                except (ValueError,OSError,json.JSONDecodeError):continue
        known={r['root'] for r in rows}
        for folder,label in [('reports/collaboration/c12/host-preview','C.12 · Ada 初版'),('reports/collaboration/c13/v2_host-candidate','C.13 · Ada V2'),('reports/collaboration/c13/v3_host-candidate','C.13 · Ada V3')]:
            p=self.root/folder
            if str(p) not in known and (p/'out/final.mp4').is_file():rows.append({'id':identity(p),'root':str(p),'title':label,'status':'historical_candidate','kind':'historical','state':{}})
        for r in self.db.execute('SELECT id,body FROM projects ORDER BY rowid DESC'):
            body=json.loads(r[1]);root=body['config']['output_dir'];path=Path(root)/'status.local.json'
            s=read(bounded_path(path,self.roots)) if path.is_file() else {}
            registry=Path(root)/'registry/collaboration.sqlite3'
            if registry.is_file():
                registry=bounded_path(registry,self.roots)
                connection=sqlite3.connect(registry)
                try:
                    first=connection.execute('SELECT body FROM productions LIMIT 1').fetchone()
                    if first:s=json.loads(first[0]).get('chapter_engine',s)
                finally:connection.close()
            rows=[x for x in rows if x['root']!=root];rows.insert(0,{'id':r[0],'root':root,'title':body['config']['topic'],'status':s.get('status','planned'),'kind':'studio','state':s,'request':body})
        def modified(row):
            for p in (Path(row['root'])/'status.local.json',Path(row['root'])/'out/final.mp4'):
                if p.is_file():return p.stat().st_mtime
            return 0
        return sorted(rows,key=modified,reverse=True)
    def get(self,pid):
        row=next((r for r in self.projects() if r['id']==pid),None)
        if not row:raise ValueError('Unknown local project')
        return row
    def video(self,p,version,label):
        try:return {'version':version,'label':label,'url':self.file_handle(p),'bytes':Path(p).stat().st_size}
        except (ValueError,OSError):return None
    def summary(self,row,detail=False):
        s=row['state'];root=bounded_path(row['root'],self.roots,exists=False,directory=True);videos=[]
        for version in s.get('composition_versions',[]):
            v=self.video(version['video_path'],version['version'],'合成 v'+str(version['version']))
            if v:videos.append({**v,'duration':version.get('duration'),'qa_passed':version.get('qa',{}).get('passed'),'sha256':version.get('video_sha256')})
        if not videos:
            for p in ([root/'out/final.mp4'] if (root/'out/final.mp4').is_file() else []):
                v=self.video(p,1,'本地候选');
                if v:videos.append(v)
        if not videos and s.get('delivery',{}).get('video_path'):
            d=s['delivery'];v=self.video(d['video_path'],d.get('version',1),'最新候选')
            if v:videos.append(v)
        result={'id':row['id'],'title':row['title'],'status':row['status'],'kind':row['kind'],'videos':videos,
            'fixture':s.get('fixture',False),'duration':s.get('delivery',{}).get('duration'),'publication':s.get('publication','not_approved')}
        saved=self.db.execute('SELECT id,body FROM jobs WHERE project=? ORDER BY rowid DESC LIMIT 1',(row['id'],)).fetchone()
        job=json.loads(saved[1]) if saved else None
        if job and job['status'] in ('running','reserved'):
            import psutil
            try:
                process=psutil.Process(job['pid'])
                alive='trendflow.workbench.worker' in process.cmdline() and abs(process.create_time()-job['reserved_at'])<10
            except (psutil.Error,KeyError):alive=job['status']=='reserved' and time.time()-job['reserved_at']<30
            if not alive:
                job.update(status='interrupted',reason='后台本地进程已退出；未自动重试。请核对证据后手动恢复。')
                self.db.execute('UPDATE jobs SET body=? WHERE id=?',(json.dumps(job),saved[0]));self.db.commit()
            result['status']=job['status'] if job['status']=='interrupted' else row['status'] if row['status']!='planned' else 'running'
        result['job']=job
        if not detail:return result
        chapters=[]
        for cid,ch in s.get('chapters',{}).items() if isinstance(s.get('chapters'),dict) else []:
            w=bounded_path(ch.get('workspace',root),self.roots,directory=True);sources=[]
            for p in (w/'src').glob('*') if (w/'src').is_dir() else []:
                if p.is_file() and p.suffix in TEXT:
                    try:sources.append({'name':p.name,'url':self.file_handle(p)})
                    except ValueError:pass
            plan=read(bounded_path(w/'requirements/chapter-plan.json',self.roots)) if (w/'requirements/chapter-plan.json').is_file() else {}
            chapters.append({'id':cid,'version':ch.get('version'),'status':ch.get('status'),'duration':ch.get('duration'),'offset':ch.get('offset'),
                'scenes':redacted(plan.get('scenes',[])),'video':self.video(w/'out/final.mp4',ch.get('version',1),cid),'sources':sources,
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
                    a=json.loads(spec);b=json.loads(state);tasks.append(redacted({'role':a.get('role_id'),'task':a.get('task_id'),'status':b.get('status'),'reason':b.get('reason'),'input':a.get('required_artifacts',[]),'output':b.get('artifact_ids',[]),'elapsed':None,'usage':None}))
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
            'limitation':'本轮不支持安全中断正在编码的进程；暂停/取消不可执行。恢复仅运行本地导入工程，不重发付费请求。'})
        return result
