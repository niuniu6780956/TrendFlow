"""One authorized real request per test. Offline tests inject their own provider factory."""
import asyncio
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from .config import atomic_json
from .types import Request
from .provider import HTTPModelProvider
from .security import GatewayError

ALIASES = ('claude_director', 'gemini_writer', 'gpt_planner', 'deepseek_reviewer', 'gemini_media')
TEXT_TESTS = ('text', 'multi_turn', 'system', 'json_schema', 'stream')
LABELS = {'text': '普通文本', 'multi_turn': '多轮对话', 'system': 'System Prompt',
          'json_schema': '结构化 JSON', 'stream': '流式输出', 'images': '图片理解',
          'audio': '音频理解', 'video': '完整视频输入', 'video_timestamps': '视频时间戳及事件定位'}


def scrub(value, key=None):
    if isinstance(value, dict): return {k: scrub(v, key) for k, v in value.items()}
    if isinstance(value, list): return [scrub(v, key) for v in value]
    if isinstance(value, str):
        if key: value = value.replace(key, '[REDACTED]')
        value = re.sub(r'(?i)\bsk-[\w-]{8,}|Bearer\s+\S+', '[REDACTED]', value)
        return value[:32768]
    return value


def text_request(kind):
    marker = 'TF_' + uuid.uuid4().hex[:10]
    messages = [{'role': 'user', 'content': 'What is 2 + 3? Reply with only the digit.'}]
    options = {}; expected = '5'
    if kind == 'multi_turn':
        messages = [{'role': 'user', 'content': 'Remember this code: ' + marker},
                    {'role': 'assistant', 'content': 'I will remember the code.'},
                    {'role': 'user', 'content': 'Reply with only the exact code I gave you.'}]
        expected = marker
    elif kind == 'system':
        options['system'] = 'For every user question reply with only ' + marker
        messages = [{'role': 'user', 'content': 'Reply with a long story.'}]; expected = marker
    elif kind == 'json_schema':
        messages = [{'role': 'user', 'content': 'Return a JSON object with answer equal to the integer 7.'}]
        options['schema'] = {'type': 'object', 'properties': {'answer': {'type': 'integer', 'enum': [7]}},
                             'required': ['answer'], 'additionalProperties': False}
        expected = {'answer': 7}
    return Request(messages=messages, max_tokens=128 if kind == 'json_schema' else 64, **options), expected


