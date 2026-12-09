"""Human review ledger over the existing chapter engine; no model dispatcher.

All changes use a SQLite write lock and compare-and-swap revision. Approval is
an immutable dependency snapshot, never an alias for the latest render or AI QA.
"""
import json
import sqlite3
from contextlib import contextmanager, ExitStack
from pathlib import Path
from ..collaboration.store import digest, now
from ..collaboration.artifacts import file_hash

STATES = ('planned','queued','producing','technical_review','professional_review',
          'awaiting_user_review','revision_requested','revising','approved_frozen',
          'approval_stale','blocked','failed','cancelled')


class ReviewConflict(ValueError): pass


class SegmentStudio:
    def __init__(self, app, *, feedback_memory=None):
        self.app=app
        self.feedback_memory=feedback_memory
        self.path=app.root/'registry/segment-reviews.sqlite3'
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS segments(
                id TEXT PRIMARY KEY, revision INTEGER NOT NULL, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS segment_events(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT, at TEXT, body TEXT);
                CREATE TABLE IF NOT EXISTS segment_requests(
                request_key TEXT PRIMARY KEY, signature TEXT, result TEXT);''')
            for order,ch in enumerate(app.manifest.chapters if app.manifest else []):
                body={'id':ch.id,'name':ch.title,'order':order,'target_duration':ch.duration,
                      'state':'planned','history':[],'approval':None,'requirements':[],
                      'mapping':{'chapter':ch.id,'scenes':[s['id'] for s in ch.scenes]},
                      'usage':{'model_calls':0,'tts_calls':0,'media_uploads':0,'fee':'unknown'}}
                db.execute('INSERT OR IGNORE INTO segments VALUES(?,0,?)',(ch.id,json.dumps(body)))

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=20)
        try:
            db.execute('PRAGMA busy_timeout=20000');yield db;db.commit()
        except BaseException: db.rollback();raise
        finally: db.close()

    def brief(self):
        from .segment_contracts import GlobalProductionBrief
        c=getattr(self.app,'source_config',self.app.config)
        original=getattr(self.app,'source_manifest',self.app.manifest)
        return GlobalProductionBrief(topic=c.topic,target_duration=c.duration,pacing=c.requirements,
                visual=self.app.manifest.creative_brief.model_dump() if self.app.manifest else {},voice=c.voice_id,
                confirmed_preferences=self.app.memory.profile.resolve(project_id=self.app.pid,current=c.requirements) if self.app.memory and hasattr(self.app.memory,'profile') else [],
                narrative=[{'id':ch.id,'title':ch.title,'script_sha256':ch.files.get('script').sha256 if ch.files.get('script') else None}
                           for ch in original.chapters] if original else [],
                facts=[{'segment':ch.id,'source':'verified original import contracts','sha256':ch.files['script'].sha256}
                       for ch in original.chapters if 'script' in ch.files]).model_dump()

    def snapshot(self, sid):
        ch=next((c for c in self.app.manifest.chapters if c.id==sid),None)
        item=self.app.state()['chapters'].get(sid)
        if not ch or not item or item.get('status')!='completed':raise ValueError('片段尚无完整真实产物')
        if item['key']!=self.app.key(ch):raise ValueError('片段输入已变化')
        # Reuse original cache checks, including current material rights.
        if not self.app.cached(ch,item['key'],emit=False):raise ValueError('片段缓存失效')
        for ref in [*ch.files.values(),*ch.source_files.values()]:ref.verify()
        refs={k:v.sha256 for k,v in ch.files.items()}
        sources={k:v.sha256 for k,v in ch.source_files.items()}
        matches=item.get('matching',{}).get('matches',[])
        rights=[]
        for match in matches:
            selected=match.get('selected')
            if selected:
                if not self.app.memory:raise ValueError('素材授权库不可用')
                a,_=self.app.memory.file(selected['id'])
                if a['metadata']['rights']!='allowed' or a['metadata']['lifecycle']=='archived':raise ValueError('素材授权撤销')
                rights.append([a['id'],a['version'],a['sha256'],a['metadata']['rights'],a['metadata']['lifecycle']])
        return {'project':self.app.pid,'segment':sid,'version':item['version'],
                'video_sha256':item['files']['out/final.mp4'],'files':item['files'],
                'inputs':refs,'source_inputs':sources,'assets':rights,'key':item['key'],
                'brief_sha256':digest(self.brief()),'technical_passed':item['qa'].get('passed') is True,
                'professional_review':item.get('professional_review','pending')}

    def get(self,sid,db=None):
        if db is None:
            with self.db() as con:return self.get(sid,con)
        row=db.execute('SELECT revision,body FROM segments WHERE id=?',(sid,)).fetchone()
        if not row:raise ValueError('未知片段')
        return {**json.loads(row[1]),'revision':row[0]}

    def list(self):
        with self.db() as db:
            ids=[r[0] for r in db.execute('SELECT id FROM segments') if r[0] in {c.id for c in self.app.manifest.chapters}]
        result=[]
        for sid in ids:
            row=self.get(sid)
            try:
                snap=self.snapshot(sid)
                row['current']=snap
                if row['approval'] and row['approval']['signature']!=digest(snap):
                    self.stale(sid,'认可绑定的产物或依赖变化',expected_revision=row['revision']);row=self.get(sid);row['current']=snap
                elif row['approval'] and row.get('continuity_approval'):
                    contract=self.continuity(sid)
                    actual={x for x in (contract['previous'],contract['next']) if x}
                    if set(row['continuity_approval']['neighbours'])!=actual:
                        self.stale(sid,'直接相邻片段顺序变化',expected_revision=row['revision']);row=self.get(sid);row['current']=snap
                    for other,sha in row['continuity_approval']['neighbours'].items():
                        if self.snapshot(other)['video_sha256']!=sha:
                            self.stale(sid,'已确认的直接相邻衔接版本变化',expected_revision=row['revision']);row=self.get(sid);row['current']=snap;break
                elif row['state']=='planned':row['state']='awaiting_user_review'
            except (ValueError,OSError) as exc:
                if row['approval']:self.stale(sid,str(exc),expected_revision=row['revision']);row=self.get(sid)
                row['reason']=str(exc)
            result.append(row)
        return sorted(result,key=lambda x:x['order'])

    def stale(self,sid,reason,*,expected_revision=None):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');row=self.get(sid,db)
            if expected_revision is not None and row['revision']!=expected_revision:return
            if row['state']!='approval_stale':self.save(db,row,'approval_stale',{'reason':reason})

    def save(self,db,row,state,event):
        assert state in STATES
        rev=row.pop('revision');row['state']=state
        row['history'].append({'at':now(),'state':state,**event})
        changed=db.execute('UPDATE segments SET revision=revision+1,body=? WHERE id=? AND revision=?',
                           (json.dumps(row,ensure_ascii=False),row['id'],rev)).rowcount
        if changed!=1:raise ReviewConflict('片段已被其他操作更新，请刷新')
        db.execute('INSERT INTO segment_events(id,at,body) VALUES(?,?,?)',(row['id'],now(),json.dumps(event,ensure_ascii=False)))
        return {**row,'revision':rev+1}

    def review(self,sid,*,revision,action,signature,request_key,text='',start=None,end=None,isolated_test=False,project_scope_confirmed=False):
        from .segment_scope import SegmentScopes
        dependencies=(self.get(sid).get('continuity_approval') or {}).get('neighbours',{})
        with SegmentScopes(self.app.root).hold(sid,'review',app=self.app,dependencies=dependencies):
            from ..workbench.security import verified_stream
            item=self.app.state()['chapters'].get(sid)
            with ExitStack() as locks:
                # Unfreezing a stale/missing version must remain possible; it
                # grants no new content approval and cannot authorize rendering.
                if item and action!='unfreeze':
                    workspace=Path(item['workspace'])
                    for name,sha in item['files'].items():locks.enter_context(verified_stream(workspace/name,[workspace],sha))
                return self._review(sid,revision=revision,action=action,signature=signature,request_key=request_key,
                                    text=text,start=start,end=end,isolated_test=isolated_test,project_scope_confirmed=project_scope_confirmed)

    def _review(self,sid,*,revision,action,signature,request_key,text='',start=None,end=None,isolated_test=False,project_scope_confirmed=False):
        from ..gateway.security import nonsecret
        nonsecret(text)
        if action not in ('approve','reject','unfreeze'):raise ValueError('未知审核操作')
        if not 12<=len(request_key)<=100:raise ValueError('需要独立幂等键')
        fingerprint=digest({'sid':sid,'revision':revision,'action':action,'signature':signature,'request_key':request_key,
                            'text':text,'start':start,'end':end,'isolated_test':isolated_test,
                            **({'project_scope_confirmed':True} if project_scope_confirmed else {})})
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            previous=db.execute('SELECT signature,result FROM segment_requests WHERE request_key=?',(request_key,)).fetchone()
            if previous:
                if previous[0]!=fingerprint:raise ReviewConflict('幂等键范围变化')
                return json.loads(previous[1])
            row=self.get(sid,db)
            if row['revision']!=revision:raise ReviewConflict('审核版本变化，请刷新')
            try:snap=self.snapshot(sid)
            except (ValueError,OSError):
                if action!='unfreeze' or row['state']!='approval_stale' or not row['approval']:raise
                snap=row['approval']['snapshot']
            if signature!=digest(snap):raise ReviewConflict('视频或依赖变化，请重新审核')
            if action=='approve':
                if row['state']=='approved_frozen':raise ReviewConflict('已冻结，不重复认可')
                if not snap['technical_passed']:raise ValueError('原技术QA未通过')
                row['approval']={'signature':signature,'snapshot':snap,'at':now(),
                                 'actor':'isolated_test' if isolated_test else 'user','text':text,
                                 'review_evidence_signature':digest([row.get('professional_evidence'),row.get('continuity_approval')])}
                state='approved_frozen'
            elif action=='unfreeze':
                if row['state'] not in ('approved_frozen','approval_stale'):raise ValueError('当前片段未冻结')
                row['approval']=None;state='awaiting_user_review'
            else:
                if row['state']=='approved_frozen':raise ValueError('请先明确解冻')
                duration=next(c.duration for c in self.app.manifest.chapters if c.id==sid)
                if not text.strip() or start is None or end is None or not 0<=start<end<=duration:raise ValueError('退回需要有效片段区间及明确意见')
                row['approval']=None;state='revision_requested'
                row['revision_plan']={'reason':text,'range':[start,end],
                    'video_sha256':snap['video_sha256'],'version':snap['version'],
                    'affected_chapters':[sid],'preserve':['facts','script','voice','other_segments'],
                    'execution':'scoped existing visual patch required; natural language is not executable code',
                    'model_calls':0,'tts_calls':0,'fee':'unknown if later separately authorized',
                    'memory_status':'project feedback / experience candidate; not global preference'}
                # Reuse F.3's finite intent planner and original visual-patch
                # validator rather than inventing another natural-language executor.
                from ..workbench.dialogue import plan
                ch=next(c for c in self.app.manifest.chapters if c.id==sid)
                context={'version':snap['version'],'duration':ch.duration,
                         'files':{k:{'sha256':v} for k,v in snap['files'].items()},
                         'documents':{'src/data.js':{'chapters':[self.app.chapter_plan(ch)]}}}
                row['revision_plan']['creative_plan']=plan(text[:2000],context,start,end)
            if text and self.feedback_memory and action in ('approve','reject'):
                lib=self.feedback_memory
                item=self.app.state()['chapters'][sid]
                asset=lib.import_file(Path(item['workspace'])/'out/final.mp4',{
                    'kind':'visual','name':sid+' V'+str(snap['version']),
                    'source':'exact local segment '+snap['video_sha256'],'rights':'allowed',
                    'license_note':'Original project local media permissions only; not a redistribution grant',
                    'lifecycle':'candidate','description':'Human review source; not automatic reuse approval',
                    'projects':[{'project_id':self.app.pid,'chapter_id':sid,'version':snap['version'],'video_sha256':snap['video_sha256']}]})
                if asset['sha256']!=snap['video_sha256']:raise ValueError('反馈源视频发生变化')
                feedback=lib.feedback({'video_asset':asset['id'],'video_version':asset['version'],
                    'comments':text,'intervals':[{'start':start,'end':end,'text':text}] if action=='reject' else [],
                    'project_id':self.app.pid,'source':'Segment Studio '+action,
                    'origin':'test_fixture' if isolated_test else 'user_explicit'})
                experience=lib.feedback_experience(feedback['id'])
                row.setdefault('feedback',[]).append({'feedback_id':feedback['id'],'experience_id':experience['id'],
                    'status':'candidate','video_sha256':snap['video_sha256'],'scope':'project_only'})
                old_plan=row.get('revision_plan')
                if action=='approve' and old_plan and old_plan['video_sha256']!=snap['video_sha256']:
                    case={'project':self.app.pid,'segment':sid,'before_sha256':old_plan['video_sha256'],
                          'after_sha256':snap['video_sha256'],'reason':old_plan['reason'],'feedback_id':feedback['id'],
                          'status':'candidate','actor':'isolated_test' if isolated_test else 'user','user_confirmed':not isolated_test}
                    from ..gateway.config import atomic_json
                    note=self.app.root/'segment-experiences'/f'{digest(case)}.json';atomic_json(note,case)
                    memory=lib.import_file(note,{'kind':'experience','name':sid+' 返工后认可案例候选','source':'actual segment rework and explicit approval',
                        'rights':'allowed','license_note':'Local project feedback evidence; no automatic global preference','lifecycle':'candidate',
                        'description':old_plan['reason'],'projects':[{'project_id':self.app.pid,'video_sha256':snap['video_sha256']}]})
                    row['successful_rework']={**case,'experience_id':memory['id']}
            if text and project_scope_confirmed:
                row.setdefault('project_requirements',[]).append({'text':text,'source_video_sha256':snap['video_sha256'],
                    'actor':'isolated_test' if isolated_test else 'user','confirmed':not isolated_test,'scope':self.app.pid,'at':now()})
            result=self.save(db,row,state,{'action':action,'signature':signature,'text':text,'isolated_test':isolated_test})
            db.execute('INSERT INTO segment_requests VALUES(?,?,?)',(request_key,fingerprint,json.dumps(result)))
            return result

    def assert_mutable(self,sid):
        row=self.get(sid)
        if row['state'] in ('approved_frozen','approval_stale'):raise ValueError('片段已冻结或认可失效；必须先明确解冻')

    def continuity(self,sid):
        from .segment_contracts import ContinuityContract
        snap=self.snapshot(sid);chapters=self.app.manifest.chapters
        index=next(i for i,c in enumerate(chapters) if c.id==sid)
        item=self.app.state()['chapters'][sid];workspace=Path(item['workspace'])
        page=workspace/'qa/chapter-qa/page-review.json'
        frames=[]
        if page.is_file():
            raw=json.loads(page.read_text(encoding='utf8')).get('frames',[])
            for frame in ([raw[0],raw[-1]] if raw else []):
                p=workspace/frame['path']
                if not p.resolve().is_relative_to(workspace.resolve()):raise ValueError('衔接画面路径越界')
                frames.append({'time':frame['time'],'sha256':file_hash(p),'scope':'actual decoded sample, not semantic continuity approval'})
        return ContinuityContract(segment=sid,video_sha256=snap['video_sha256'],duration=chapters[index].duration,
            visual_brief_sha256=snap['brief_sha256'],frame_evidence=frames,
            previous=chapters[index-1].id if index else None,next=chapters[index+1].id if index+1<len(chapters) else None,
            light_and_palette=self.app.manifest.creative_brief.model_dump(),
            voice={'sha256':snap['inputs'].get('voice'),'timeline_sha256':snap['inputs'].get('timeline'),'logical_continuity':'unknown'},
            music={'source':'registered chapter audio/music-timeline.json','global_mix':'new engineering preview requires review'},
            subtitle={'sha256':snap['inputs'].get('captions'),'clock':'original measured local timestamps + declared offsets'}).model_dump()

    def phase(self,sid,state,reason=''):
        from .segment_queue import SegmentQueue
        SegmentQueue(self.app.root).update(sid,{'producing':'running','awaiting_user_review':'completed'}.get(state,state),reason)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE');row=self.get(sid,db)
            if row['state']=='approved_frozen':raise ValueError('冻结片段不可改写')
            return self.save(db,row,state,{'reason':reason})

    def edit_plan(self,sid,revision,*,name=None,requirements=None,order=None):
        with self.app.store.runner_lease(self.app.pid),self.db() as db:
            db.execute('BEGIN IMMEDIATE');row=self.get(sid,db)
            if row['revision']!=revision:raise ReviewConflict('片段计划已变化')
            if row['state']=='approved_frozen':raise ValueError('冻结片段请先解冻')
            if name is not None:
                if not name.strip() or len(name)>200:raise ValueError('片段名称无效')
                row['name']=name
            if requirements is not None:
                if len(requirements)>20 or any(not isinstance(x,str) or len(x)>1000 for x in requirements):raise ValueError('片段要求无效')
                row['requirements']=requirements
            if order is not None:
                raise ValueError('已导入正式语音的片段重排需要重新确认全局时间轴及连续性；当前不可静默重排')
            row['approval']=None
            return self.save(db,row,'planned',{'action':'edit_plan','note':'creative requirements are design input, not an executed patch'})

    def evidence(self,sid,revision,signature,*,reports=None,continuity_signature=None):
        from .segment_evidence import professional,PROFESSIONAL
        with self.app.store.runner_lease(self.app.pid),self.db() as db:
            db.execute('BEGIN IMMEDIATE');row=self.get(sid,db)
            if row['revision']!=revision:raise ReviewConflict('审核证据登记版本变化')
            snap=self.snapshot(sid)
            if digest(snap)!=signature:raise ReviewConflict('证据关联的视频或输入变化')
            if reports is not None:
                if set(reports)!=set(PROFESSIONAL):raise ValueError('需视觉、音画及观众体验三项原专业报告')
                for role,ref in reports.items():professional(ref,snap['video_sha256'],role)
                row['professional_evidence']={'signature':signature,'reports':reports}
            if continuity_signature is not None:
                current=self.continuity(sid)
                # Bind immediate neighbours only. A later edit of an unrelated
                # segment cannot invalidate all downstream approvals.
                neighbours={other:self.snapshot(other)['video_sha256'] for other in (current['previous'],current['next']) if other}
                expected=digest({'contract':current,'neighbours':neighbours})
                if continuity_signature!=expected:raise ReviewConflict('相邻衔接版本变化')
                row['continuity_approval']={'signature':expected,'neighbours':neighbours,'at':now(),'actor':'user'}
            if reports is None and continuity_signature is None:raise ValueError('没有提供审核或衔接证据')
            return self.save(db,row,'approval_stale' if row.get('approval') else row['state'],{'action':'register_review_evidence','signature':signature})

    def gate(self,*,engineering=False):
        blockers=[];segments=self.list()
        if (self.app.root/'segment-plans.sqlite3').is_file():
            from .segment_planning import EditableSegmentPlan
            plan=EditableSegmentPlan(self.app.root,self.app.config,getattr(self.app,'source_manifest',self.app.manifest)).read()
            if not plan['confirmed'] or not plan['executable'] or plan['active_version']!=plan['version']:blockers.append('最新分段计划尚未确认或正式输入未激活')
        for row in segments:
            snap=row.get('current');sid=row['id']
            if row['state']!='approved_frozen' or not snap or not row['approval'] or row['approval']['signature']!=digest(snap):
                blockers.append(sid+' 尚未认可当前精确版本');continue
            if not snap['technical_passed']:blockers.append(sid+' 技术QA未通过')
            if not engineering:
                if row['approval']['actor']!='user':blockers.append(sid+' 仅有隔离测试认可')
                try:
                    from .segment_evidence import professional,PROFESSIONAL
                    evidence=row.get('professional_evidence') or {}
                    if evidence.get('signature')!=digest(snap) or set(evidence.get('reports',{}))!=set(PROFESSIONAL):raise ValueError('missing')
                    for role,ref in evidence['reports'].items():professional(ref,snap['video_sha256'],role)
                except (ValueError,OSError,KeyError,__import__('jsonschema').ValidationError):blockers.append(sid+' 专业审片正式证据尚未登记或失效')
                try:
                    contract=self.continuity(sid)
                    neighbours={other:self.snapshot(other)['video_sha256'] for other in (contract['previous'],contract['next']) if other}
                    if (row.get('continuity_approval') or {}).get('signature')!=digest({'contract':contract,'neighbours':neighbours}):raise ValueError('unconfirmed')
                except (ValueError,OSError):blockers.append(sid+' 相邻片段语义及音画衔接尚未确认')
                if row['approval'].get('review_evidence_signature')!=digest([row.get('professional_evidence'),row.get('continuity_approval')]):
                    blockers.append(sid+' 认可后审核证据变化，请重新确认')
                if not self.app.manifest.fixture:
                    from .imports import review_coverage
                    ch=next(c for c in self.app.manifest.chapters if c.id==sid)
                    if not review_coverage(ch.files['review'],[ch.files[k].sha256 for k in ('script','narration','board')]):
                        blockers.append(sid+' 原内容审核闭包失效')
        if not segments:blockers.append('尚无正式片段计划')
        return {'allowed':not blockers,'blockers':blockers,'engineering':engineering,
                'publication':'blocked','signature':digest([{'snapshot':r.get('current'),'revision':r['revision'],
                    'approval':r.get('approval'),'professional':r.get('professional_evidence'),
                    'continuity':r.get('continuity_approval')} for r in segments])}
