"""Strict, hash-bound entry artifacts. A label saying pass is never a review proof."""
import json
import wave
from pathlib import Path
from typing import Literal
from pydantic import Field,model_validator
import jsonschema
from ..agents.base import Strict
from ..agents import AgentRegistry
from ..collaboration import CollaborationStore
from ..collaboration.artifacts import ArtifactStore,file_hash
from ..gateway.security import nonsecret


class ImportedFile(Strict):
    path: str
    sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    kind: str
    version: int = Field(ge=1)
    source: str = Field(min_length=1)
    review_status: Literal['unreviewed','pass','revise','partial','blocked'] = 'unreviewed'
    registry: str | None = None
    production_id: str | None = None
    artifact_id: str | None = None
    @model_validator(mode='after')
    def valid(self):
        nonsecret(self.model_dump())
        if any((self.registry,self.production_id,self.artifact_id)) and not all((self.registry,self.production_id,self.artifact_id)):
            raise ValueError('Complete original ArtifactStore reference required')
        return self
    def verify(self):
        p=Path(self.path)
        if p.is_symlink() or not p.is_file() or file_hash(p)!=self.sha256:raise ValueError('Imported file missing, unsafe or changed')
        if self.registry:
            if not (Path(self.registry)/'collaboration.sqlite3').is_file():raise ValueError('Original registry missing')
            s=CollaborationStore(self.registry)
            try:
                a,_=ArtifactStore(s).verify(self.production_id,self.artifact_id)
                if a['content_hash']!=self.sha256 or a['version']!=self.version or a['artifact_type']!=self.kind or a['evidence_source']!='real':
                    raise ValueError('Imported artifact provenance mismatch')
            finally:s.close()
        if p.suffix.lower() in ('.json','.md','.txt','.js','.mjs','.css','.html','.svg'):
            if p.stat().st_size>2_000_000:raise ValueError('Text import exceeds2MB')
            text=p.read_text(encoding='utf8');nonsecret(text)
            if p.suffix.lower()=='.json':nonsecret(json.loads(text))
        return p.resolve()


def document(ref,registry=None):
    ref=ImportedFile.model_validate(ref);p=ref.verify()
    value=json.loads(p.read_text(encoding='utf8')) if p.suffix=='.json' else p.read_text(encoding='utf8')
    role_for={'script.json':'head_writer','narration.md':'head_writer','storyboard.json':'storyboard_director','content-review.json':'content_reviewer'}
    if ref.kind in role_for:
        r=(registry or AgentRegistry()).get(role_for[ref.kind])
        jsonschema.validate(value,r.output_schema['properties']['deliverables']['properties'][ref.kind])
    return value


def review_coverage(ref,required_hashes,registry=None):
    ref=ImportedFile.model_validate(ref);report=document(ref,registry)
    if report.get('verdict')!='pass' or report.get('issues') or not ref.registry:return False
    s=CollaborationStore(ref.registry)
    try:
        review=s.artifact(ref.production_id,ref.artifact_id)
        if review['creator_role']!='content_reviewer' or review['evidence_source']!='real':return False
        seen=set();pending=list(review['parent_artifact_ids']);hashes=set()
        while pending:
            aid=pending.pop()
            if aid in seen:continue
            seen.add(aid);a,_=ArtifactStore(s).verify(ref.production_id,aid);hashes.add(a['content_hash']);pending.extend(a['parent_artifact_ids'])
        return set(required_hashes)<=hashes
    finally:s.close()


def validate_voice(voice,timeline,captions,narration):
    p=ImportedFile.model_validate(voice).verify()
    with wave.open(str(p)) as w:
        duration=w.getnframes()/w.getframerate()
        if (w.getnchannels(),w.getsampwidth(),w.getframerate())!=(1,2,48000):raise ValueError('Locked voice must use existing48k mono PCM contract')
    timing=document(timeline);caps=document(captions)
    if abs(timing['duration']-duration)>1/48000+.00001:raise ValueError('Voice timeline is not actual PCM duration')
    from ..production.reviewer import timeline_checks
    shots=[{'start':0,'end':duration+2}]
    checks=timeline_checks(timing,caps['captions'],shots,duration+2)
    if not all(checks.values()):raise ValueError('Original provider timing/caption validation failed')
    condensed=lambda x:''.join(x.split())
    if condensed(''.join(s['text'] for s in timing['segments']))!=condensed(narration):raise ValueError('Voice does not correspond to actual narration')
    return duration


def remaining_stages(available):
    required={'research':{'evidence'},'content':{'script','narration','board','review'},
        'voice':{'voice','timeline','captions'},'source':{'source'},'render':{'video'},'professional_review':{'film_review'}}
    return {stage:sorted(kinds-set(available)) for stage,kinds in required.items() if kinds-set(available)}
