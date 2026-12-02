import hashlib,json,shutil,sqlite3,uuid
from pathlib import Path
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from ..config import ROOT
from ..service import now,save

class MusicAsset(BaseModel):
    model_config=ConfigDict(extra='forbid')
    name:str=Field(min_length=1)
    author:str=Field(min_length=1)
    kind:Literal['music','sfx']
    origin:Literal['external','commissioned_original','user_owned']
    source_url:str|None=None
    license_name:str=Field(min_length=1)
    license_url:str|None=None
    commercial_conditions:str=Field(min_length=1)
    commercial_use_allowed:bool=False
    adaptation_allowed:bool=False
    attribution_required:bool=True
    attribution:str=''
    rights_evidence:str=Field(min_length=1)
    production_class:Literal['professional_external','generated_original','user_owned','unreviewed']='unreviewed'
    publisher:str|None=None
    approved_platforms:list[str]=Field(default_factory=list)
    platform_conditions:str='not_reviewed'
    vocal_status:Literal['unknown','instrumental','contains_vocals']='unknown'
    duration_seconds:float|None=Field(default=None,gt=0)
    onsets:list[float]=Field(default_factory=list)
    downbeats:list[float]=Field(default_factory=list)
    sections:list[dict]=Field(default_factory=list)
    bpm:float|None=Field(default=None,gt=0,le=400)
    genres:list[str]=Field(default_factory=list)
    moods:list[str]=Field(default_factory=list)
    energy_curve:list[dict]=Field(default_factory=list)
    beats:list[float]=Field(default_factory=list)
    climaxes:list[float]=Field(default_factory=list)
    analysis_basis:str='not_analyzed'
    @model_validator(mode='after')
    def rights(self):
        from ..news.cleaning import normalize_url
        if self.origin=='external':
            if not self.source_url or not self.license_url:raise ValueError('External assets need original source and license URLs')
            normalize_url(self.source_url);normalize_url(self.license_url)
        if self.attribution_required and not self.attribution.strip():raise ValueError('Required author credit cannot be empty')
        if self.production_class=='professional_external' and (self.origin!='external' or not self.publisher or not self.approved_platforms or self.platform_conditions=='not_reviewed'):
            raise ValueError('Professional BGM needs an external publisher, real source and reviewed platform scope')
        return self


