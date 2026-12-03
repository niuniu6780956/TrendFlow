"""Trusted host HTTP transport. No shell, redirects, automatic retries or failover."""
import asyncio
import json
import socket
import ssl
import time
from datetime import datetime, timezone
import httpx
import jsonschema
from .types import Request, ModelEvent, CAPABILITIES
from .security import Vault, GatewayError, http_error, safe_url
from .urls import endpoint
from .adapters import payload, parse, sse, StreamParser, SUPPORT, media_kinds, at_path


def network_error(exc):
    chain = []; current = exc
    while current and current not in chain:
        chain.append(current); current = current.__cause__ or current.__context__
    if isinstance(exc, httpx.TimeoutException):
        error=GatewayError('network_timeout',retry=True)
        phase=next((name for cls,name in ((httpx.ReadTimeout,'read'),(httpx.ConnectTimeout,'connect'),
              (httpx.WriteTimeout,'write'),(httpx.PoolTimeout,'pool')) if isinstance(exc,cls)),'unknown')
        error.diagnostic.update(timeout_phase=phase,exception_chain=[type(e).__name__ for e in chain])
        return error
    if any(isinstance(e, ssl.SSLError) for e in chain): return GatewayError('tls_error')
    if any(isinstance(e, socket.gaierror) for e in chain): return GatewayError('dns_error', retry=True)
    return GatewayError('network_error', retry=True)


