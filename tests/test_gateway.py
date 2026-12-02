"""Offline protocol acceptance. No external endpoints or paid requests."""
import asyncio
import json
from types import SimpleNamespace
import httpx
import pytest
from trendflow.gateway import Registry, ProviderConfig, ModelConfig, Request, HTTPModelProvider, AgentRouter, CodexProvider
from trendflow.gateway.types import Auth
from trendflow.gateway.urls import endpoint
from trendflow.gateway.security import GatewayError, nonsecret, checked_url, safe_url, http_error, Vault
from trendflow.gateway.adapters import payload, parse, StreamParser
from trendflow.gateway.cli import verify_capability


def run(coro): return asyncio.run(coro)


@pytest.fixture
def registry(tmp_path):
    r = Registry(tmp_path)
    r.providers['relay'] = ProviderConfig(id='relay', base_url='https://relay.invalid/prefix/v1', auth=Auth(mode='bearer'))
    r.models['local'] = ModelConfig(alias='local', model_id='actual-user-model', provider='relay')
    r.save(); return r


def provider(registry, handler, protocol='chat'):
    registry.models['local'].protocol = protocol
    return HTTPModelProvider(registry, 'local', transport=httpx.MockTransport(handler), vault=SimpleNamespace(get=lambda ref: 'test-secret-only'))


def response(protocol, text='OK'):
    return {
        'chat': {'choices': [{'message': {'content': text}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 2, 'completion_tokens': 1}},
        'responses': {'status': 'completed', 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': text}]}]},
        'anthropic': {'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': text}]},
        'gemini': {'candidates': [{'content': {'parts': [{'text': text}]}, 'finishReason': 'STOP'}]},
        'custom': {'answer': {'value': text}},
    }[protocol]


@pytest.mark.parametrize('base', ['https://yucloud.zhixu-ai.cn', 'https://yucloud.zhixu-ai.cn/v1', 'https://yucloud.zhixu-ai.cn/v1/', 'https://yucloud.zhixu-ai.cn/v1/chat/completions', 'https://yucloud.zhixu-ai.cn/v1/responses', 'https://yucloud.zhixu-ai.cn/v1/messages'])
@pytest.mark.parametrize('protocol,suffix', [('chat', 'chat/completions'), ('responses', 'responses'), ('anthropic', 'messages')])
def test_url_normalization(base, protocol, suffix):
    assert endpoint(base, protocol) == 'https://yucloud.zhixu-ai.cn/v1/' + suffix


def test_urls_keep_prefix_and_gemini_version():
    assert endpoint('https://relay.invalid/gateway/team/v1/messages', 'responses') == 'https://relay.invalid/gateway/team/v1/responses'
    assert endpoint('https://relay.invalid/gateway/v1beta/models/m:generateContent', 'gemini', 'models/next', True) == 'https://relay.invalid/gateway/v1beta/models/next:streamGenerateContent'
    assert endpoint('https://relay.invalid', 'custom', override='https://relay.invalid/special') == 'https://relay.invalid/special'
    assert endpoint('https://relay.invalid/v1beta', 'gemini', discover=True) == 'https://relay.invalid/v1beta/models'


@pytest.mark.parametrize('url', ['https://user:pass@x.invalid', 'https://x.invalid?key=secret', 'file:///a', 'http://x.invalid', 'https://x.invalid/#key'])
def test_reject_unsafe_urls(url):
    with pytest.raises(ValueError): checked_url(url)


@pytest.mark.parametrize('protocol', ['chat', 'responses', 'anthropic', 'gemini', 'custom'])
def test_roundtrip_protocols(registry, protocol):
    seen = []
    def handler(req):
        seen.append(json.loads(req.content)); assert req.headers['Authorization'] == 'Bearer test-secret-only'
        return httpx.Response(200, json=response(protocol))
    if protocol == 'custom':
        registry.providers['relay'].endpoint = 'https://relay.invalid/ask'
        registry.providers['relay'].custom = {'request_fields': {'model': 'engine', 'messages': 'conversation'}, 'response_text_path': 'answer.value'}
    p = provider(registry, handler, protocol)
    result = run(p.generate_text('hello', allow_paid=True, system='Be brief'))
    assert result.text == 'OK'; assert result.usage['cost'] is None
    assert 'test-secret-only' not in json.dumps(registry.state())
    if protocol == 'responses': assert 'input' in seen[0] and 'messages' not in seen[0]
    if protocol == 'anthropic': assert seen[0]['system'] == 'Be brief'
    if protocol == 'gemini': assert 'contents' in seen[0] and 'systemInstruction' in seen[0]


