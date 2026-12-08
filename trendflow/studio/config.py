"""Public production requests contain creative settings, never credentials."""
from pathlib import Path
from typing import Literal
from pydantic import Field, model_validator
from ..agents.base import Strict
from ..gateway.security import nonsecret
from ..collaboration.store import digest


class Budgets(Strict):
    content: int = Field(default=6, ge=0, le=6)
    preproduction: int = Field(default=7, ge=0, le=7)
    technical: int = Field(default=3, ge=0, le=3)
    review: int = Field(default=3, ge=0, le=3)
    revision: int = Field(default=5, ge=0, le=5)
    tts: int = Field(default=1, ge=0, le=1)
    output_tokens: int = Field(default=4096, ge=128, le=4096)
    @model_validator(mode='after')
    def total(self):
        if sum(getattr(self,k) for k in ('content','preproduction','technical','review','revision'))>24:
            raise ValueError('At most 24 logical Agent units')
        return self


class ProductionConfig(Strict):
    topic: str = Field(min_length=1, max_length=300)
    duration: float = Field(default=30, gt=0, le=3600)
    aspect: Literal['16:9','9:16','1:1'] = '16:9'
    width: int = Field(default=1920, ge=360, le=3840)
    height: int = Field(default=1080, ge=360, le=3840)
    fps: Literal[24,25,30,60] = 30
    style: Literal['modern_editorial','knowledge','tech_documentary','data_viz','custom'] = 'modern_editorial'
    requirements: list[str] = Field(default_factory=list, max_length=30)
    voice_id: str | None = None
    references: list[str] = Field(default_factory=list, max_length=8)
    evidence_file: str | None = None
    output_dir: str = 'reports/production'
    team: Literal['full','reduced'] = 'full'
    max_revisions: int = Field(default=2, ge=0, le=2)
    chapter_seconds: float = Field(default=30, ge=10, le=60)
    budgets: Budgets = Field(default_factory=Budgets)
    entry_stage: Literal['topic','research','script','storyboard','voice','source','video'] = 'topic'
    import_manifest: str | None = None
    prepared_content_manifest: str | None = None
    production_mode: Literal['automatic','manual_segments'] = 'automatic'
    @model_validator(mode='after')
    def valid_request(self):
        a,b=map(int,self.aspect.split(':'))
        if abs(self.width/self.height-a/b)>.01:raise ValueError('Resolution/aspect mismatch')
        if self.width%2 or self.height%2:raise ValueError('H264 requires even dimensions')
        if self.prepared_content_manifest and (self.import_manifest or self.entry_stage!='topic' or self.duration>self.chapter_seconds):raise ValueError('Prepared external content uses the single-chapter formal production route, not a local import route')
        if self.prepared_content_manifest and not self.evidence_file:raise ValueError('Prepared external content requires its explicit local evidence file; no automatic source collection')
        nonsecret(self.model_dump())
        return self

    def model_dump(self,*args,**kwargs):
        value=super().model_dump(*args,**kwargs)
        if value.get('production_mode')=='automatic':value.pop('production_mode')
        # The optional route must not alter serialized legacy configurations.
        if value.get('prepared_content_manifest') is None:value.pop('prepared_content_manifest',None)
        return value

    @property
    def signature(self):
        value=self.model_dump()
        if value['entry_stage']=='topic':value.pop('entry_stage')
        if value['import_manifest'] is None:value.pop('import_manifest')
        if value.get('prepared_content_manifest') is None:value.pop('prepared_content_manifest',None)
        return digest(value)

    def structure(self):
        """Stable chapter clocks; real speech/shot clocks are attached later."""
        chapters=[];start=0.
        while start<self.duration:
            end=min(self.duration,start+self.chapter_seconds)
            chapters.append({'id':f'ch{len(chapters)+1:03d}','start':start,'end':end,
                'scenes':[], 'artifacts':{k:None for k in ('script','narration','storyboard','speech_timeline','animation_source','video','qa','review')},
                'render':'pending','review':'pending'})
            start=end
        return {'schema_version':1,'topic':self.topic,'duration':self.duration,'chapters':chapters,
            'composition_contract':{'fps':self.fps,'width':self.width,'height':self.height,
                'clock':'measured chapter PCM + explicit holds; no speech time stretching',
                'local_rerender':True,'cache_key':'input artifact hashes + settings + renderer hash'}}


def load_config(path, **overrides):
    import json
    import yaml
    p=Path(path);text=p.read_text(encoding='utf-8')
    raw=json.loads(text) if p.suffix=='.json' else yaml.safe_load(text)
    raw.update({k:v for k,v in overrides.items() if v is not None})
    return ProductionConfig.model_validate(raw)
