import asyncio
from types import SimpleNamespace

from trendflow import app_server
from trendflow.config import Settings
from tools import c5_codex_text as probe


def test_wsl_launch_does_not_resolve_a_windows_codex(tmp_path, monkeypatch):
    configs = []

    class SDK:
        metadata = {}

        def __init__(self, config):
            configs.append(config)

        async def __aenter__(self):
            return self

        async def close(self):
            pass

    def unexpected_lookup(self):
        raise AssertionError("Windows CLI lookup during WSL launch")

    monkeypatch.setattr(Settings, "binary", unexpected_lookup)
    monkeypatch.setattr(app_server, "AsyncCodex", SDK)

    async def check():
        settings = Settings(execution_environment="wsl")
        async with app_server.CodexAppServerExecutor(settings, tmp_path).connect():
            pass

    asyncio.run(check())
    assert configs[0].launch_args_override[0] == "wsl.exe"
    assert configs[0].codex_bin is None


def test_unreachable_text_probe_never_reserves_or_launches(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/production.json").write_text('{"model":"gpt-6.1-sol"}')
    monkeypatch.setattr(probe, "ROOT", tmp_path)
    monkeypatch.setattr(probe, "Settings", lambda **kw: SimpleNamespace(**kw, execution_environment="wsl"))
    monkeypatch.setattr(probe, "check_transport", lambda *_: {"reachable": False, "curl_exit": 28})
    asyncio.run(probe.main(True))
    assert not (tmp_path / "reports/c5/codex-text/reservation.json").exists()


def test_wsl_proxy_values_stay_out_of_launch_and_task_configuration(tmp_path, monkeypatch):
    import json
    import fnmatch

    sentinel = 'http://unit-user:unit-password@proxy.invalid'
    monkeypatch.setenv('HTTPS_PROXY', sentinel)
    assert app_server.sdk_env(wsl=True)['HTTPS_PROXY'] == ''
    settings = Settings(execution_environment='wsl')
    policy = settings.policy(tmp_path)
    assert sentinel not in json.dumps(policy)
    exclusions = policy['shell_environment_policy']['exclude']
    for name in ('http_proxy', 'HTTPS_PROXY', 'ALL_PROXY', 'no_proxy'):
        assert any(fnmatch.fnmatchcase(name.upper(), pattern) for pattern in exclusions)
    assert policy['permissions']['trendflow']['network']['enabled'] is False
    assert policy['permissions']['trendflow']['filesystem'][':root'] == 'deny'