@pytest.mark.parametrize('mode,name', [('bearer', 'Authorization'), ('x-api-key', 'x-api-key'), ('x-goog-api-key', 'x-goog-api-key'), ('header', 'X-Relay-Token'), ('query', None), ('none', None)])
def test_auth_modes(registry, mode, name):
    registry.providers['relay'].auth = Auth(mode=mode, header='X-Relay-Token')
    def handler(req):
        if name: assert 'test-secret-only' in req.headers[name]
        elif mode == 'query': assert req.url.params['key'] == 'test-secret-only'
        else: assert 'authorization' not in req.headers
        return httpx.Response(200, json=response('chat'))
    run(provider(registry, handler).generate_text('hello', allow_paid=True))


def test_no_redirect_or_secret_error_echo(registry):
    seen = []
    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(302, headers={'location': 'https://attacker.invalid'}, text='test-secret-only')
    with pytest.raises(GatewayError) as err: run(provider(registry, handler).generate_text('hi', allow_paid=True))
    assert len(seen) == 1; assert 'test-secret-only' not in str(err.value)
    assert 'test-secret-only' not in json.dumps(registry.state())


def test_authorization_and_capability_gates(registry):
    p = provider(registry, lambda _: pytest.fail('must not send'))
    with pytest.raises(GatewayError, match='paid_request'): run(p.generate_text('hi'))
    with pytest.raises(GatewayError, match='media_upload'): run(p.generate(Request(messages=[{'role': 'user', 'content': [{'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,YQ=='}}]}], allow_paid=True)))
    registry.providers['relay'].enabled = False
    with pytest.raises(GatewayError, match='disabled'): run(p.generate_text('hi', allow_paid=True))


def test_native_media_and_no_fake_video(registry):
    p = provider(registry, lambda _: httpx.Response(200, json=response('gemini')), 'gemini')
    media = [{'inlineData': {'mimeType': 'video/mp4', 'data': 'YQ=='}}]
    result = run(p.analyze_video('Describe', media, allow_paid=True, allow_media=True))
    assert result.text == 'OK'
    assert p.capabilities()['tested']['video'] == 'unknown'
    with pytest.raises(GatewayError, match='actual_media'): run(p.analyze_video('Describe', [{'inlineData': {'mimeType': 'image/png', 'data': 'YQ=='}}], allow_paid=True, allow_media=True))
    with pytest.raises(GatewayError, match='unsupported'): run(provider(registry, lambda _: pytest.fail(), 'chat').analyze_video('Describe', media, allow_paid=True, allow_media=True))


def test_independent_media_fixture(registry):
    p = provider(registry, lambda _: httpx.Response(200, json=response('gemini', '00:02 blue car')), 'gemini')
    fixture = {'capability': 'video_timestamps', 'request': {'messages': [{'role': 'user', 'content': [{'inlineData': {'mimeType': 'video/mp4', 'data': 'YQ=='}}]}]}, 'expected_contains': ['00:02', 'blue car']}
    assert run(verify_capability(p, fixture, allow_paid=True, allow_media=True))['passed']
    assert p.capabilities()['tested']['video_timestamps'] is True


@pytest.mark.parametrize('protocol', ['chat', 'responses', 'gemini', 'anthropic'])
def test_schema_and_whitelisted_parameters(registry, protocol):
    p = provider(registry, lambda _: httpx.Response(200, json=response(protocol, '{"count":2}')), protocol)
    if protocol == 'anthropic': registry.models['local'].prompt_json = True
    schema = {'type': 'object', 'properties': {'count': {'type': 'integer'}}, 'required': ['count']}
    assert run(p.generate_structured('count', schema, allow_paid=True)).structured == {'count': 2}
    with pytest.raises(GatewayError, match='parameter_not_allowed'):
        run(p.generate_text('hi', allow_paid=True, parameters={'arbitrary_shell': 'cmd'}))
    with pytest.raises(GatewayError, match='invalid_or_incomplete'):
        run(p.generate_structured('count', {'type': 'array'}, allow_paid=True))


