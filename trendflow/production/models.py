from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
from ..service import now

STAGES=('collection','event_analysis','topic_selection','research','script','fact_review','prosody','voice','music','animation','render','review','repair','delivery')


class ProductionTask(BaseModel):
    model_config=ConfigDict(extra='forbid')
    task_id:str=Field(pattern=r'^[a-f0-9]{32}$')
    workspace:str
    status:Literal['queued','running','waiting_human','failed','interrupted','cancelled','delivered']='queued'
    stage:str='collection'
    created_at:str=Field(default_factory=now)
    updated_at:str=Field(default_factory=now)
    topic:dict=Field(default_factory=dict)
    news_sources:list[dict]=Field(default_factory=list)
    research_report:str|None=None
    evidence:list[dict]=Field(default_factory=list)
    script:str|None=None
    script_review:str|None=None
    voice_direction:str|None=None
    audio_files:list[str]=Field(default_factory=list)
    speech_timeline:str|None=None
    shots:list[dict]=Field(default_factory=list)
    animation_sources:list[str]=Field(default_factory=list)
    assets:list[dict]=Field(default_factory=list)
    videos:list[dict]=Field(default_factory=list)
    review_report:str|None=None
    revisions:list[dict]=Field(default_factory=list)
    model_consumption:list[dict]=Field(default_factory=list)
    errors:list[dict]=Field(default_factory=list)
    stage_metrics:list[dict]=Field(default_factory=list)
    session_id:str|None=None
    worker_pid:int|None=None
    worker_created:float|None=None
    options:dict=Field(default_factory=dict)
    human_review_required:bool=True


class NeedsHuman(RuntimeError):pass
class ProductionCancelled(RuntimeError):pass