class AssetLibrary:
    def __init__(self,root=None):
        self.root=Path(root or ROOT/'media-library').resolve();self.root.mkdir(parents=True,exist_ok=True)
        for folder in ('music','sfx','evidence'):(self.root/folder).mkdir(exist_ok=True)
        self.db=sqlite3.connect(self.root/'catalog.sqlite3',timeout=30);self.db.row_factory=sqlite3.Row
        self.db.execute('CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,kind TEXT NOT NULL,sha256 TEXT NOT NULL,path TEXT NOT NULL,metadata_json TEXT NOT NULL,imported_at TEXT NOT NULL,UNIQUE(kind,sha256))')
        self.db.execute('CREATE TABLE IF NOT EXISTS asset_usages(id TEXT PRIMARY KEY,asset_id TEXT NOT NULL REFERENCES assets(id),task_id TEXT NOT NULL,variant TEXT NOT NULL,used_at TEXT NOT NULL,clip_start REAL NOT NULL,clip_end REAL NOT NULL,artifact_sha256 TEXT NOT NULL,UNIQUE(asset_id,task_id,variant))')
    def close(self):self.db.close()
    def import_asset(self,file,metadata,evidence_file):
        file=Path(file).resolve();evidence=Path(evidence_file).resolve();meta=MusicAsset.model_validate(metadata)
        if not file.is_file() or file.suffix.lower() not in ('.wav','.mp3','.ogg','.flac','.m4a'):raise ValueError('Import an existing local audio file')
        if not evidence.is_file() or evidence.stat().st_size==0:raise ValueError('A local license receipt or original provenance evidence file is required')
        sha=hashlib.sha256(file.read_bytes()).hexdigest();identifier=hashlib.sha256((meta.kind+sha).encode()).hexdigest()[:32]
        existing=self.db.execute('SELECT * FROM assets WHERE id=?',(identifier,)).fetchone()
        if existing:return self.get(identifier)
        target=self.root/meta.kind/(identifier+file.suffix.lower());shutil.copy2(file,target)
        proof=self.root/'evidence'/(identifier+evidence.suffix.lower());shutil.copy2(evidence,proof)
        data=meta.model_dump(mode='json');data.update(evidence_file=str(proof.relative_to(self.root)),evidence_sha256=hashlib.sha256(proof.read_bytes()).hexdigest(),original_file=str(file),rights_review='declared metadata + recorded evidence; no fabricated platform approval')
        with self.db:self.db.execute('INSERT INTO assets VALUES(?,?,?,?,?,?)',(identifier,meta.kind,sha,str(target.relative_to(self.root)),json.dumps(data,ensure_ascii=False),now()))
        save(target.with_suffix('.json'),dict(id=identifier,sha256=sha,**data));return self.get(identifier)
    def get(self,identifier):
        row=self.db.execute('SELECT * FROM assets WHERE id=?',(identifier,)).fetchone()
        if not row:raise KeyError('Unknown local music asset')
        result=dict(row);result['metadata']=json.loads(result.pop('metadata_json'));path=(self.root/result['path']).resolve()
        if not path.is_relative_to(self.root) or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=result['sha256']:raise ValueError('Asset integrity mismatch')
        meta=result['metadata'];proof=(self.root/meta['evidence_file']).resolve()
        if not proof.is_relative_to(self.root) or hashlib.sha256(proof.read_bytes()).hexdigest()!=meta['evidence_sha256']:raise ValueError('License evidence integrity mismatch')
        result['absolute_path']=str(path);result['release_eligible']=bool(meta['commercial_use_allowed'] and meta['adaptation_allowed'] and (not meta['attribution_required'] or meta['attribution']))
        result['professional_eligible']=bool(result['release_eligible'] and meta.get('origin')=='external' and meta.get('production_class')=='professional_external' and meta.get('publisher') and meta.get('source_url') and meta.get('approved_platforms') and meta.get('platform_conditions') not in (None,'not_reviewed',''))
        return result
    def search(self,*,kind='music',moods=(),genres=(),bpm=None,limit=10,professional_only=False,target_platform=None):
        if kind not in ('music','sfx') or not 1<=limit<=100:raise ValueError('Bounded catalog kind/limit required')
        candidates=[]
        for row in self.db.execute('SELECT id FROM assets WHERE kind=?',(kind,)):
            asset=self.get(row[0]);meta=asset['metadata']
            if not asset['release_eligible']:continue
            if professional_only and not asset['professional_eligible']:continue
            if target_platform and not platform_allowed(asset['metadata'].get('approved_platforms',[]),target_platform):continue
            score=2*len(set(moods)&set(meta['moods']))+len(set(genres)&set(meta['genres']))
            if bpm and meta['bpm']:score+=max(0,1-abs(bpm-meta['bpm'])/bpm)
            penalty=self.reuse_penalty(asset['id']);score-=penalty
            asset['reuse_penalty']=penalty;asset['selection_score']=score;asset['selection_basis']='local tags, tempo fit, explicit rights/platform eligibility and recent actual-use penalty';candidates.append(asset)
        return sorted(candidates,key=lambda a:(-a['selection_score'],a['id']))[:limit]
    def record_analysis(self,identifier,analysis):
        asset=self.get(identifier);metadata=asset['metadata']
        metadata.update(bpm=analysis.get('bpm'),beats=analysis.get('beats',[]),energy_curve=analysis.get('bars',[]),climaxes=analysis.get('drops',[]),
            duration_seconds=analysis.get('duration'),onsets=analysis.get('hits',[]),downbeats=analysis.get('downbeats',[]),sections=infer_sections(analysis),
            analysis_basis='Motion Showreel audio.mjs beats: measured estimates; half/double-time ambiguity, not human-confirmed tempo')
        with self.db:self.db.execute('UPDATE assets SET metadata_json=? WHERE id=?',(json.dumps(metadata,ensure_ascii=False),identifier))
        save((self.root/asset['path']).with_suffix('.json'),dict(id=identifier,sha256=asset['sha256'],**metadata));return self.get(identifier)
    def record_use(self,identifier,task_id,variant,clip_start,clip_end,artifact_sha256):
        self.get(identifier)
        if not 0<=clip_start<clip_end or len(artifact_sha256)!=64:raise ValueError('Usage requires actual clip bounds and rendered artifact hash')
        key=hashlib.sha256((identifier+task_id+variant).encode()).hexdigest()
        with self.db:self.db.execute('INSERT INTO asset_usages VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(asset_id,task_id,variant) DO UPDATE SET clip_start=excluded.clip_start,clip_end=excluded.clip_end,artifact_sha256=excluded.artifact_sha256',(key,identifier,task_id,variant,now(),clip_start,clip_end,artifact_sha256))
    def reuse_penalty(self,identifier):
        from datetime import datetime,timezone,timedelta
        cutoff=(datetime.now(timezone.utc)-timedelta(days=30)).isoformat()
        count=self.db.execute('SELECT count(*) FROM asset_usages WHERE asset_id=? AND used_at>=?',(identifier,cutoff)).fetchone()[0]
        return min(2.0,.35*count)
    def history(self):return [dict(row) for row in self.db.execute('SELECT * FROM asset_usages ORDER BY used_at DESC')]


def platform_allowed(approved,target):
    if target in approved:return True
    # Licensed video editing may be previewed locally; local-only permission
    # must never be promoted to permission to publish.
    social={'douyin','bilibili','xiaohongshu','youtube','tiktok','online_social_video'}
    return bool('online_social_video' in approved and target in social|{'local_preview'})


def infer_sections(analysis):
    duration=analysis.get('duration')
    if not isinstance(duration,(int,float)) or duration<=0:return []
    boundaries=sorted({0.0,float(duration),*[float(t) for key in ('drops','breaks') for t in analysis.get(key,[]) if 0<t<duration]})
    return [{'start':a,'end':b,'basis':'inferred energy-change segment; not human-verified musical form'} for a,b in zip(boundaries,boundaries[1:])]
