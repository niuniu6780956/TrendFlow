"""Editable user evidence, never an implicit upgrade of project or AI opinions."""
import json
from functools import wraps
from uuid import uuid4
from .models import Preference
from ..collaboration.store import now,dumps


def serialized(method):
    @wraps(method)
    def call(self,*args,**kwargs):
        from ..resource_gate import HeavyWorkGate
        with HeavyWorkGate('creative-profile',path=self.store.root/'profile.lock',timeout=20):
            return method(self,*args,**kwargs)
    return call


class UserCreativeProfile:
    def __init__(self,store,profile_id='local-user'):self.store=store;self.id=profile_id
    def get(self,mid,version=None):
        row=self.store.db.execute('SELECT profile,current_version FROM creative_memories WHERE id=?',(mid,)).fetchone()
        if not row or row['profile']!=self.id:raise ValueError('Unknown memory for profile')
        value=self.store.db.execute('SELECT body FROM creative_memory_versions WHERE memory_id=? AND version=?',(mid,version or row['current_version'])).fetchone()
        if not value:raise ValueError('Unknown memory version')
        return json.loads(value[0])
    def list(self,*,include_deleted=False):
        rows=[self.get(r[0]) for r in self.store.db.execute('SELECT id FROM creative_memories WHERE profile=? ORDER BY id',(self.id,))]
        return rows if include_deleted else [r for r in rows if r['status']!='deleted']
    def _save(self,mid,value,reason):
        p=Preference.model_validate({k:value[k] for k in Preference.model_fields})
        with self.store.db:
            if not self.store.db.in_transaction:self.store.db.execute('BEGIN IMMEDIATE')
            row=self.store.db.execute('SELECT current_version FROM creative_memories WHERE id=?',(mid,)).fetchone()
            version=row[0]+1 if row else 1
            body={**p.model_dump(),'id':mid,'profile':self.id,'version':version,'created_at':value.get('created_at',now()),'updated_at':now(),'change_reason':reason}
            self.store.db.execute('INSERT INTO creative_memory_versions VALUES(?,?,?)',(mid,version,dumps(body)))
            self.store.db.execute('INSERT INTO creative_memories VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET current_version=excluded.current_version',(mid,self.id,version))
        return body
    @serialized
    def add(self,value):
        p=Preference.model_validate(value)
        return self._save(uuid4().hex,p.model_dump(),'new evidence')
    @serialized
    def edit(self,mid,patch):
        if set(patch)-set(Preference.model_fields):raise ValueError('Unsupported preference change')
        current=self.get(mid)
        if patch.get('origin',current['origin'])!=current['origin']:raise ValueError('Use explicit confirm with a user source to change memory authority')
        return self._save(mid,{**current,**patch},'explicit edit')
    @serialized
    def confirm(self,mid,*,source):
        old=self.get(mid)
        if not source.strip():raise ValueError('User confirmation source required')
        return self._save(mid,{**old,'origin':'user_explicit','status':'active','confidence':1.,
            'source':source+'; original evidence: '+old['source']},'user confirmed candidate')
    def disable(self,mid):return self.edit(mid,{'status':'disabled'})
    def delete(self,mid):return self.edit(mid,{'status':'deleted'})
    @serialized
    def purge(self,mid):
        self.get(mid)
        with self.store.db:
            self.store.db.execute('DELETE FROM creative_memory_versions WHERE memory_id=?',(mid,))
            self.store.db.execute('DELETE FROM creative_memories WHERE id=?',(mid,))
        self.store.audit('preference_purged',{'id':mid,'profile':self.id})
    @serialized
    def rollback(self,mid,version):return self._save(mid,self.get(mid,version),'rollback to version '+str(version))
    def resolve(self,*,scope='*',project_id='',current=(),project_confirmed=(),include_ai_candidates=False):
        selected={}
        def applies(p):
            if p['origin']=='user_project':return bool(project_id) and p['scope']==project_id
            return p['scope'] in ('*',scope,project_id)
        rows=[p for p in self.list() if applies(p) and (p['status']=='active' or
            include_ai_candidates and p['origin']=='ai_inferred' and p['status']=='candidate')]
        priorities={'ai_inferred':0,'user_explicit':1,'user_project':2}
        for p in sorted(rows,key=lambda p:(priorities[p['origin']],p['updated_at'])):
            selected[p['key']]={**p,'priority':priorities[p['origin']]}
        for index,p in enumerate(project_confirmed):
            if not p.get('confirmed_by_user'):continue
            selected[p['key']]={**p,'origin':'confirmed_project','priority':2}
        for index,p in enumerate(current):
            value={'key':f'current.{index}','text':p} if isinstance(p,str) else dict(p)
            selected[value['key']]={**value,'origin':'current_request','priority':3}
        return sorted(selected.values(),key=lambda p:-p['priority'])
    def seed(self,values):
        known={p['key'] for p in self.list(include_deleted=True)};created=[]
        for value in values:
            if value['key'] not in known:created.append(self.add(value));known.add(value['key'])
        return created