@pytest.mark.parametrize('protocol', ['chat', 'responses', 'anthropic', 'gemini'])
def test_tool_result_roundtrip(protocol):
    request = Request(messages=[{'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c1', 'function': {'name': 'weather', 'arguments': '{"city":"X"}'}}]}, {'role': 'tool', 'name': 'weather', 'tool_call_id': 'c1', 'content': 'sunny'}])
    body = payload(protocol, 'm', request)
    assert 'weather' in json.dumps(body) and 'sunny' in json.dumps(body)


def frames(protocol):
    return {
        'chat': [{'choices': [{'delta': {'content': 'hello'}, 'finish_reason': None}]}, {'choices': [{'delta': {}, 'finish_reason': 'stop'}]}, '[DONE]'],
        'responses': [{'type': 'response.output_text.delta', 'delta': 'hello'}, {'type': 'response.completed', 'response': {'status': 'completed', 'usage': {}}}],
        'anthropic': [{'type': 'message_start', 'message': {'usage': {'input_tokens': 2}}}, {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'hello'}}, {'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}, 'usage': {'output_tokens': 1}}, {'type': 'message_stop'}],
        'gemini': [{'candidates': [{'content': {'parts': [{'text': 'hello'}]}}]}, {'candidates': [{'content': {'parts': []}, 'finishReason': 'STOP'}], 'usageMetadata': {'promptTokenCount': 2}}],
    }[protocol]


class Chunks(httpx.AsyncByteStream):
    def __init__(self, data, truncate=False): self.data = data; self.truncate = truncate
    async def __aiter__(self):
        for i in range(0, len(self.data), 3): yield self.data[i:i+3]
        if self.truncate: raise httpx.ReadError('secret upstream message')


@pytest.mark.parametrize('protocol', ['chat', 'responses', 'anthropic', 'gemini'])
@pytest.mark.parametrize('broken', [False, True])
def test_fragmented_sse_and_interruption(registry, protocol, broken):
    data = b''.join(('data: ' + (x if isinstance(x, str) else json.dumps(x)) + '\r\n\r\n').encode() for x in frames(protocol))
    def handler(req): return httpx.Response(200, stream=Chunks(data, broken), headers={'content-type': 'text/event-stream'})
    async def check(): return [e async for e in provider(registry, handler, protocol).stream(Request(messages=[{'role': 'user', 'content': 'hi'}], allow_paid=True))]
    events = run(check()); types = [e.type for e in events]
    assert 'text_delta' in types
    assert ('completed' in types) is not broken
    assert ('error' in types) is broken


@pytest.mark.parametrize('protocol', ['chat', 'responses', 'anthropic', 'gemini'])
def test_unfinished_stream_and_nonstream_rejected(protocol):
    parser = StreamParser(protocol)
    with pytest.raises(GatewayError): parser.finish()
    d = response(protocol)
    if protocol == 'chat': d['choices'][0]['finish_reason'] = 'length'
    if protocol == 'responses': d['status'] = 'incomplete'
    if protocol == 'anthropic': d['stop_reason'] = 'max_tokens'
    if protocol == 'gemini': d['candidates'][0]['finishReason'] = 'MAX_TOKENS'
    with pytest.raises(GatewayError): parse(protocol, d)


def test_stream_tool_json_accumulation():
    p = StreamParser('chat'); events = []
    for args, finish in [('{"n":', None), ('2}', 'tool_calls')]:
        events += p.feed('', json.dumps({'choices': [{'delta': {'tool_calls': [{'index': 0, 'function': {'arguments': args}}]}, 'finish_reason': finish}]}))
    assert next(x for x in events if x.type == 'tool_call_completed').data['arguments'] == '{"n":2}'
    assert p.feed('', '[DONE]')[-1].type == 'completed'


@pytest.mark.parametrize('status,body,category', [(400, 'unsupported parameter', 'protocol_or_capability_unsupported'), (401, '', 'authentication'), (403, '', 'access_restricted'), (404, 'model not found', 'model_resource_missing'), (429, 'quota exceeded', 'quota_exhausted'), (503, 'No available accounts secret', 'upstream_no_available_accounts'), (500, '', 'upstream_failure'), (502, '', 'upstream_failure')])
def test_errors(status, body, category):
    e = http_error(httpx.Response(status, text=body, headers={'x-request-id': 'safe-id'}))
    assert e.diagnostic['category'] == category
    assert e.diagnostic['request_id'] == 'safe-id'
    assert 'secret' not in str(e)


def test_registry_override_and_shared_vault(registry):
    registry.models['media'] = ModelConfig(alias='media', model_id='actual-user-model', provider='relay', protocol='gemini')
    registry.save(); r = Registry(registry.root)
    assert HTTPModelProvider(r, 'local').protocol == 'chat'
    assert HTTPModelProvider(r, 'media').protocol == 'gemini'
    del r.models['local']; r.save()
    assert r.providers['relay'].id == 'relay'
    assert Registry(registry.root).models['media'].model_id == 'actual-user-model'


def test_discovery_not_inference(registry):
    p = provider(registry, lambda _: httpx.Response(200, json={'data': [{'id': 'real-discovered'}]}))
    assert run(p.list_models())[0] == {'model_id': 'real-discovered', 'display_name': 'real-discovered', 'inference_status': 'untested'}
    assert p.capabilities()['tested']['text'] == 'unknown'


def test_probe_budget_cache_and_no_implicit_protocol_switch(registry):
    seen = []
    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(200, json=response('responses' if req.url.path.endswith('responses') else 'chat'))
    router = AgentRouter(registry, vault=SimpleNamespace(get=lambda _: 'test'), transport=httpx.MockTransport(handler))
    with pytest.raises(GatewayError): run(router.detect_protocol('local', ['chat'], max_requests=1))
    with pytest.raises(GatewayError): run(router.detect_protocol('local', ['chat', 'responses'], max_requests=1, allow_paid=True))
    for _ in range(2): assert all(x['status'] == 'passed' for x in run(router.detect_protocol('local', ['chat', 'responses'], max_requests=2, allow_paid=True)))
    assert len(seen) == 2
    assert registry.models['local'].protocol is None


def test_no_fallback(registry):
    registry.models['backup'] = ModelConfig(alias='backup', model_id='expensive', provider='relay')
    registry.models['local'].fallback = 'backup'; calls = []
    def handler(req): calls.append(req); return httpx.Response(503)
    router = AgentRouter(registry, vault=SimpleNamespace(get=lambda _: 'test'), transport=httpx.MockTransport(handler))
    with pytest.raises(GatewayError): run(router.generate_text('local', 'hi', allow_paid=True))
    assert len(calls) == 1


def test_import_ignores_credentials(registry, tmp_path):
    path = tmp_path / 'cc.json'
    path.write_text(json.dumps({'providers': {'imported': {'name': 'Imported', 'settingsConfig': {'env': {'ANTHROPIC_BASE_URL': 'https://relay.invalid', 'ANTHROPIC_AUTH_TOKEN': 'private-key'}}}}}))
    registry.import_cc_switch(path)
    assert 'private-key' not in (registry.root / 'providers.yaml').read_text()
    for secret in ({'api_key': 'x'}, {'Authorization': 'x'}, {'nested': {'password': 'x'}}):
        with pytest.raises(ValueError): nonsecret(secret)


def test_custom_no_eval_and_vault_header_safety(registry):
    p = provider(registry, lambda _: pytest.fail(), 'custom')
    registry.providers['relay'].endpoint = 'https://relay.invalid/custom'
    registry.providers['relay'].custom = {'python': 'print(1)'}
    with pytest.raises(GatewayError): run(p.generate_text('hi', allow_paid=True))
    registry.providers['relay'].custom = {}
    registry.models['local'].auth = Auth(mode='header', header='Host')
    with pytest.raises(GatewayError): run(p.generate_text('hi', allow_paid=True))
    assert 'topsecret' not in safe_url('https://relay.invalid/v1?key=topsecret')


def test_codex_wrapper_keeps_executor_contract():
    calls = []
    class Executor:
        async def run(self, prompt): calls.append(prompt); return {'text': 'real executor result', 'usage': {'input_tokens': 1}}
        async def interrupt(self): calls.append('interrupt')
    p = CodexProvider(Executor())
    assert run(p.generate_text('hello')).text == 'real executor result'
    run(p.cancel()); assert calls == ['hello', 'interrupt']


def test_real_local_http_server_all_protocols(registry):
    from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
    from threading import Thread
    active = {'protocol': 'chat', 'stream': False}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers()
            self.wfile.write(json.dumps({'data': [{'id': 'local-fixture'}]}).encode())
        def do_POST(self):
            json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream' if active['stream'] else 'application/json'); self.end_headers()
            if active['stream']:
                for frame in frames(active['protocol']):
                    body = ('data: ' + (frame if isinstance(frame, str) else json.dumps(frame)) + '\n\n').encode()
                    for i in range(0, len(body), 5): self.wfile.write(body[i:i+5]); self.wfile.flush()
            else: self.wfile.write(json.dumps(response(active['protocol'])).encode())
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler); thread = Thread(target=server.serve_forever, daemon=True); thread.start()
    registry.providers['relay'].base_url = f'http://127.0.0.1:{server.server_port}'
    try:
        for protocol in ('chat', 'responses', 'anthropic', 'gemini', 'custom'):
            active.update(protocol=protocol, stream=False)
            registry.models['local'].protocol = protocol
            if protocol == 'custom':
                registry.models['local'].endpoint = registry.providers['relay'].base_url + '/custom'
                registry.providers['relay'].custom = {'response_text_path': 'answer.value'}
            p = HTTPModelProvider(registry, 'local', vault=SimpleNamespace(get=lambda _: 'test'))
            assert run(p.generate_text('hi', allow_paid=True)).text == 'OK'
            if protocol != 'custom':
                active['stream'] = True
                async def collect(): return [e.type async for e in p.stream(Request(messages=[{'role': 'user', 'content': 'hi'}], allow_paid=True))]
                assert run(collect())[-1] == 'completed'
    finally: server.shutdown(); server.server_close(); thread.join(timeout=3)


