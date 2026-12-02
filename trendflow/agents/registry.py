"""Load versioned role definitions; assignment edits only the requested role binding."""
from pathlib import Path
from functools import lru_cache
import json
import jsonschema
import yaml
from ..config import ROOT
from ..gateway.config import Registry, atomic_json
from ..gateway.security import nonsecret
from .base import AgentDefinition
from .permissions import safe_path, CODEX_TOOLS, READ_TOOLS


@lru_cache(maxsize=256)
def checked_schema(serialized):
    jsonschema.Draft202012Validator.check_schema(json.loads(serialized))


class AgentRegistry:
    def __init__(self, config_path=None, *, project_root=ROOT, gateway=None):
        self.root = Path(project_root).resolve()
        self.path = Path(config_path or self.root / 'config/agents.yaml')
        self.gateway = gateway or Registry(self.root / 'config')
        raw = yaml.safe_load(self.path.read_text(encoding='utf-8')); nonsecret(raw)
        self.roles = {}
        for value in raw['agents']:
            role = AgentDefinition.model_validate(value)
            if role.role_id in self.roles: raise ValueError('Duplicate role ID')
            self.validate(role, allow_unconfigured=True); self.roles[role.role_id] = role

    def validate(self, role, *, allow_unconfigured=False):
        checked_schema(json.dumps(role.input_schema,sort_keys=True))
        checked_schema(json.dumps(role.output_schema,sort_keys=True))
        if not allow_unconfigured and role.model_alias != 'existing_codex' and role.model_alias not in self.gateway.models:
            raise ValueError('Role binding must reference a configured local model alias')
        if role.model_family == 'Codex' and role.model_alias != 'existing_codex':
            raise ValueError('Technical roles require the existing authorized Codex binding')
        if role.model_family != 'Codex' and role.model_alias == 'existing_codex':
            raise ValueError('Nontechnical roles cannot acquire the Codex execution binding')
        if role.model_family != 'Codex' and set(role.allowed_tools) & CODEX_TOOLS:
            raise ValueError('Only Codex technical roles may have execution permissions')
        if set(role.allowed_tools) - CODEX_TOOLS - READ_TOOLS: raise ValueError('Unknown role tool')
        prompt = safe_path(self.root, role.prompt_path).read_text(encoding='utf-8')
        if len(prompt) < 500: raise ValueError('Professional role prompt is incomplete')

    def get(self, role_id): return self.roles[role_id]

    def assign(self, role_id, model_alias):
        old = self.get(role_id); updated = old.model_copy(update={'model_alias': model_alias})
        self.validate(updated)
        rows = dict(self.roles); rows[role_id] = updated
        atomic_json(self.path, {'version': '0.5.5-B', 'agents': [r.model_dump() for r in rows.values()]})
        self.roles = rows
