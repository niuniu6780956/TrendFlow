"""Independent role/task/result contracts. No team scheduler or persistent memory."""
from typing import Any, Literal
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class AgentDefinition(Strict):
    role_id: str = Field(pattern=r'^[a-z][a-z0-9_]{1,60}$')
    display_name: str
    department: str
    model_alias: str
    model_family: Literal['Claude', 'Gemini', 'GPT', 'DeepSeek', 'Codex']
    prompt_path: str
    responsibilities: list[str] = Field(min_length=2)
    required_capabilities: list[str]
    allowed_tools: list[str]
    allowed_artifact_types: list[str]
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    context_budget: int = Field(default=24000, ge=1000, le=120000)
    output_budget: int = Field(default=2048, ge=128, le=16000)
    timeout: float = Field(default=120, gt=0, le=1800)
    enabled: bool = True


class ArtifactInput(Strict):
    artifact_type: str
    path: str | None = None
    data: Any = None
    sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')

    @model_validator(mode='after')
    def one_source(self):
        if (self.path is not None) == (self.data is not None):
            raise ValueError('Provide exactly one artifact path or inline data')
        return self


class ToolRequest(Strict):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class AgentTask(Strict):
    read_timeout: float | None = Field(default=None,gt=0,le=600)
    task_id: str = Field(default_factory=lambda: uuid4().hex, pattern=r'^[a-f0-9]{32}$')
    production_id: str = Field(default='standalone', pattern=r'^[A-Za-z0-9_-]{1,100}$')
    role_id: str
    objective: str = Field(min_length=1, max_length=4000)
    input_artifacts: list[ArtifactInput] = Field(default_factory=list, max_length=30)
    required_capabilities: list[str] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    output_schema: dict[str, Any] | None = None
    max_output_tokens: int = Field(default=2048, ge=1, le=16000)
    timeout: float = Field(default=120, gt=0, le=1800)
    revision_number: int = Field(default=0, ge=0, le=20)
    tool_requests: list[ToolRequest] = Field(default_factory=list, max_length=3)


class AgentResult(Strict):
    task_id: str
    role_id: str
    status: Literal['completed', 'unconfigured', 'unavailable', 'capability_missing',
                    'awaiting_authorization', 'failed', 'cancelled', 'disabled']
    provider: str | None = None
    actual_model_id: str | None = None
    summary: str = ''
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    validation_result: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
    duration: float = 0
    error: dict[str, Any] | None = None
    evidence_source: Literal['real', 'mock'] = 'real'


class AgentBlocked(RuntimeError):
    def __init__(self, status, code):
        self.status = status; self.code = code
        super().__init__(code)