@pytest.mark.parametrize('protocol', ['responses', 'anthropic', 'gemini'])
def test_native_tool_streams(protocol):
    p = StreamParser(protocol)
    raw = {
        'responses': [{'type': 'response.function_call_arguments.delta', 'delta': '{"x":1}'}, {'type': 'response.output_item.done', 'item': {'type': 'function_call', 'name': 'f', 'arguments': '{"x":1}', 'call_id': 'c'}}],
        'anthropic': [{'type': 'content_block_start', 'index': 0, 'content_block': {'type': 'tool_use', 'name': 'f', 'id': 'c', 'input': {}}}, {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'input_json_delta', 'partial_json': '{"x":'}}, {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'input_json_delta', 'partial_json': '1}'}}, {'type': 'content_block_stop', 'index': 0}],
        'gemini': [{'candidates': [{'content': {'parts': [{'functionCall': {'name': 'f', 'args': {'x': 1}}}]}}]}],
    }[protocol]
    events = [e for d in raw for e in p.feed('', json.dumps(d))]
    assert sum(e.type == 'tool_call_completed' for e in events) == 1
    if protocol != 'gemini': assert any(e.type == 'tool_call_delta' for e in events)


def test_vault_unicode_roundtrip_and_missing(monkeypatch):
    import sys
    import trendflow.gateway.security as security
    stored = {}
    def read(*args): return {'CredentialBlob': stored['CredentialBlob'].encode('utf-16-le')}
    fake = SimpleNamespace(CRED_TYPE_GENERIC=1, CRED_PERSIST_LOCAL_MACHINE=2, CredWrite=lambda row, flags: stored.update(row), CredRead=read)
    monkeypatch.setitem(sys.modules, 'win32cred', fake); monkeypatch.setattr(security.os, 'name', 'nt')
    vault = Vault(); vault.set('relay', '  vault-only  ')
    assert stored['TargetName'] == 'TrendFlow/Gateway/relay'
    assert vault.get('relay') == 'vault-only'


