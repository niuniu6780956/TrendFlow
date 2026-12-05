"""Supervisor-owned immutable copies. Only registered, hash-checked versions may cross roles."""
import hashlib
import json
import mimetypes
from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4
import jsonschema
from ..agents.permissions import safe_path, MEDIA_TYPES
from ..agents.base import AgentBlocked
from ..agents.context_builder import inspect_media
from .store import now, dumps


def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def project(value,binding):
    """Finite host adapters; no expressions, templates, eval or executable model text."""
    for key in binding.select:value=value[key]
    if binding.adapter=='script_text':
        value={'text':'\n'.join(s['text'] for s in value['segments']),
               'fact_ids':list(dict.fromkeys(f for s in value['segments'] for f in s['fact_ids']))}
    if binding.adapter=='motion_summary':
        value={'movements':[m['trajectory'] for m in value['movements']],
               'timing_basis':'; '.join(dict.fromkeys(m['timing_basis'] for m in value['movements']))}
    if binding.adapter=='art_summary':value={'visual_language':value['visual_language'],'rules':value['composition_rules']}
    if binding.fields:value={k:value[k] for k in binding.fields}
    return value


class ArtifactStore:
    def __init__(self,store,*,max_file_bytes=20_000_000):
        if type(max_file_bytes) is not int or not 1<=max_file_bytes<=512*1024**2:raise ValueError('Invalid host file limit')
        self.store=store;self.max_file_bytes=max_file_bytes

    def register(self,pid,source,kind,*,slot,creator_role='user',creator_task_id=None,
                 parents=(),schema=None,validated=False,evidence_source='real'):
        if evidence_source=='mock' and self.store.body(pid)['production_mode']!='mock':
            raise ValueError('Mock artifacts cannot enter a real production store')
        source=Path(source).resolve()
        if not source.is_file() or source.stat().st_size>self.max_file_bytes:raise ValueError('Actual bounded file required')
        if schema is not None:
            if source.stat().st_size>20_000_000:raise ValueError('Schema document size limit')
            jsonschema.validate(json.loads(source.read_text(encoding='utf-8')),schema);validated=True
        if kind in MEDIA_TYPES:inspect_media(source,kind);validated=True
        if not validated:raise ValueError('Host validation required before artifact registration')
        aid=uuid4().hex;relative=f'objects/{pid}/{aid}{source.suffix.lower()}'
        target=safe_path(self.store.root,relative,exists=False);target.parent.mkdir(parents=True,exist_ok=True)
        h=hashlib.sha256();written=0;created=False
        try:
            with source.open('rb') as stream,target.open('xb') as f:
                created=True
                for chunk in iter(lambda:stream.read(1024*1024),b''):
                    written+=len(chunk)
                    if written>self.max_file_bytes:raise ValueError('File grew beyond host limit')
                    f.write(chunk);h.update(chunk)
        except BaseException:
            if created:target.unlink(missing_ok=True)
            raise
        content_hash=h.hexdigest()
        # A host recovery may own an outer transaction spanning all registrations.
        with (nullcontext() if self.store.db.in_transaction else self.store.transaction()):
            self.store.body(pid)
            for parent in parents:self.verify(pid,parent)
            row=self.store.db.execute('SELECT MAX(version) FROM artifacts WHERE pid=? AND slot=?',(pid,slot)).fetchone()
            version=(row[0] or 0)+1
            artifact={'artifact_id':aid,'production_id':pid,'artifact_type':kind,'creator_role':creator_role,
                'creator_task_id':creator_task_id,'version':version,'content_hash':content_hash,
                'parent_artifact_ids':list(parents),'file_path':relative,'validation_status':'validated',
                'created_at':now(),'frozen':False,'slot':slot,'evidence_source':evidence_source}
            self.store.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?)',(pid,aid,slot,version,dumps(artifact)))
            self.store.event(pid,'artifact_submitted','已登记实际产物及不可变版本。',creator_task_id,creator_role,artifact_id=aid)
            self.store.event(pid,'artifact_validated','宿主已校验产物类型与完整性。',creator_task_id,creator_role,artifact_id=aid)
        return artifact

    def verify(self,pid,aid):
        artifact=self.store.artifact(pid,aid)
        try:path=safe_path(self.store.root,artifact['file_path'])
        except AgentBlocked:raise ValueError('Artifact file missing or unsafe') from None
        if artifact['validation_status']!='validated' or file_hash(path)!=artifact['content_hash']:
            raise ValueError('Artifact integrity or validation failed')
        return artifact,path

    def resolve(self,pid,binding):
        if binding.artifact_id:artifact,path=self.verify(pid,binding.artifact_id)
        else:
            producer=self.store.task(pid,binding.producer_task)
            if producer['status']!='completed':raise ValueError('Producer has not completed')
            kind={'@video':'video','@image':'image'}.get(binding.output_name,binding.output_name)
            candidates=[a for a in self.store.artifacts(pid) if a['creator_task_id']==binding.producer_task and a['artifact_type']==kind
                        and a['artifact_id'] in producer.get('artifact_ids',[])]
            if not candidates:raise ValueError('Registered producer output is missing')
            artifact,path=self.verify(pid,max(candidates,key=lambda x:x['version'])['artifact_id'])
        if binding.artifact_type in MEDIA_TYPES:
            if artifact['artifact_type']!=binding.artifact_type or binding.select or binding.fields or binding.adapter!='identity':
                raise ValueError('Media handoff type mismatch')
            return artifact,path,None
        if artifact['artifact_type'] in MEDIA_TYPES:raise ValueError('Media cannot be relabeled as text')
        value=json.loads(path.read_text(encoding='utf-8')) if path.suffix=='.json' else path.read_text(encoding='utf-8')
        return artifact,path,project(value,binding)

    def freeze(self,pid,ids):
        with self.store.transaction():
            for aid in ids:
                artifact,_=self.verify(pid,aid);artifact['frozen']=True
                self.store.db.execute('UPDATE artifacts SET body=? WHERE pid=? AND id=?',(dumps(artifact),pid,aid))

    def stage(self,pid,bindings,workspace):
        from ..agents.base import ArtifactInput
        records=[];inputs=[];data={};workspace=Path(workspace);workspace.mkdir(parents=True,exist_ok=True)
        for index,binding in enumerate(bindings):
            artifact,path,value=self.resolve(pid,binding);records.append(artifact)
            if binding.artifact_type in MEDIA_TYPES:
                relative=f'inputs/{index}{path.suffix}'
                target=safe_path(workspace,relative,exists=False);target.parent.mkdir(exist_ok=True)
                target.write_bytes(path.read_bytes())
                inputs.append(ArtifactInput(artifact_type=binding.artifact_type,path=relative,sha256=file_hash(target)))
                data.setdefault(binding.artifact_type,[]).append({'name':target.name,'mime':mimetypes.guess_type(target.name)[0],
                    'bytes':target.stat().st_size,'sha256':file_hash(target)})
            else:
                if binding.artifact_type in data:raise ValueError('Duplicate handoff input type')
                data[binding.artifact_type]=value
                inputs.append(ArtifactInput(artifact_type=binding.artifact_type,data=value))
        return inputs,records,data
