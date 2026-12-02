"""Offline acceptance of interactive setup and separately authorized live-test orchestration."""
import asyncio
import json
from types import SimpleNamespace
import httpx
import pytest
from trendflow.gateway import Registry, ProviderConfig, ModelConfig, HTTPModelProvider, AgentRouter
from trendflow.gateway.types import Auth
from trendflow.gateway.live import LiveRunner, TEXT_TESTS, generate_report, scrub
from trendflow.gateway.media import matches, load_fixture, media_request, digest
from trendflow.gateway.wizard import Wizard
from trendflow.gateway.security import GatewayError


@pytest.fixture
def setup(tmp_path):
    registry = Registry(tmp_path / 'config')
    registry.providers['relay'] = ProviderConfig(id='relay', alias='测试中转站', base_url='https://relay.invalid')
    registry.models['gemini_writer'] = ModelConfig(alias='gemini_writer', model_id='user-confirmed-model', provider='relay')
    registry.save(); return registry, tmp_path / 'reports'


def runner(setup, handler, protocol='chat'):
    registry, reports = setup; registry.models['gemini_writer'].protocol = protocol
    def factory(alias): return HTTPModelProvider(registry, alias, vault=SimpleNamespace(get=lambda _: 'private-unit-key'), transport=httpx.MockTransport(handler))
    return LiveRunner(registry, reports, provider_factory=factory, evidence_source='mock')


@pytest.mark.parametrize('kind', TEXT_TESTS)
def test_each_case_requires_separate_authorization(setup, kind):
    seen = []
    test = runner(setup, lambda _: pytest.fail('must never send'))
    result = asyncio.run(test.test('gemini_writer', kind, lambda plan: seen.append(plan) or False))
    assert result['status'] == 'unauthorized' and result['calls_started'] == 0
    assert len(seen) == 1 and seen[0]['calls_planned'] == 1
    assert seen[0]['max_output_tokens'] <= 128
    assert 'private-unit-key' not in json.dumps(seen)


@pytest.mark.parametrize('kind', TEXT_TESTS)
def test_real_orchestration_with_offline_transport(setup, kind):
    seen = []
    def handler(req):
        body = json.loads(req.content); seen.append(body)
        messages = body['messages']
        if kind in ('text', 'stream'): answer = '5'
        elif kind == 'multi_turn': answer = messages[0]['content'].split(': ')[1]
        elif kind == 'system': answer = messages[0]['content'].split()[-1]
        else: answer = '{"answer":7}'
        if kind == 'stream':
            return httpx.Response(200, text='data: ' + json.dumps({'choices': [{'delta': {'content': answer}, 'finish_reason': None}]}) + '\n\ndata: ' + json.dumps({'choices': [{'delta': {}, 'finish_reason': 'stop'}]}) + '\n\ndata: [DONE]\n\n')
        return httpx.Response(200, json={'choices': [{'message': {'content': answer}, 'finish_reason': 'stop'}], 'usage': {'prompt_tokens': 12, 'completion_tokens': 4}})
    test = runner(setup, handler)
    result = asyncio.run(test.test('gemini_writer', kind, lambda plan: True))
    assert result['status'] == 'passed' and len(seen) == 1
    assert result['evidence_source'] == 'mock'
    # Mock evidence never certifies the user's real model.
    assert generate_report(*setup)['models'][1]['capabilities'][kind] == 'not_tested'


def test_missing_configuration_or_credentials_never_prompts_or_sends(setup):
    test = runner(setup, lambda _: pytest.fail())
    result = asyncio.run(test.test('claude_director', 'text', lambda _: pytest.fail()))
    assert result['status'] == 'not_configured'
    test.factory = lambda alias: HTTPModelProvider(setup[0], alias, vault=SimpleNamespace(get=lambda _: None))
    result = asyncio.run(test.test('gemini_writer', 'text', lambda _: pytest.fail()))
    assert result['status'] == 'not_configured'


def test_failures_and_no_retries(setup):
    requests = []
    def handler(req): requests.append(req); return httpx.Response(503, text='No available accounts private-unit-key')
    test = runner(setup, handler)
    row = asyncio.run(test.test('gemini_writer', 'text', lambda _: True))
    assert row['status'] == 'failed' and len(requests) == 1
    assert row['error']['category'] == 'upstream_no_available_accounts'
    assert 'private-unit-key' not in ''.join(p.read_text() for p in (setup[1] / 'runs').glob('*.json'))


