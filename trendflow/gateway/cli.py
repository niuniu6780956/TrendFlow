"""CLI management with hidden key entry and explicit paid/media authorization."""
import argparse
import asyncio
import json
from pathlib import Path
from .types import ProviderConfig, ModelConfig, Request
from .config import Registry, atomic_json
from .provider import HTTPModelProvider, AgentRouter
from .security import Vault, GatewayError, nonsecret


def add_parser(sub):
    for group in ('provider', 'model'):
        p = sub.add_parser(group, help='V0.5.5-A model gateway ' + group)
        p.add_argument('--config-dir', default='config')
        actions = p.add_subparsers(dest='gateway_action', required=True)
        for action in ('add', 'edit'):
            s = actions.add_parser(action); s.add_argument('file', help='Non-sensitive JSON/YAML configuration')
        actions.add_parser('list')
        s = actions.add_parser('remove'); s.add_argument('id')
        s = actions.add_parser('export'); s.add_argument('directory')
        s = actions.add_parser('credential'); s.add_argument('id')
        if group == 'provider':
            s = actions.add_parser('import-cc-switch'); s.add_argument('file')
            s = actions.add_parser('discover'); s.add_argument('id')
        for action in (('test',) if group == 'provider' else ('test', 'detect-protocol', 'capabilities', 'doctor', 'verify-capability')):
            s = actions.add_parser(action); s.add_argument('id')
            if action in ('test', 'detect-protocol', 'verify-capability'):
                s.add_argument('--allow-paid', action='store_true')
            if action == 'detect-protocol':
                s.add_argument('--candidates', nargs='+', required=True, choices=['chat', 'responses', 'anthropic', 'gemini'])
                s.add_argument('--max-requests', type=int, required=True)
            if action == 'test':
                s.add_argument('--stream', action='store_true')
                if group == 'provider': s.add_argument('--model-alias', required=True)
            if action == 'verify-capability':
                s.add_argument('fixture', help='JSON containing actual input and independent expected output')
                s.add_argument('--allow-media', action='store_true')


async def verify_capability(provider, fixture, *, allow_paid=False, allow_media=False):
    """Explicit test fixtures; plain text inference never implies media understanding."""
    capability = fixture['capability']
    if capability not in ('images', 'audio', 'video', 'video_timestamps', 'tools', 'multi_turn', 'system', 'json_schema'):
        raise GatewayError('capability_needs_dedicated_limit_test')
    request = Request.model_validate(dict(fixture['request'], allow_paid=allow_paid, allow_media=allow_media))
    from .adapters import media_kinds
    kinds = media_kinds(request.messages)
    required = 'video' if capability == 'video_timestamps' else capability
    if required in ('images', 'audio', 'video') and required not in kinds: raise GatewayError('actual_media_input_required')
    if capability == 'tools' and not request.tools: raise GatewayError('actual_tool_definition_required')
    if capability == 'system' and not request.system: raise GatewayError('actual_system_prompt_required')
    if capability == 'multi_turn' and len(request.messages) < 3: raise GatewayError('actual_multi_turn_required')
    if capability == 'json_schema' and not request.schema_: raise GatewayError('actual_schema_required')
    expected = fixture.get('expected_contains', [])
    if not expected or not all(isinstance(x, str) and x for x in expected): raise GatewayError('independent_expectation_required')
    result = await provider.generate(request)
    observed = result.text if capability != 'tools' else json.dumps(result.tools)
    passed = all(x in observed for x in expected)
    state = provider.registry.state().get(provider.registry.fingerprint(provider.model.alias, provider.protocol), {})
    tested = state.get('tested', {}); tested[capability] = passed
    import hashlib
    evidence = {'fixture_sha256': hashlib.sha256(json.dumps(fixture, sort_keys=True).encode()).hexdigest(),
                'validation': 'independent_expected_contains', 'capability': capability, 'passed': passed}
    provider._record('capability_passed' if passed else 'capability_failed', tested=tested, evidence=evidence, usage=result.usage)
    return evidence


