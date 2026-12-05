from typing import Literal
from pydantic import Field,model_validator
from ..agents.base import Strict
from ..gateway.security import nonsecret

KINDS=('visual','animation','audio','style','experience','feedback')


class AssetMetadata(Strict):
    kind: Literal['visual','animation','audio','style','experience','feedback']
    name: str = Field(min_length=1,max_length=200)
    description: str = Field(default='',max_length=4000)
    topic: str = Field(default='',max_length=300)
    tags: list[str] = Field(default_factory=list,max_length=30)
    source: str = Field(min_length=1,max_length=1000)
    rights: Literal['allowed','unknown','restricted','denied'] = 'unknown'
    license_note: str = Field(default='',max_length=2000)
    license_proof: str = Field(default='',max_length=1000)
    lifecycle: Literal['candidate','active','archived'] = 'candidate'
    generated_by_model: bool = False
    user_confirmed: bool = False
    favorite: bool = False
    projects: list[dict] = Field(default_factory=list,max_length=100)
    parameters: dict = Field(default_factory=dict)
    @model_validator(mode='after')
    def provenance(self):
        nonsecret(self.model_dump())
        if self.rights=='allowed' and not self.license_note.strip():raise ValueError('Allowed rights need a provenance/license declaration')
        if self.generated_by_model and self.lifecycle=='active' and not self.user_confirmed:
            raise ValueError('Unconfirmed model output must remain candidate')
        if any(not 0<len(t)<=80 for t in self.tags):raise ValueError('Invalid tag')
        return self


class Preference(Strict):
    key: str = Field(min_length=1,max_length=100)
    text: str = Field(min_length=1,max_length=1000)
    dimension: str = Field(default='general',max_length=50)
    polarity: Literal['like','dislike','requirement'] = 'like'
    tags: list[str] = Field(default_factory=list,max_length=20)
    scope: str = Field(default='*',min_length=1,max_length=200)
    origin: Literal['user_explicit','user_project','ai_inferred'] = 'ai_inferred'
    source: str = Field(min_length=1,max_length=1000)
    confidence: float = Field(default=.5,ge=0,le=1)
    status: Literal['active','candidate','disabled','deleted'] = 'candidate'
    @model_validator(mode='after')
    def authority(self):
        nonsecret(self.model_dump())
        if self.origin=='ai_inferred' and self.status=='active':raise ValueError('AI inference requires user confirmation')
        if not self.scope.strip():raise ValueError('Empty preference scope')
        if self.origin=='user_project' and self.scope=='*':raise ValueError('Project requirement must stay scoped')
        return self


class Feedback(Strict):
    video_asset: str
    video_version: int = Field(ge=1)
    rating: float | None = Field(default=None,ge=1,le=5)
    likes: list[str] = Field(default_factory=list,max_length=30)
    dislikes: list[str] = Field(default_factory=list,max_length=30)
    comments: str = Field(default='',max_length=4000)
    reusable: bool | None = None
    intervals: list[dict] = Field(default_factory=list,max_length=50)
    aspects: dict = Field(default_factory=dict)
    references: list[dict] = Field(default_factory=list,max_length=50)
    project_id: str = Field(default='',max_length=100)
    source: str = Field(min_length=1,max_length=1000)
    origin: Literal['user_explicit','model_review','test_fixture'] = 'user_explicit'
    @model_validator(mode='after')
    def checked(self):nonsecret(self.model_dump());return self