def test_cancel_and_router_stable_instance(registry):
    started = asyncio.Event()
    async def handler(req):
        started.set(); await asyncio.Event().wait()
    router = AgentRouter(registry, transport=httpx.MockTransport(handler), vault=SimpleNamespace(get=lambda _: 'test'))
    assert router.provider('local') is router.provider('local')
    async def check():
        task = asyncio.create_task(router.generate_text('local', 'hi', allow_paid=True))
        await started.wait(); await router.provider('local').cancel()
        with pytest.raises(asyncio.CancelledError): await task
    run(check())
    assert next(iter(registry.state().values()))['status'] == 'cancelled'


@pytest.mark.parametrize('kind,category', [('timeout', 'network_timeout'), ('dns', 'dns_error'), ('tls', 'tls_error')])
def test_network_error_categories(registry, kind, category):
    import socket
    import ssl
    def handler(req):
        if kind == 'timeout': raise httpx.ReadTimeout('private diagnostic')
        try:
            if kind == 'dns': raise socket.gaierror('private diagnostic')
            raise ssl.SSLError('private diagnostic')
        except OSError as cause: raise httpx.ConnectError('private diagnostic') from cause
    with pytest.raises(GatewayError, match=category): run(provider(registry, handler).generate_text('hi', allow_paid=True))
    assert 'private diagnostic' not in json.dumps(registry.state())


