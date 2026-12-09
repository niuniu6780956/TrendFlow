"""Versioned semantic planning, independent of immutable media and paid permits."""
import copy
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4
from ..collaboration.store import digest,now
from ..gateway.security import nonsecret


class PlanConflict(ValueError): pass


class EditableSegmentPlan:
    def __init__(self,root,config,manifest=None):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.path=self.root/'segment-plans.sqlite3';self.config=config;self.manifest=manifest
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS plan_versions(version INTEGER PRIMARY KEY,body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS plan_requests(request_key TEXT PRIMARY KEY,signature TEXT,result TEXT);
                CREATE TABLE IF NOT EXISTS plan_head(id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER,active INTEGER);''')
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM plan_head').fetchone():
                rows=[{'id':c.id,'name':c.title,'target_duration':c.duration,'requirements':[],
                       'priority':0,'review_priority':'high' if i==0 else 'normal','binding':[c.id],
                       'semantic_content':'','timing_source':'declared_target'} for i,c in enumerate(manifest.chapters)] if manifest else []
                body={'version':1,'topic':config.topic,'target_duration':config.duration,'segments':rows,
                      'confirmed':False,'source':'existing_semantic_import' if manifest else 'local_deterministic_draft',
                      'at':now(),'changes':[],'timing_note':'策划目标，不是实测旁白或字幕边界','paid_calls':0}
                self.write(db,body);db.execute('INSERT INTO plan_head VALUES(1,1,NULL)')

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=20)
        try:db.execute('PRAGMA busy_timeout=20000');yield db;db.commit()
        except BaseException:db.rollback();raise
        finally:db.close()

    def write(self,db,body):
        nonsecret(body);db.execute('INSERT INTO plan_versions VALUES(?,?)',(body['version'],json.dumps(body,ensure_ascii=False)))

    def read(self,*,active=False):
        with self.db() as db:
            head=db.execute('SELECT version,active FROM plan_head').fetchone();version=head[1] if active else head[0]
            if version is None:return None
            body=json.loads(db.execute('SELECT body FROM plan_versions WHERE version=?',(version,)).fetchone()[0])
        frozen=self.frozen()
        return {**body,'segments':[{**s,'frozen':s['id'] in frozen} for s in body['segments']],
                'signature':digest(body),'active_version':head[1],**self.impact(body)}

    def frozen(self):
        p=self.root/'registry/segment-reviews.sqlite3'
        if not p.is_file():return set()
        con=sqlite3.connect(p)
        try:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE name='segments'").fetchone():return set()
            return {r[0] for r in con.execute('SELECT id,body FROM segments') if json.loads(r[1])['state'] in ('approved_frozen','approval_stale')}
        finally:con.close()

    def impact(self,body):
        available={c.id:c for c in self.manifest.chapters} if self.manifest else {}
        blocked=[];affected=[]
        for s in body['segments']:
            refs=s.get('binding',[])
            valid=len(refs)==1 and refs[0] in available and s['id']==refs[0] and not s.get('semantic_content') and abs(s['target_duration']-available[refs[0]].duration)<.0001
            if s.get('formal_input'):valid=abs(s['target_duration']-s['formal_input']['duration'])<.0001
            if not valid:
                blocked.append(s['id']+' 需要新的正式双稿、分镜、语音边界和审核绑定；未切割既有媒体')
                affected.append({'segment':s['id'],'bindings':refs,'requires':['content','voice_timeline','storyboard','review'],'history_preserved':True})
        if not body['segments']:blocked.append('尚无语义片段；请导入正式文稿或建立策划片段')
        return {'blocked':blocked,'affected':affected,'executable':bool(body['segments']) and not blocked,
                'actual_media_edited':False,'frozen_segments':sorted(self.frozen())}

    def mutate(self,**value):
        from .segment_scope import SegmentScopes
        scope='@plan-activate' if value.get('action')=='confirm' else '@plan-edit'
        dependencies=[value['segment']] if value.get('segment') else value.get('segments') or []
        with SegmentScopes(self.root).hold(scope,'plan',dependencies=dependencies):return self._mutate(**value)

    def _mutate(self,*,version,request_key,action,segment=None,patch=None,segments=None,at=None,formal_input=None):
        payload={'version':version,'action':action,'segment':segment,'patch':patch,'segments':segments,'at':at,'formal_input':formal_input};sig=digest(payload)
        if not isinstance(request_key,str) or not 12<=len(request_key)<=100:raise ValueError('独立幂等键无效')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            prev=db.execute('SELECT signature,result FROM plan_requests WHERE request_key=?',(request_key,)).fetchone()
            if prev:
                if prev[0]!=sig:raise PlanConflict('同一计划请求键的范围变化')
                return json.loads(prev[1])
            head=db.execute('SELECT version FROM plan_head').fetchone()[0]
            if version!=head:raise PlanConflict('计划版本已变化，请刷新')
            old=json.loads(db.execute('SELECT body FROM plan_versions WHERE version=?',(head,)).fetchone()[0]);body=copy.deepcopy(old)
            if action=='confirm' and (self.root/'registry/collaboration.sqlite3').is_file():
                from ..collaboration import CollaborationStore
                import psutil
                store=CollaborationStore(self.root/'registry')
                try:
                    for row in store.db.execute('SELECT owner,created FROM leases'):
                        try:alive=abs(psutil.Process(row[0]).create_time()-row[1])<.1
                        except psutil.Error:alive=False
                        if alive:raise ValueError('正在制作，先保存计划草稿；执行安全边界后再确认新版本')
                finally:store.close()
            rows=body['segments'];by_id={s['id']:s for s in rows};frozen=self.frozen()
            target=by_id.get(segment)
            def mutable(ids):
                if frozen.intersection(ids):raise ValueError('冻结片段必须先明确解冻；历史计划和产物保留')
            def new_id():
                used={s['id'] for raw, in db.execute('SELECT body FROM plan_versions') for s in json.loads(raw)['segments']}
                value=next(('ch'+str(i).zfill(3) for i in range(1,1000) if 'ch'+str(i).zfill(3) not in used),None)
                if value is None:raise ValueError('本项目已用完原章节ID空间；请建立独立项目，不复用历史身份')
                return value
            if action=='add':
                if len(rows)>=200:raise ValueError('最多200个片段')
                rows.append({'id':new_id(),'name':'新片段','target_duration':15.,'requirements':[],
                             'priority':0,'review_priority':'normal','binding':[],'semantic_content':'','timing_source':'declared_target',**(patch or {})})
            elif action=='edit':
                if not target:raise ValueError('未知片段')
                mutable([segment]);target.update(patch or {})
            elif action=='delete':
                if not target:raise ValueError('未知片段')
                mutable([segment]);rows.remove(target)
            elif action=='reorder':
                if not segments or len(segments)!=len(by_id) or set(segments)!=set(by_id):raise ValueError('重排必须包含全部片段且不重复')
                rows[:]=[by_id[s] for s in segments]
            elif action=='split':
                if not target or type(at) not in (int,float) or not 0<at<target['target_duration']:raise ValueError('拆分策划时间无效')
                mutable([segment]);right=copy.deepcopy(target);right['id']=new_id();right['name']+=' · 后段'
                right['target_duration']=target['target_duration']-at;target['target_duration']=at
                for item in (target,right):item['requires_rebinding']=True
                rows.insert(rows.index(target)+1,right)
            elif action=='merge':
                if not segments or len(set(segments))!=len(segments) or len(segments)<2 or any(s not in by_id for s in segments):raise ValueError('合并至少两个有效片段')
                mutable(segments);chosen=[s for s in rows if s['id'] in segments]
                merged=copy.deepcopy(chosen[0]);merged['name']=' / '.join(s['name'] for s in chosen)
                merged['target_duration']=sum(s['target_duration'] for s in chosen)
                if merged['target_duration']>60:raise ValueError('合并后超过现有60秒章节上限')
                merged['binding']=list(dict.fromkeys(r for s in chosen for r in s['binding']));merged['requires_rebinding']=True
                index=rows.index(chosen[0]);rows[:]=[s for s in rows if s['id'] not in segments];rows.insert(index,merged)
            elif action=='bind':
                if not target or not formal_input:raise ValueError('需要实际片段及完整正式输入')
                mutable([segment])
                from .chapters import ChapterInput
                from .imports import document,review_coverage,validate_voice
                ch=ChapterInput.model_validate(formal_input)
                if ch.id!=segment or abs(ch.duration-target['target_duration'])>.0001:raise ValueError('正式输入身份或目标时间不匹配')
                required={'script','narration','board','review','voice','timeline','captions','voice_receipt'}
                if not required<=set(ch.files):raise ValueError('正式绑定缺少双稿、分镜、审核、语音或收据')
                for ref in [*ch.files.values(),*ch.source_files.values()]:ref.verify()
                script=document(ch.files['script']);narration=document(ch.files['narration']);document(ch.files['board'])
                if '\n'.join(s['text'] for s in script['segments']).strip()!=narration.strip():raise ValueError('正式双稿不一致')
                if not review_coverage(ch.files['review'],[ch.files[k].sha256 for k in ('script','narration','board')]):raise ValueError('新正式内容审核闭包未通过')
                duration=validate_voice(ch.files['voice'],ch.files['timeline'],ch.files['captions'],narration)
                if duration>ch.duration-1.5 or document(ch.files['voice_receipt'])['audio_sha256']!=ch.files['voice'].sha256:raise ValueError('语音收据、实际时长或字幕边界无效')
                target.update(formal_input=ch.model_dump(),binding=[segment],requires_rebinding=False)
            elif action!='confirm':raise ValueError('未知计划操作')
            if action=='confirm':
                active=db.execute('SELECT active FROM plan_head').fetchone()[0]
                prior=json.loads(db.execute('SELECT body FROM plan_versions WHERE version=?',(active or 1,)).fetchone()[0])
                baseline={s['id']:s for s in prior['segments']}
                for sid in frozen:
                    if sid not in by_id or sid not in baseline or by_id[sid]!=baseline[sid]:raise ValueError('草稿变更影响已冻结片段；先明确解冻，不能覆盖冻结版本')
            allowed={'name','target_duration','requirements','priority','review_priority','semantic_content'}
            if patch and set(patch)-allowed:raise ValueError('不允许通过计划修改正式文件、身份或授权')
            for s in rows:
                if not isinstance(s['name'],str) or not 1<=len(s['name'])<=200:raise ValueError('片段名称无效')
                if type(s['target_duration']) not in (int,float) or not 0<s['target_duration']<=60:raise ValueError('策划时长应在0至60秒内')
                if type(s['priority']) is not int or not 0<=s['priority']<=100:raise ValueError('制作优先级应为0至100')
                if s['review_priority'] not in ('normal','high'):raise ValueError('审核优先级无效')
                if not isinstance(s['requirements'],list) or len(s['requirements'])>20 or any(not isinstance(v,str) or len(v)>1000 for v in s['requirements']):raise ValueError('创作要求无效')
                if not isinstance(s.get('semantic_content',''),str) or len(s.get('semantic_content',''))>20000:raise ValueError('语义策划文本超过本地范围')
            body.update(version=head+1,confirmed=action=='confirm',at=now(),segments=rows,
                        changes=[*body['changes'],{'action':action,'segment':segment,'at':now()}])
            activate=action=='confirm' and self.impact(body)['executable']
            self.write(db,body);db.execute('UPDATE plan_head SET version=?,active=CASE WHEN ? THEN ? ELSE active END WHERE id=1',(head+1,activate,head+1))
            result={**body,'signature':digest(body),**self.impact(body)}
            db.execute('INSERT INTO plan_requests VALUES(?,?,?)',(request_key,sig,json.dumps(result,ensure_ascii=False)))
        return result


def active_plan(root,config,manifest):
    path=Path(root)/'segment-plans.sqlite3'
    return EditableSegmentPlan(root,config,manifest).read(active=True) if path.is_file() else None


def apply_plan(root,config,manifest):
    plan=active_plan(root,config,manifest)
    if not plan:return config,manifest
    if not plan['executable']:raise ValueError('确认的分段计划仍缺正式输入：'+'；'.join(plan['blocked']))
    by_id={c.id:c for c in manifest.chapters}
    from .chapters import ChapterInput
    chapters=[ChapterInput.model_validate(s['formal_input']) if s.get('formal_input') else by_id[s['binding'][0]] for s in plan['segments']]
    return config.model_copy(update={'duration':sum(c.duration for c in chapters)}),manifest.model_copy(update={'chapters':chapters})