async def run(args):
    import yaml
    registry = Registry(args.config_dir); action = args.gateway_action; group = args.action
    rows = registry.providers if group == 'provider' else registry.models
    cls = ProviderConfig if group == 'provider' else ModelConfig
    if action == 'list': return [x.model_dump(exclude_none=True) for x in rows.values()]
    if action in ('add', 'edit'):
        value = yaml.safe_load(Path(args.file).read_text(encoding='utf-8')); nonsecret(value)
        obj = cls.model_validate(value); ident = obj.id if group == 'provider' else obj.alias
        if action == 'add' and ident in rows: raise ValueError('Identifier already exists')
        if action == 'edit' and ident not in rows: raise ValueError('Identifier does not exist')
        rows[ident] = obj; registry.save(); return {'saved': ident}
    if action == 'remove':
        if group == 'provider' and any(m.provider == args.id for m in registry.models.values()):
            raise ValueError('Provider still referenced by models')
        del rows[args.id]; registry.save(); return {'removed': args.id, 'credentials': 'retained'}
    if action == 'credential':
        if args.id not in rows: raise ValueError('Unknown identifier')
        ref = args.id if group == 'provider' else registry.models[args.id].credential_ref or registry.models[args.id].provider
        from .secret_input import hidden_key
        value = hidden_key('API Key（隐藏输入，可 Ctrl+V 粘贴；仅保存 Windows 凭据库）：')
        Vault().set(ref, value)
        # Credentials have changed. Invalidate observations rather than reusing prior probe results.
        atomic_json(registry.root / 'gateway-state.json', {})
        return {'credential': 'stored_in_windows_vault'}
    if action == 'import-cc-switch':
        registry.import_cc_switch(args.file); return {'providers': list(registry.providers), 'credentials': 'reauthorization_required'}
    if action == 'export':
        dest = Registry(args.directory); dest.providers = dict(registry.providers); dest.models = dict(registry.models); dest.save()
        return {'exported': str(dest.root)}
    if group == 'provider':
        if action == 'discover':
            # Ephemeral discovery handle; discovered IDs are not silently activated as callable models.
            alias = '__discovery__'
            registry.models[alias] = ModelConfig(alias=alias, model_id='', provider=args.id)
        else:
            alias = args.model_alias
            if registry.models[alias].provider != args.id: raise ValueError('Model belongs to another provider')
    else: alias = args.id
    provider = HTTPModelProvider(registry, alias)
    if action == 'discover': return await provider.list_models()
    if action in ('doctor', 'capabilities'): return provider.capabilities()
    if action == 'detect-protocol': return await AgentRouter(registry).detect_protocol(alias, args.candidates, max_requests=args.max_requests, allow_paid=args.allow_paid)
    if action == 'verify-capability':
        return await verify_capability(provider, json.loads(Path(args.fixture).read_text(encoding='utf-8')), allow_paid=args.allow_paid, allow_media=args.allow_media)
    if action == 'test':
        if args.stream:
            return [e.model_dump() async for e in provider.stream(Request(messages=[{'role': 'user', 'content': 'Reply OK.'}], max_tokens=16, allow_paid=args.allow_paid))]
        return await provider.health_check(allow_paid=args.allow_paid)


def main(args):
    try:
        print(json.dumps(asyncio.run(run(args)), ensure_ascii=False, indent=2))
    except GatewayError as exc:
        print(json.dumps(exc.diagnostic, ensure_ascii=False, indent=2)); raise SystemExit(1)
    except Exception:
        # Pydantic error messages and file exceptions may embed user-provided secrets.
        print(json.dumps({'category': 'invalid_configuration_or_input', 'summary': 'Check non-sensitive configuration and local identifiers'})); raise SystemExit(1) from None