def test_cli_management_and_nonsecret_export(tmp_path):
    import argparse
    from trendflow.gateway.cli import add_parser, run as cli_run
    parser = argparse.ArgumentParser(); add_parser(parser.add_subparsers(dest='action'))
    config = tmp_path / 'configuration'; path = tmp_path / 'provider.json'
    path.write_text(json.dumps({'id': 'p', 'base_url': 'https://relay.invalid'}))
    def cli(*args): return run(cli_run(parser.parse_args(list(args))))
    assert cli('provider', '--config-dir', str(config), 'add', str(path)) == {'saved': 'p'}
    path.write_text(json.dumps({'alias': 'm', 'provider': 'p', 'model_id': 'user-supplied'}))
    cli('model', '--config-dir', str(config), 'add', str(path))
    assert cli('model', '--config-dir', str(config), 'list')[0]['model_id'] == 'user-supplied'
    with pytest.raises(ValueError): cli('provider', '--config-dir', str(config), 'remove', 'p')
    cli('model', '--config-dir', str(config), 'export', str(tmp_path / 'export'))
    assert Registry(tmp_path / 'export').models['m'].provider == 'p'
    cli('model', '--config-dir', str(config), 'remove', 'm')
    cli('provider', '--config-dir', str(config), 'remove', 'p')


@pytest.mark.parametrize('model_id', ['gpt-fixture', 'claude-fixture', 'gemini-fixture', 'deepseek-fixture', 'unknown-fixture'])
def test_model_family_never_selects_protocol(registry, model_id):
    registry.models['local'].model_id = model_id
    p = provider(registry, lambda _: httpx.Response(200, json=response('responses')), 'responses')
    assert run(p.generate_text('hi', allow_paid=True)).text == 'OK'
    assert p.protocol == 'responses'


def test_legacy_chat_token_field_and_request_id_echo(registry):
    registry.models['local'].chat_token_field = 'max_tokens'
    def handler(req):
        assert json.loads(req.content)['max_tokens'] == 16
        assert 'max_completion_tokens' not in json.loads(req.content)
        return httpx.Response(401, text='test-secret-only', headers={'x-request-id': 'test-secret-only'})
    with pytest.raises(GatewayError) as error: run(provider(registry, handler).generate_text('hi', allow_paid=True, max_tokens=16))
    assert error.value.diagnostic['request_id'] is None
    assert 'test-secret-only' not in json.dumps(registry.state())


def test_invalid_tool_parameters_never_pass(registry):
    body = {'choices': [{'finish_reason': 'tool_calls', 'message': {'tool_calls': [{'id': 'c', 'function': {'name': 'f', 'arguments': 'not-json'}}]}}]}
    with pytest.raises(GatewayError, match='invalid_or_incomplete'):
        run(provider(registry, lambda _: httpx.Response(200, json=body)).generate_text('hi', allow_paid=True))


def test_incomplete_response_retains_safe_usage_and_finish_reason(registry):
    body={'choices':[{'finish_reason':'length','message':{'content':'partial'}}],
          'usage':{'prompt_tokens':12,'completion_tokens':64}}
    with pytest.raises(GatewayError) as error:run(provider(registry,lambda _:httpx.Response(200,json=body)).generate_text('hi',allow_paid=True))
    assert error.value.diagnostic['finish_reason']=='length'
    assert error.value.usage['input_tokens']==12 and error.value.usage['output_tokens']==64
    assert 'partial' not in json.dumps(registry.state())


def test_usage_counters_cannot_echo_secrets():
    from trendflow.gateway.adapters import usage
    result=usage({'prompt_tokens':'private-key','completion_tokens':float('nan'),'prompt_tokens_details':None},'chat')
    assert result['input_tokens'] is None and result['output_tokens'] is None
    assert 'private-key' not in json.dumps(result)
