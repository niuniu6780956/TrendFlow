from dataclasses import dataclass, field
from pathlib import Path
import os
import shutil
import sys
import tomllib
import subprocess

ROOT = Path(__file__).resolve().parent.parent

def default_environment():
    import json
    path=ROOT/'runtime-settings.json'
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
        return 'wsl' if data.get('validated') and data.get('environment')=='wsl' else 'windows'
    except (OSError,ValueError):
        return 'windows'

def default_voice_provider():
    import json
    try:
        provider=json.loads((ROOT/'voice-settings.json').read_text(encoding='utf-8')).get('provider','elevenlabs')
        return provider if provider in ('minimax','elevenlabs','edge','none') else 'elevenlabs'
    except (OSError,ValueError):
        return 'elevenlabs'

@dataclass
class Settings:
    root: Path = ROOT
    timeout: float = 1800
    handshake_timeout: float = 45
    session_idle_timeout: float = 300
    model: str | None = None
    windows_backend: str = "elevated"
    allow_cli_fallback: bool = False
    codex: str | None = None
    skill: Path | None = None
    runtime_roots: list[Path] = field(default_factory=list)
    executor: str = "app-server"
    voice_provider: str = field(default_factory=default_voice_provider)
    elevenlabs_voice_id: str | None = None
    elevenlabs_model: str = "eleven_multilingual_v2"
    minimax_voice_id: str | None = None
    minimax_model: str | None = None
    minimax_region: str | None = None
    prosody_profile: str | None = None
    allow_paid_voice: bool = False
    voice_character_budget: int = 2000
    execution_environment: str = field(default_factory=default_environment)
    wsl_distribution: str = "Ubuntu-24.04"
    wsl_user: str = "trendflow"

    def binary(self):
        if self.codex or os.getenv("TRENDFLOW_CODEX"):
            return str(self.codex or os.environ["TRENDFLOW_CODEX"])
        if self.executor == "mcp":
            pinned = self.root / ".tools/codex-mcp/bin/codex-x86_64-pc-windows-msvc.exe"
            if pinned.is_file():
                return str(pinned)
        found = shutil.which("codex")
        if not found:
            raise RuntimeError("Codex not installed. See README compatibility setup.")
        return found

    def config_overrides(self,workspace):
        import json
        def toml(value):
            if isinstance(value,dict):
                return '{'+', '.join(json.dumps(k)+' = '+toml(v) for k,v in value.items())+'}'
            return json.dumps(value)
        # CLI dotted-key parser does not unquote top-level names. Serialize each
        # top-level table as TOML so filesystem path keys remain literal strings.
        return tuple(k+'='+toml(v) for k,v in self.policy(workspace).items())

    def skill_path(self):
        candidates = [self.skill, Path(os.environ.get("CODEX_HOME", str(Path.home()/".codex")))/"skills/motion-showreel",
                      Path.home()/".agents/skills/motion-showreel", self.root/".agents/skills/motion-showreel"]
        for p in candidates:
            if p and (p/"SKILL.md").is_file():
                return p.resolve()
        raise RuntimeError("motion-showreel Skill missing; install it or set Settings(skill=...).")

    def verify_auth(self):
        if self.execution_environment=='wsl':
            from .wsl_runtime import verify_auth
            return verify_auth(self)
        # Let Codex inspect its own login; never open an authentication store.
        result = subprocess.run([self.binary(),"login","status"],capture_output=True,timeout=20,
                                encoding="utf-8",errors="replace",creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if result.returncode or "using ChatGPT" not in result.stdout+result.stderr:
            raise PermissionError("A local ChatGPT Codex login is required. API-key authentication is not authorized.")
        return "Logged in using ChatGPT"

    def runtimes(self):
        # Explicit, read-only exceptions for installed render runtimes, never the entire user profile.
        paths = [Path(sys.prefix), Path(sys.base_prefix), *self.runtime_roots]
        node = shutil.which("node")
        if node:
            paths.append(Path(node).resolve().parent.parent)
        for key in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
            if os.getenv(key):
                chrome = Path(os.environ[key])/"Google/Chrome/Application"
                if chrome.exists():
                    paths.append(chrome)
        return list(dict.fromkeys(p.resolve() for p in paths if p.exists()))

    def policy(self, workspace):
        fs = {":root": "deny", ":minimal": "read", str(workspace): "write"}
        fs.update({str(p): "read" for p in self.runtimes()})
        # Agent-authored content cannot overwrite supervisor state or trusted tools.
        for name in ("task.json","production-task.json","research","settings.json","operation.json","launch.json","AGENTS.md","tools","skill","reference","logs","out/render-history","out/versions","requirements/request.json","requirements/runtime.json","narration/script.json"):
            fs[str(Path(workspace)/name)] = "read"
        fs[str(Path(workspace)/".running")] = "deny"
        fs[str(Path(workspace)/'.render-results')]='read'
        if (Path(workspace)/'creative').is_dir():fs[str(Path(workspace)/'creative')]='read'
        protected_audio=('audio/music.wav','audio/sfx.wav','audio/final.wav','music','narration/music-ready.json','narration/music-plan.json','narration/music-timeline.json') if (Path(workspace)/'narration/music-ready.json').is_file() else ()
        for name in ('narration/timeline.json','narration/direction.json','narration/prosody.json','narration/prosody-plan.json','audio/narration.wav',*protected_audio):
            fs[str(Path(workspace)/name)]='read'
        if self.voice_provider!='none':
            fs[str(Path(workspace)/'narration/script.md')]='read'
        # TOML configuration is not an authentication store. Read table names only;
        # do not copy or log configured command environments or credential values.
        config_path = Path(os.environ.get("CODEX_HOME",str(Path.home()/".codex")))/"config.toml"
        local = tomllib.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        if self.execution_environment=='wsl':
            from .wsl_runtime import linux_path
            # Retain all metadata deny/write exceptions, replacing Windows-only
            # runtime paths with narrowly authorized Linux render installations.
            fs={k if k.startswith(':') else linux_path(k):v for k,v in fs.items()
                if k.startswith(':') or Path(k).is_relative_to(Path(workspace))}
            fs.update({'/opt/trendflow':'read','/opt/google/chrome':'read'})
        result = {
            "default_permissions": "trendflow",
            "permissions": {"trendflow": {"filesystem": fs, "network": {"enabled": False}}},
            "approval_policy": "never", "windows": {"sandbox": self.windows_backend},
            "web_search": "disabled", "mcp_servers": {name:{"enabled":False} for name in local.get("mcp_servers",{})},
            "plugins": {name:{"enabled":False} for name in local.get("plugins",{})},
            "model_provider": "openai",
            "features": {name:False for name in (
                "apps","enable_mcp_apps","multi_agent","multi_agent_v2",
                "image_generation","browser_use","browser_use_external",
                "computer_use","in_app_browser","js_repl","hooks")},
            "shell_environment_policy": {"inherit": "core", "exclude": ["*KEY*", "*TOKEN*", "*SECRET*", "*PASSWORD*"]},
        }
        if self.execution_environment=='wsl':
            from .wsl_runtime import linux_path
            cwd=linux_path(workspace)
            result.pop('windows',None)
            # This dedicated Linux account has an independent configuration.
            # Windows MCP entries have no Linux transport and must not be copied.
            result['mcp_servers']={}
            result['plugins']={}
            result['shell_environment_policy']['exclude'].append('*PROXY*')
            result['shell_environment_policy']['set']={'PATH':'/opt/trendflow/node/bin:/usr/local/bin:/usr/bin:/bin',
                'TMPDIR':cwd+'/.tmp','XDG_CACHE_HOME':cwd+'/.cache','XDG_CONFIG_HOME':cwd+'/.config'}
        return result