class HTTPModelProvider:
    def __init__(self, registry, alias, *, vault=None, transport=None, protocol=None):
        self.registry = registry; self.model = registry.models[alias]
        self.provider = registry.providers[self.model.provider]
        self.protocol = protocol or self.model.protocol or self.provider.protocol
        self.vault = vault or Vault(); self.transport = transport; self.tasks = set()

    def url(self, stream=False, discover=False):
        override = self.provider.discovery_endpoint if discover else self.model.endpoint or self.provider.endpoint
        if stream: override = self.model.stream_endpoint or self.provider.stream_endpoint or override
        return endpoint(self.provider.base_url, self.protocol, self.model.model_id, stream, override, discover)

    def _auth(self):
        auth = self.model.auth or self.provider.auth
        headers = dict(self.provider.headers); query = {}
        if self.protocol == 'anthropic': headers.setdefault('anthropic-version', '2023-06-01')
        if auth.mode != 'none':
            key = self.vault.get(self.model.credential_ref or self.provider.id)
            if not key: raise GatewayError('unconfigured_credentials')
            if not Vault.valid_key(key): raise GatewayError('invalid_credential')
            if auth.mode == 'query':
                if not auth.query.isidentifier(): raise GatewayError('invalid_auth_query')
                query[auth.query] = key
            else:
                name = {'bearer': 'Authorization', 'x-api-key': 'x-api-key', 'x-goog-api-key': 'x-goog-api-key'}.get(auth.mode, auth.header)
                import re
                if not name or not re.fullmatch(r'[A-Za-z0-9-]+', name) or name.lower() in ('host', 'content-length', 'transfer-encoding', 'connection', 'cookie'):
                    raise GatewayError('invalid_auth_header')
                prefix = 'Bearer ' if auth.mode == 'bearer' else auth.prefix
                if '\r' in prefix or '\n' in prefix: raise GatewayError('invalid_auth_header')
                headers[name] = prefix + key
        return headers, query

    def _client(self,*,read_timeout=None):
        limit=self.provider.timeout if read_timeout is None else httpx.Timeout(self.provider.timeout,read=read_timeout)
        return httpx.AsyncClient(timeout=limit, follow_redirects=False,
                                 transport=self.transport, trust_env=False)

    def _guard(self, request):
        if not self.provider.enabled: raise GatewayError('provider_disabled')
        if not request.allow_paid: raise GatewayError('paid_request_requires_authorization')
        kinds = media_kinds(request.messages)
        if kinds and not request.allow_media: raise GatewayError('media_upload_requires_authorization')
        for cap in kinds | ({'tools'} if request.tools else set()):
            if self.model.declared.get(cap) is False or cap not in SUPPORT[self.protocol]: raise GatewayError('capability_unsupported:' + cap)
        if request.schema_ and self.model.declared.get('json_schema') is False and not self.model.prompt_json:
            raise GatewayError('capability_unsupported:json_schema')

    def _record(self, status, **extra):
        key = self.registry.fingerprint(self.model.alias, self.protocol)
        previous = self.registry.state().get(key, {})
        tested = dict(previous.get('tested', {}))
        tested.update(extra.pop('tested', {}))
        self.registry.record(key,
                             {'status': status, 'observed_at': datetime.now(timezone.utc).isoformat(),
                              'model_id': self.model.model_id, 'protocol': self.protocol,
                              'endpoint': safe_url(self.url()), 'tested': tested, **extra})

    async def generate(self, request):
        self._guard(request)
        r = request.model_copy(deep=True)
        schema = r.schema_
        if schema:
            try: jsonschema.Draft202012Validator.check_schema(schema)
            except jsonschema.SchemaError: raise GatewayError('invalid_json_schema') from None
        if schema and self.model.prompt_json:
            r.schema_ = None
            instruction = 'Return only JSON matching this schema: ' + json.dumps(schema)
            r.messages.append({'role': 'user', 'content': instruction})
        body = payload(self.protocol, self.model.model_id, r, self.model.parameters, self.provider.custom)
        if self.protocol == 'chat' and self.model.chat_token_field == 'max_tokens':
            body['max_tokens'] = body.pop('max_completion_tokens')
        from .observations import request_observer
        observe=request_observer.get()
        if observe:observe(body)
        headers, query = self._auth(); started = time.monotonic(); task = asyncio.current_task(); self.tasks.add(task)
        try:
            async with (self._client() if r.read_timeout is None else self._client(read_timeout=r.read_timeout)) as client:
                response = await client.post(self.url(), headers=headers, params=query, json=body)
                from .observations import response_observer
                observer=response_observer.get()
                if observer:observer(response.status_code,response.content)
                if response.status_code >= 300: raise http_error(response)
                result = parse(self.protocol, response.json(), self.provider.custom)
                if schema:
                    if self.protocol=='gemini':
                        from .structured import gemini_json
                        result.structured=gemini_json(result.text)
                    else:result.structured=json.loads(result.text)
                    jsonschema.validate(result.structured, schema)
                result.usage['elapsed_seconds'] = time.monotonic() - started
                verified = {'text': True}
                if schema: verified['json' if self.model.prompt_json else 'json_schema'] = True
                # Transport acceptance alone cannot prove media understanding or tool correctness.
                self._record('inference_passed', usage=result.usage, tested=verified)
                return result
        except GatewayError as exc:
            self._record('failed', error=exc.diagnostic, usage=exc.usage); raise
        except httpx.HTTPError as exc:
            error = network_error(exc); self._record('failed', error=error.diagnostic); raise error from None
        except (ValueError, KeyError, IndexError, TypeError, jsonschema.ValidationError):
            self._record('failed', error={'category': 'invalid_or_incomplete_response'})
            raise GatewayError('invalid_or_incomplete_response') from None
        except asyncio.CancelledError:
            self._record('cancelled'); raise
        finally: self.tasks.discard(task)

    async def generate_text(self, prompt, **kwargs):
        return await self.generate(Request(messages=[{'role': 'user', 'content': prompt}], **kwargs))

    async def generate_structured(self, prompt, schema, **kwargs):
        return await self.generate(Request(messages=[{'role': 'user', 'content': prompt}], schema=schema, **kwargs))

    async def _media(self, kind, prompt, media, **kwargs):
        if kind not in media_kinds(media): raise GatewayError('actual_media_input_required:' + kind)
        return await self.generate(Request(messages=[{'role': 'user', 'content': [{'text': prompt}] + media}] if self.protocol == 'gemini' else
                                           [{'role': 'user', 'content': [{'type': 'text', 'text': prompt}] + media}], **kwargs))

    async def analyze_images(self, prompt, media, **kwargs): return await self._media('images', prompt, media, **kwargs)
    async def analyze_audio(self, prompt, media, **kwargs): return await self._media('audio', prompt, media, **kwargs)
    async def analyze_video(self, prompt, media, **kwargs): return await self._media('video', prompt, media, **kwargs)

    async def stream(self, request):
        self._guard(request)
        if self.protocol == 'custom': raise GatewayError('custom_stream_unsupported')
        if request.schema_: raise GatewayError('stream_schema_validation_requires_nonstream_generate')
        body = payload(self.protocol, self.model.model_id, request, self.model.parameters, self.provider.custom)
        if self.protocol == 'chat' and self.model.chat_token_field == 'max_tokens':
            body['max_tokens'] = body.pop('max_completion_tokens')
        if self.protocol != 'gemini': body['stream'] = True
        if self.protocol == 'chat': body['stream_options'] = {'include_usage': True}
        headers, query = self._auth()
        if self.protocol == 'gemini': query['alt'] = 'sse'
        parser = StreamParser(self.protocol); task = asyncio.current_task(); self.tasks.add(task)
        started = time.monotonic(); tokens = {}; completed = False
        try:
            async with self._client() as client:
                async with client.stream('POST', self.url(stream=True), headers=headers, params=query, json=body) as response:
                    if response.status_code >= 300:
                        await response.aread(); raise http_error(response)
                    async for event, data in sse(response):
                        for item in parser.feed(event, data):
                            if item.type == 'usage': tokens.update(item.data)
                            if item.type == 'completed': completed = True
                            else: yield item
                    for item in parser.finish():
                        if item.type == 'completed': completed = True
            if not completed: raise GatewayError('stream_interrupted')
            tokens['elapsed_seconds'] = time.monotonic() - started
            self._record('stream_passed', usage=tokens, tested={'stream': True})
            yield ModelEvent(type='completed')
        except GatewayError as exc:
            self._record('failed', error=exc.diagnostic); yield ModelEvent(type='error', data=exc.diagnostic)
        except httpx.HTTPError as exc:
            error = network_error(exc); self._record('failed', error=error.diagnostic); yield ModelEvent(type='error', data=error.diagnostic)
        except (ValueError, KeyError, TypeError, IndexError):
            error = GatewayError('invalid_stream_response'); self._record('failed', error=error.diagnostic)
            yield ModelEvent(type='error', data=error.diagnostic)
        except asyncio.CancelledError:
            self._record('cancelled'); raise
        finally: self.tasks.discard(task)

    async def list_models(self):
        if not self.provider.enabled: raise GatewayError('provider_disabled')
        headers, query = self._auth(); found = []; seen = set()
        try:
            async with self._client() as client:
                for _ in range(20):
                    response = await client.get(self.url(discover=True), headers=headers, params=query)
                    if response.status_code >= 300: raise http_error(response)
                    data = response.json()
                    rows = at_path(data, self.provider.custom.get('discovery_list_path', 'data')) if self.protocol == 'custom' else data.get('models' if self.protocol == 'gemini' else 'data', [])
                    for row in rows:
                        ident = row.get(self.provider.custom.get('discovery_id_field', 'id')) if self.protocol == 'custom' else row.get('id', row.get('name'))
                        if ident: found.append({'model_id': ident.removeprefix('models/'), 'display_name': row.get('displayName', row.get('display_name', ident)), 'inference_status': 'untested'})
                    token = data.get('nextPageToken') if self.protocol == 'gemini' else data.get('last_id') if data.get('has_more') else None
                    if not token: return found
                    if token in seen: raise GatewayError('discovery_pagination_loop')
                    seen.add(token); query['pageToken' if self.protocol == 'gemini' else 'after_id'] = token
                raise GatewayError('discovery_page_limit')
        except httpx.HTTPError as exc: raise network_error(exc) from None
        except (ValueError, KeyError, TypeError): raise GatewayError('invalid_discovery_response') from None

    def capabilities(self):
        state = self.registry.state().get(self.registry.fingerprint(self.model.alias, self.protocol), {})
        tested = self.registry.tested_capabilities(self.model.alias, self.protocol, state)
        return {'alias': self.model.alias, 'model_id': self.model.model_id, 'provider': self.provider.id,
                'protocol': self.protocol, 'endpoint': safe_url(self.url()),
                'adapter_support': sorted(SUPPORT[self.protocol]), 'declared': self.model.declared,
                'tested': {c: tested.get(c, 'unknown') for c in CAPABILITIES},
                'last_connection': state or {'status': 'unconfigured' if (self.model.auth or self.provider.auth).mode != 'none' and not self.vault.get(self.model.credential_ref or self.provider.id) else 'untested'}}

    async def health_check(self, *, allow_paid=False):
        await self.generate_text('Reply exactly OK.', allow_paid=allow_paid, max_tokens=16)
        return self.capabilities()

    async def cancel(self):
        for task in list(self.tasks):
            if task is not asyncio.current_task(): task.cancel()