class LiveRunner:
    def __init__(self, registry, report_dir, *, provider_factory=None, evidence_source='real'):
        self.registry = registry; self.report_dir = Path(report_dir)
        self.factory = provider_factory or (lambda alias: HTTPModelProvider(registry, alias))
        self.source = evidence_source

    async def test(self, alias, kind, authorize, *, fixture=None):
        """authorize sees complete plan before any inference or media upload occurs."""
        row = {'run_id': uuid.uuid4().hex, 'observed_at': datetime.now(timezone.utc).isoformat(),
               'evidence_source': self.source, 'alias': alias, 'capability': kind, 'status': 'not_configured',
               'calls_planned': 1, 'calls_started': 0, 'usage': {}, 'response': None}
        path = self.report_dir / 'runs' / (row['run_id'] + '.json')
        if alias not in self.registry.models:
            atomic_json(path, row); return row
        provider = self.factory(alias); model = provider.model
        row.update(provider=model.provider, model_id=model.model_id, protocol=provider.protocol, endpoint=provider.url(stream=kind == 'stream'))
        row['config_fingerprint'] = self.registry.fingerprint(alias, provider.protocol)
        if kind in TEXT_TESTS:
            request, expected = text_request(kind)
        elif fixture and kind in ('images', 'audio', 'video', 'video_timestamps'):
            from .media import media_request
            try: request, expected, metadata = media_request(provider.protocol, kind, fixture)
            except GatewayError as exc:
                row.update(status='unsupported' if 'unsupported' in str(exc) else 'invalid_fixture', error=exc.diagnostic)
                atomic_json(path, row); return row
            row['media'] = metadata
        else: raise GatewayError('unknown_live_test')
        # Eligibility checks happen locally, before the user authorizes any charge.
        declared = model.declared.get('video' if kind == 'video_timestamps' else kind)
        from .adapters import SUPPORT
        needed = 'video' if kind == 'video_timestamps' else kind
        native_schema = kind == 'json_schema' and not model.prompt_json
        unsupported = (needed not in SUPPORT[provider.protocol] and not (kind == 'json_schema' and model.prompt_json)) or declared is False
        if unsupported:
            row.update(status='unsupported', reason='adapter_or_explicit_model_declaration'); atomic_json(path, row); return row
        if not provider.provider.enabled:
            row.update(status='disabled'); atomic_json(path, row); return row
        credential = provider.vault.get(model.credential_ref or model.provider) if (model.auth or provider.provider.auth).mode != 'none' else None
        if (model.auth or provider.provider.auth).mode != 'none' and not credential:
            row.update(status='not_configured', reason='missing_credentials'); atomic_json(path, row); return row
        plan = dict(row, test_name=LABELS[kind], max_output_tokens=request.max_tokens,
                    uploads_media=fixture is not None, expected=expected,
                    schema_mode='prompt_json' if kind == 'json_schema' and not native_schema else 'native' if native_schema else None,
                    cost_estimate='unknown; input/media tokens also billed; no automatic retries')
        row['schema_mode'] = plan['schema_mode']
        if not authorize(plan):
            row['status'] = 'unauthorized'; atomic_json(path, row); return row
        request.allow_paid = True; request.allow_media = fixture is not None
        row.update(status='in_progress', calls_started=1, max_output_tokens=request.max_tokens)
        atomic_json(path, row); started = time.monotonic()
        try:
            if kind == 'stream':
                text = ''; events = []; done = False; failure = None
                async for event in provider.stream(request):
                    if event.type == 'text_delta': text += event.data
                    if event.type == 'usage': row['usage'].update(event.data)
                    if event.type == 'error': failure = event.data
                    if event.type == 'completed': done = True
                    events.append(event.type)
                row.update(response=text, event_types=events)
                if failure: row.update(status='failed', error=failure)
                elif not done: row.update(status='failed', error={'category': 'stream_interrupted'})
                else: row['status'] = 'passed' if text.strip() == expected else 'failed_expectation'
            else:
                result = await provider.generate(request)
                row.update(response=result.text, usage=result.usage)
                observed = result.structured if kind == 'json_schema' else result.text.strip()
                if fixture:
                    from .media import matches
                    passed = matches(kind, result.text, expected)
                else: passed = observed == expected
                row['status'] = 'passed' if passed else 'failed_expectation'
            row['expected'] = expected
            tested_kind = 'json' if kind == 'json_schema' and model.prompt_json else kind
            row['verified_capability'] = tested_kind
            provider._record('live_test_' + row['status'], tested={tested_kind: row['status'] == 'passed'}, usage=row['usage'])
        except GatewayError as exc:
            category = exc.diagnostic['category']
            row.update(status='unsupported' if 'unsupported' in category else 'failed', error=exc.diagnostic)
        except (KeyboardInterrupt, asyncio.CancelledError):
            row.update(status='interrupted', usage={'cost': None}); raise
        except Exception:
            row.update(status='failed', error={'category': 'local_validation_or_transport_failure'})
        finally:
            row['elapsed_seconds'] = time.monotonic() - started
            row = scrub(row, credential)
            atomic_json(path, row)
        return row


