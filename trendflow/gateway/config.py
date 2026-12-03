"""Separate provider/model YAML stores; no credential deletion on model removal."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import yaml
from .types import ProviderConfig, ModelConfig
from .security import checked_url, nonsecret


def atomic_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
        name = f.name
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(name, path)


class Registry:
    def __init__(self, root):
        self.root = Path(root)
        self.providers = self._load('providers', ProviderConfig, 'id')
        self.models = self._load('models', ModelConfig, 'alias')
        self.validate()

    def _load(self, name, cls, key):
        path = self.root / (name + '.yaml')
        values = yaml.safe_load(path.read_text(encoding='utf-8')) if path.exists() else {}
        rows = (values or {}).get(name, [])
        result = {}
        for value in rows:
            nonsecret(value)
            obj = cls.model_validate(value); ident = getattr(obj, key)
            if ident in result: raise ValueError('Duplicate local identifier')
            result[ident] = obj
        return result

    def validate(self):
        for p in self.providers.values():
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', p.id): raise ValueError('Invalid provider ID')
            for url in (p.base_url, p.endpoint, p.stream_endpoint, p.discovery_endpoint):
                if url: checked_url(url)
            # Static headers cannot carry credentials. Auth header values come only from the vault.
            for k, v in p.headers.items():
                if k.lower() not in ('anthropic-version', 'anthropic-beta', 'openai-beta', 'user-agent'):
                    raise ValueError('Static header not allowed; configure custom auth via vault')
                if '\r' in v or '\n' in v: raise ValueError('Invalid header')
        for m in self.models.values():
            if m.provider not in self.providers: raise ValueError('Unknown model provider')
            if m.endpoint: checked_url(m.endpoint)
            if m.stream_endpoint: checked_url(m.stream_endpoint)
            if m.fallback and m.fallback not in self.models: raise ValueError('Unknown fallback alias')

    def save(self):
        self.validate()
        for name, rows in (('providers', self.providers), ('models', self.models)):
            # JSON is a safe YAML subset, avoiding arbitrary YAML tags and ambiguous scalars.
            value = {name: [x.model_dump(exclude_none=True) for x in rows.values()]}
            nonsecret(value)
            atomic_json(self.root / (name + '.yaml'), value)

    def fingerprint(self, alias, protocol=None):
        m = self.models[alias]; p = self.providers[m.provider]
        raw = json.dumps([m.model_dump(), p.model_dump(), protocol], sort_keys=True)
        return hashlib.sha256(raw.encode()).hexdigest()

    def state(self):
        path = self.root / 'gateway-state.json'
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}

    def tested_capabilities(self, alias, protocol, state):
        """Merge reviewed media evidence for this exact binding with live observations."""
        path = self.root / 'reviewed-video-capabilities.json'
        tested = dict(state.get('tested', {}))
        if path.is_file():
            reviewed = json.loads(path.read_text(encoding='utf-8'))
            entry = reviewed.get(self.fingerprint(alias, protocol), {})
            for capability in ('video', 'audio_video_joint', 'video_timestamps'):
                if entry.get(capability):
                    tested.setdefault(capability, True)
        return tested

    def record(self, key, value):
        state = self.state(); state[key] = value
        atomic_json(self.root / 'gateway-state.json', state)

    def import_cc_switch(self, path):
        """Explicitly project known non-sensitive fields; ignore all credential containers."""
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        rows = data.get('providers', {})
        if isinstance(rows, dict): rows = [dict(v, id=k) for k, v in rows.items()]
        staged = dict(self.providers)
        for row in rows:
            settings = row.get('settingsConfig', {})
            env = settings.get('env', {})
            url = row.get('base_url') or env.get('ANTHROPIC_BASE_URL') or env.get('OPENAI_BASE_URL') or env.get('GEMINI_BASE_URL')
            if not url: continue
            p = ProviderConfig(id=row['id'], alias=row.get('name', ''), base_url=checked_url(url),
                               protocol=row.get('protocol', 'chat'))
            nonsecret(p.model_dump()); staged[p.id] = p
        self.providers = staged; self.save()