class AgentRouter:
    def __init__(self, registry, *, bindings=None, existing_executor=None, **provider_options):
        self.registry = registry; self.bindings = bindings or {}; self.options = provider_options; self.instances = {}
        if existing_executor is not None:
            from .executor import CodexProvider
            self.bindings = dict(self.bindings, existing_codex=CodexProvider(existing_executor))

    def provider(self, alias):
        if alias in self.bindings: return self.bindings[alias]
        if alias == 'existing_codex': raise GatewayError('existing_codex_requires_authorized_executor')
        if alias not in self.registry.models: raise GatewayError('unknown_local_alias')
        key = self.registry.fingerprint(alias)
        if key not in self.instances: self.instances[key] = HTTPModelProvider(self.registry, alias, **self.options)
        return self.instances[key]

    async def generate_text(self, alias, prompt, **kwargs):
        # Fallback metadata is intentionally never acted upon in V0.5.5-A.
        return await self.provider(alias).generate_text(prompt, **kwargs)

    async def generate(self, alias, request):
        """Validated native request used by independent role execution."""
        provider = self.provider(alias)
        if not hasattr(provider, 'generate'): raise GatewayError('provider_request_contract_unsupported')
        return await provider.generate(request)

    async def detect_protocol(self, alias, candidates, *, max_requests, allow_paid=False):
        if not allow_paid or not 1 <= max_requests <= 5: raise GatewayError('explicit_probe_budget_required')
        if not candidates or len(candidates) > max_requests or len(set(candidates)) != len(candidates): raise GatewayError('invalid_probe_budget')
        if any(p not in ('chat', 'responses', 'anthropic', 'gemini') for p in candidates): raise GatewayError('unsupported_probe_protocol')
        m = self.registry.models[alias]; p = self.registry.providers[m.provider]
        if m.endpoint or p.endpoint: raise GatewayError('auto_probe_requires_protocol_endpoints_without_override')
        results = []
        for protocol in candidates:
            cache_key = 'probe:' + self.registry.fingerprint(alias, protocol)
            cached = self.registry.state().get(cache_key)
            if cached:
                results.append(dict(cached, cached=True)); continue
            provider = HTTPModelProvider(self.registry, alias, protocol=protocol, **self.options)
            try:
                await provider.generate_text('Reply OK.', allow_paid=True, max_tokens=8)
                row = {'protocol': protocol, 'status': 'passed'}
            except GatewayError as exc: row = {'protocol': protocol, 'status': 'failed', 'error': exc.diagnostic}
            self.registry.record(cache_key, row); results.append(row)
        return results
