"""Windows supervisor / Linux App Server bridge. No credential copying."""
from pathlib import Path,PureWindowsPath
import subprocess
import json

def linux_path(path):
    value=str(path)
    if value.startswith('/'): return value
    parsed=PureWindowsPath(value)
    if not parsed.drive or len(parsed.drive)!=2 or parsed.drive[1]!=':':
        raise ValueError('Only explicit local drive paths can be mapped into WSL')
    return '/mnt/'+parsed.drive[0].lower()+'/'+('/'.join(parsed.parts[1:]))

def prefix(settings):
    return ['wsl.exe','--distribution',settings.wsl_distribution,'--user',settings.wsl_user]

def command(settings,args,**kwargs):
    return subprocess.run(prefix(settings)+['--exec',*args],capture_output=True,timeout=kwargs.pop('timeout',30),**kwargs)

def verify_auth(settings):
    result=command(settings,['/opt/trendflow/codex/codex','login','status'])
    if result.returncode or b'using ChatGPT' not in result.stdout+result.stderr:
        raise PermissionError('Linux Codex requires its own official ChatGPT sign-in; run tools/login-wsl-codex.ps1. No Windows credentials are copied.')
    host=command(settings,['/usr/bin/test','-x','/opt/trendflow/codex/codex-code-mode-host'])
    if host.returncode:
        raise RuntimeError('Linux runtime incomplete: missing official codex-code-mode-host; no model task started')
    return 'Logged in using ChatGPT (WSL)'

def sdk_args(settings,workspace):
    cwd=linux_path(workspace)
    return tuple(prefix(settings)+['--cd',cwd,'--exec','/opt/trendflow/codex/codex',
        *[part for value in settings.config_overrides(workspace) for part in ('--config',value)],
        'app-server','--listen','stdio://'])

def runtime_manifest():
    return {'python':'/usr/bin/python3','node':'/opt/trendflow/node/bin/node',
            'ffmpeg':'/usr/bin/ffmpeg','node_modules':'/opt/trendflow/node_modules','environment':'wsl'}
