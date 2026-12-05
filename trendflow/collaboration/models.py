from typing import Any, Literal
from pydantic import Field, model_validator
from ..agents.base import Strict

TaskStatus = Literal['pending','waiting_dependencies','ready','running','awaiting_authorization',
    'blocked_model','blocked_capability','blocked_input','completed','failed','cancelled','interrupted']


class InputBinding(Strict):
    artifact_type: str
    artifact_id: str | None = None
    producer_task: str | None = None
    output_name: str | None = None
    select: list[str] = Field(default_factory=list, max_length=5)
    fields: list[str] = Field(default_factory=list, max_length=10)
    adapter: Literal['identity','script_text','motion_summary','art_summary'] = 'identity'

    @model_validator(mode='after')
    def source(self):
        if bool(self.artifact_id) == bool(self.producer_task and self.output_name):
            raise ValueError('Choose one registered artifact or producer output')
        if self.artifact_id and (self.producer_task or self.output_name):
            raise ValueError('Ambiguous artifact binding')
        return self


class ProductionTask(Strict):
    task_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    production_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    role_id: str
    objective: str = Field(min_length=1, max_length=4000)
    dependencies: list[str] = Field(default_factory=list, max_length=100)
    required_artifacts: list[InputBinding] = Field(default_factory=list, max_length=30)
    expected_artifacts: list[str] = Field(default_factory=list, max_length=20)
    required_capabilities: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    authorization_scope: str = Field(default='default', pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    timeout: float = Field(default=120, gt=0, le=1800)
    output_budget: int = Field(default=2048, ge=1, le=16000)
    revision_number: int = Field(default=0, ge=0, le=20)
    stage: str = 'research'
    gates: list[str] = Field(default_factory=list)
    essential_review: bool = False
    technical_sources: list[str] = Field(default_factory=list, max_length=3)
    review_sources: list[str] = Field(default_factory=list, max_length=5)
    status: TaskStatus = 'pending'
    attempt_id: str | None = None


class TeamPlan(Strict):
    source: Literal['user_approved','fixed_template','mock','director_proposal']
    tasks: list[ProductionTask] = Field(min_length=1, max_length=100)
    note: str = ''


class Concurrency(Strict):
    remote: int = Field(default=2, ge=1, le=8)
    per_provider: int = Field(default=1, ge=1, le=4)
    codex: int = Field(default=1, ge=1, le=1)
    render: int = Field(default=1, ge=1, le=1)
    media: int = Field(default=1, ge=1, le=2)
    min_available_memory_mib: int = Field(default=1024, ge=0)


class ProductionState(Strict):
    production_id: str
    user_objective: str
    production_mode: Literal['manual','staged','mock'] = 'staged'
    target_duration: float = Field(default=20, gt=0, le=3600)
    status: str = 'draft'
    task_ids: list[str] = Field(default_factory=list)
    task_dependencies: dict[str,list[str]] = Field(default_factory=dict)
    artifact_ids: list[str] = Field(default_factory=list)
    current_stage: str = 'planning'
    blocked_tasks: list[str] = Field(default_factory=list)
    completed_tasks: list[str] = Field(default_factory=list)
    approval_state: dict[str,Any] = Field(default_factory=dict)
    usage_summary: dict[str,Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str