def generate_report(registry, report_dir):
    """Only current-config, real-source results contribute to acceptance matrices."""
    report_dir = Path(report_dir); report_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in sorted((report_dir / 'runs').glob('*.json')):
        row = json.loads(path.read_text(encoding='utf-8'))
        if row.get('evidence_source') == 'real': rows.append(row)
    rows.sort(key=lambda x: x['observed_at'])
    matrix = []; current = []
    for alias in ALIASES:
        model = registry.models.get(alias)
        if model:
            provider = registry.providers[model.provider]; protocol = model.protocol or provider.protocol
            relevant = [r for r in rows if r.get('config_fingerprint') == registry.fingerprint(alias, protocol)]
            # Reports written before fingerprint support never certify current settings.
        else: relevant = []
        latest = {r['capability']: r for r in relevant}
        entry = {'alias': alias, 'provider': model.provider if model else None, 'model_id': model.model_id if model else None,
                 'protocol': protocol if model else None,
                 'json_mode': ('prompt_json_with_local_validation' if model.prompt_json else 'native_schema') if model else 'not_configured',
                 'status': 'not_configured' if not model else 'disabled' if not provider.enabled else 'configured_untested',
                 'capabilities': {cap: latest[cap]['status'] if cap in latest else 'not_tested' if model else 'not_configured'
                                  for cap in TEXT_TESTS + ('images', 'audio', 'video', 'video_timestamps')}}
        if relevant:
            entry['status'] = relevant[-1]['status']; current.extend(relevant)
        matrix.append(entry)
    from .security import Vault
    provider_rows = []
    for p in registry.providers.values():
        try: available = p.auth.mode == 'none' or bool(Vault().get(p.id))
        except Exception: available = False
        provider_rows.append({'id': p.id, 'name': p.alias, 'base_url': p.base_url, 'enabled': p.enabled,
                              'credentials_status': 'available' if available else 'not_configured'})
    report = {'generated_at': datetime.now(timezone.utc).isoformat(), 'phase': 'V0.5.5-A.1',
              'providers': provider_rows, 'models': matrix, 'existing_codex': {'status': 'existing_executor_binding', 'real_validation': 'not_tested',
              'model_id': None, 'model_id_status': 'selected_by_existing_executor_at_runtime',
              'authentication_and_wsl': 'unchanged'}, 'history': rows,
              'billing': {'calls_started': sum(r.get('calls_started', 0) for r in rows),
                          'input_tokens_reported': sum(r.get('usage', {}).get('input_tokens') or 0 for r in rows),
                          'output_tokens_reported': sum(r.get('usage', {}).get('output_tokens') or 0 for r in rows),
                          'missing_usage_calls': sum(r.get('calls_started', 0) and r.get('usage', {}).get('input_tokens') is None for r in rows),
                          'cost': None, 'cost_status': 'unknown_without_supplier_billing'},
              'known_issues': ['历史 Node vendor Windows ENAMETOOLONG / symlink EPERM 与章节夹具 404，保留原记录。',
                               '未配置、未授权和 unknown 均不代表测试通过；中断请求可能已计费。',
                               '流式未返回 usage 时 token 记 unknown；费用不依据模型名猜测。']}
    atomic_json(report_dir / 'report.json', report)
    def safe(x): return ('未配置' if x is None else str(x)).replace('|', '\\|').replace('\n', ' ')
    lines = ['# V0.5.5-A.1 真实连接与能力报告', '', '本报告只使用当前配置指纹匹配的真实测试记录；历史结果见 report.json。', '']
    for title, caps in [('文本能力矩阵', TEXT_TESTS), ('多模态能力矩阵', ('images', 'audio', 'video', 'video_timestamps'))]:
        lines += ['## ' + title, '', '| 别名 | 供应商 | 实际模型 ID | 协议 | ' + ' | '.join(caps) + ' |', '|---|---|---|---|' + '---|' * len(caps)]
        for row in matrix: lines.append('| ' + ' | '.join(safe(v) for v in (row['alias'], row['provider'], row['model_id'], row['protocol'], *(row['capabilities'][c] for c in caps))) + ' |')
        lines.append('')
    lines += ['结构化结果通过时仍需区分原生 Schema 与提示词 JSON；各接入实例的 json_mode 见 report.json。', '',
              '## Token 及费用', '', json.dumps(report['billing'], ensure_ascii=False), '',
              '## 原有能力', '', 'existing_codex 绑定原执行器；未改认证/WSL2。MiniMax 未改。没有发起二者的真实付费验收。', '',
              '## 已知问题', '', *('- ' + issue for issue in report['known_issues']), '']
    (report_dir / 'report.md').write_text('\n'.join(lines), encoding='utf-8')
    return report
