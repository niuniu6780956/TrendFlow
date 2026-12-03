"""Gateway contracts. Protocol selection is independent of model branding."""
from typing import Any, Literal, Protocol, AsyncIterator
from pydantic import BaseModel, ConfigDict, Field

ProtocolName = Literal['chat', 'responses', 'anthropic', 'gemini', 'custom']
CAPABILITIES = ('text', 'stream', 'system', 'multi_turn', 'json', 'json_schema',
                'tools', 'images', 'audio', 'video', 'audio_video_joint', 'video_timestamps', 'files',
                'reasoning', 'file_size_limit', 'audio_duration_limit', 'video_duration_limit')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Auth(Strict):
    mode: Literal['bearer', 'x-api-key', 'x-goog-api-key', 'query', 'header', 'none'] = 'bearer'
    header: str | None = None
    query: str = 'key'
    prefix: str = ''


class ProviderConfig(Strict):
    id: str
    alias: str = ''
    enabled: bool = True
    base_url: str
    protocol: ProtocolName = 'chat'
    auth: Auth = Field(default_factory=Auth)
    headers: dict[str, str] = Field(default_factory=dict)
    endpoint: str | None = None
    stream_endpoint: str | None = None
    discovery_endpoint: str | None = None
    timeout: float = Field(default=60, gt=0, le=600)
    custom: dict[str, Any] = Field(default_factory=dict)


class ModelConfig(Strict):
    alias: str
    model_id: str
    provider: str
    display_name: str = ''
    protocol: ProtocolName | None = None
    endpoint: str | None = None
    stream_endpoint: str | None = None
    auth: Auth | None = None
    credential_ref: str | None = None
    declared: dict[str, Any] = Field(default_factory=dict)
    parameters: dict[str, Any] = Field(default_factory=dict)
    prompt_json: bool = False
    chat_token_field: Literal['max_completion_tokens', 'max_tokens'] = 'max_completion_tokens'
    fallback: str | None = None


class Request(Strict):
    read_timeout: float | None = Field(default=None,gt=0,le=600)
    messages: list[dict[str, Any]]
    system: str | list[dict[str, Any]] | None = None
    max_tokens: int = Field(default=256, ge=1, le=1000000)
    temperature: float | None = None
    schema_: dict[str, Any] | None = Field(default=None, alias='schema')
    tools: list[dict[str, Any]] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    allow_paid: bool = False
    allow_media: bool = False


class ModelEvent(Strict):
    type: Literal['text_delta', 'tool_call_delta', 'tool_call_completed', 'usage', 'completed', 'error']
    data: Any = None


class Result(Strict):
    text: str = ''
    tools: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, Any] = Field(default_factory=dict)
    structured: Any = None
    status: str = 'completed'


class ModelProvider(Protocol):
    async def generate_text(self, prompt: str, **kwargs) -> Result: ...
    async def generate_structured(self, prompt: str, schema: dict, **kwargs) -> Result: ...
    def stream(self, request: Request) -> AsyncIterator[ModelEvent]: ...
    async def analyze_images(self, prompt: str, media: list[dict], **kwargs) -> Result: ...
    async def analyze_audio(self, prompt: str, media: list[dict], **kwargs) -> Result: ...
    async def analyze_video(self, prompt: str, media: list[dict], **kwargs) -> Result: ...
    async def health_check(self, **kwargs) -> dict: ...
    def capabilities(self) -> dict: ...
    async def list_models(self) -> list[dict]: ...
    async def cancel(self): ...
