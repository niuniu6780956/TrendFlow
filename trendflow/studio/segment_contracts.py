"""Serializable semantic plans. Timings are declared or measured, never inferred speech."""
from typing import Literal
from pydantic import Field
from ..agents.base import Strict


class GlobalProductionBrief(Strict):
    topic:str
    target_duration:float=Field(gt=0)
    narrative:list[dict]=Field(default_factory=list)
    facts:list[dict]=Field(default_factory=list)
    visual:dict=Field(default_factory=dict)
    objects:list[dict]=Field(default_factory=list)
    motion_language:list[str]=Field(default_factory=list)
    voice:str|None=None
    music_direction:str='人声优先；使用已登记授权音乐'
    subtitle_rules:dict=Field(default_factory=lambda:{'safe_region':'existing narrated QA','timing':'actual provider boundaries'})
    pacing:list[str]=Field(default_factory=list)
    confirmed_preferences:list[dict]=Field(default_factory=list)
    historical_experiences:list[dict]=Field(default_factory=list)
    segment_links:list[dict]=Field(default_factory=list)


class SegmentPlan(Strict):
    id:str=Field(pattern=r'^ch[0-9]{3}$')
    name:str=Field(min_length=1,max_length=200)
    order:int=Field(ge=0)
    duration:float=Field(gt=0,le=60)
    purpose:str
    chapter:str
    scenes:list[str]=Field(default_factory=list)
    requirements:list[str]=Field(default_factory=list)
    review_priority:Literal['normal','high']='normal'
    timing_source:Literal['declared_target','measured_voice']='declared_target'


class ContinuityContract(Strict):
    segment:str
    video_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')
    duration:float=Field(gt=0,le=60)
    visual_brief_sha256:str=Field(pattern=r'^[a-f0-9]{64}$')
    frame_evidence:list[dict]=Field(default_factory=list)
    object_identity:dict=Field(default_factory=dict)
    camera:dict=Field(default_factory=dict)
    light_and_palette:dict=Field(default_factory=dict)
    voice:dict=Field(default_factory=dict)
    music:dict=Field(default_factory=dict)
    subtitle:dict=Field(default_factory=dict)
    transition:dict=Field(default_factory=lambda:{'method':'hard_cut','handles_seconds':0,'approved':False})
    previous:str|None=None
    next:str|None=None
    semantic_continuity:Literal['unknown','confirmed']='unknown'


def plan_imports(manifest):
    """Preserve supplied semantic chapters/scenes; do not cut a manuscript by seconds."""
    return [SegmentPlan(id=c.id,name=c.title,order=i,duration=c.duration,purpose='opening' if i==0 else 'existing narrative chapter',
                        chapter=c.id,scenes=[s['id'] for s in c.scenes],review_priority='high' if i==0 else 'normal')
            for i,c in enumerate(manifest.chapters)]