def test_response_credential_redaction(setup):
    test = runner(setup, lambda _: httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': 'private-unit-key Bearer accidental-secret sk-abcdefghijklmnop'}}]}))
    row = asyncio.run(test.test('gemini_writer', 'text', lambda _: True))
    assert row['status'] == 'failed_expectation'
    assert 'private-unit-key' not in json.dumps(row) and 'accidental-secret' not in json.dumps(row)


def test_unsupported_protocol_not_uploaded(setup, tmp_path):
    path = tmp_path / 'v.mp4'; path.write_bytes(b'offline-fixture')
    fixture = {'path': str(path), 'mime': 'video/mp4', 'sha256': digest(path), 'bytes': path.stat().st_size, 'expected': {'spoken_number': 7}}
    test = runner(setup, lambda _: pytest.fail())
    row = asyncio.run(test.test('gemini_writer', 'video', lambda _: pytest.fail(), fixture=fixture))
    assert row['status'] == 'unsupported' and row['calls_started'] == 0


@pytest.mark.parametrize('protocol', ['chat', 'responses', 'anthropic', 'gemini'])
def test_image_native_mapping_and_hash(protocol, tmp_path):
    path = tmp_path / 'fixture.png'; path.write_bytes(b'explicit-offline-fixture')
    fixture = {'path': str(path), 'mime': 'image/png', 'sha256': digest(path), 'bytes': path.stat().st_size, 'expected': {'color': 'red'}}
    request, expected, metadata = media_request(protocol, 'images', fixture)
    assert request.allow_media is False and request.allow_paid is False
    assert metadata['sha256'] == fixture['sha256']
    path.write_bytes(b'changed')
    with pytest.raises(GatewayError): media_request(protocol, 'images', fixture)


@pytest.mark.parametrize('kind,text,passed', [('images', '{"color":"red"}', True), ('audio', '{"number":7}', True),
    ('video', '{"colors":["red","blue"],"spoken_number":7}', True), ('video', '{"colors":["red","blue"]}', False),
    ('video_timestamps', '{"blue_start_seconds":2.2,"spoken_number":7}', True),
    ('video_timestamps', '{"blue_start_seconds":0,"spoken_number":7}', False),
    ('video_timestamps', '{"blue_start_seconds":2}', False)])
def test_multimodal_requires_actual_audio_and_timestamps(kind, text, passed):
    expected = {'images': {'color': 'red'}, 'audio': {'number': 7}, 'video': {'colors': ['red', 'blue'], 'spoken_number': 7},
                'video_timestamps': {'blue_start_seconds': 2, 'spoken_number': 7}}[kind]
    assert matches(kind, text, expected) == passed


def test_wizard_reuses_cli_and_preserves_shared_provider(setup):
    registry, reports = setup
    wizard = Wizard(registry.root, reports, ask=lambda _: '', emit=lambda _: None)
    wizard.save_object('model', 'add', {'alias': 'claude_director', 'model_id': 'actual-id', 'provider': 'relay', 'protocol': 'anthropic'})
    wizard.command('model', 'remove', id='gemini_writer')
    current = Registry(registry.root)
    assert current.models['claude_director'].protocol == 'anthropic'
    assert current.providers['relay'].alias == '测试中转站'
    with pytest.raises(ValueError): wizard.command('provider', 'remove', id='relay')


def test_wizard_confirmation_is_exact(setup):
    output = []; answers = iter(['y', '同意'])
    wizard = Wizard(setup[0].root, setup[1], ask=lambda _: next(answers), emit=output.append)
    assert not wizard.authorize({'calls_planned': 1})
    assert wizard.authorize({'calls_planned': 1})


def test_existing_codex_binding_never_uses_http(setup):
    class Executor:
        async def run(self, prompt): return {'text': 'executor result', 'usage': {}}
    router = AgentRouter(setup[0], existing_executor=Executor())
    assert asyncio.run(router.generate_text('existing_codex', 'hello')).text == 'executor result'
    with pytest.raises(GatewayError, match='existing_codex_requires'):
        AgentRouter(setup[0]).provider('existing_codex')


def test_report_config_change_invalidates_acceptance(setup):
    registry, reports = setup
    test = runner(setup, lambda _: httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': '5'}}]}))
    row = asyncio.run(test.test('gemini_writer', 'text', lambda _: True))
    # A synthetic row is only relabeled in this isolated report-generator unit test.
    path = next((reports / 'runs').glob('*.json')); row['evidence_source'] = 'real'; path.write_text(json.dumps(row))
    assert generate_report(registry, reports)['models'][1]['capabilities']['text'] == 'passed'
    registry.models['gemini_writer'].model_id = 'different-model'
    assert generate_report(registry, reports)['models'][1]['capabilities']['text'] == 'not_tested'
