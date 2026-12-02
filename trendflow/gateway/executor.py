"""Wrap an already-authorized Codex executor; never alter its launch/auth/sandbox."""
from .types import Result, ModelEvent
from .security import GatewayError


class CodexProvider:
    def __init__(self, executor): self.executor = executor

    async def generate_text(self, prompt, **kwargs):
        if kwargs: raise GatewayError('codex_wrapper_unsupported_options')
        result = await self.executor.run(prompt)
        return Result(text=result['text'], usage=result.get('usage') or {})

    async def generate_structured(self, prompt, schema, **kwargs):
        raise GatewayError('codex_wrapper_structured_not_enabled')

    async def stream(self, request):
        yield ModelEvent(type='error', data={'category': 'codex_wrapper_stream_not_enabled'})

    async def analyze_images(self, prompt, media, **kwargs): raise GatewayError('use_existing_codex_image_path_validation')
    async def analyze_audio(self, prompt, media, **kwargs): raise GatewayError('capability_unsupported:audio')
    async def analyze_video(self, prompt, media, **kwargs): raise GatewayError('capability_unsupported:video')
    async def health_check(self, **kwargs): return {'status': 'existing_executor_managed'}
    def capabilities(self): return {'text': True, 'authentication': 'existing_executor', 'isolation': 'existing_executor'}
    async def list_models(self): raise GatewayError('existing_executor_model_discovery_not_enabled')
    async def cancel(self): await self.executor.interrupt()


class AuthorizedSDKProvider:
    """Binding point for legitimate SDK/CLI wrappers supplied by the host application.

    The binding must implement ModelProvider. This gateway neither searches for other
    applications' credentials nor accepts executable commands from configuration.
    """
    def __init__(self, provider): self.provider = provider
    def __getattr__(self, name): return getattr(self.provider, name)
