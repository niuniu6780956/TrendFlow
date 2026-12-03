import tomllib
from pathlib import Path
from trendflow.config import Settings
from trendflow.wsl_runtime import linux_path,sdk_args

def test_windows_paths_map_to_task_mount_without_shell():
    assert linux_path('C:\\Users\\示例用户\\video task')=='/mnt/c/Users/示例用户/video task'
    assert linux_path('/opt/trendflow')=='/opt/trendflow'

def test_wsl_policy_retains_deny_and_protected_metadata(tmp_path):
    settings=Settings(execution_environment='wsl')
    policy=settings.policy(tmp_path)
    fs=policy['permissions']['trendflow']['filesystem']
    assert fs[':root']=='deny'
    assert fs[linux_path(tmp_path)]=='write'
    assert fs[linux_path(tmp_path/'task.json')]=='read'
    assert fs['/opt/trendflow']=='read'
    assert 'windows' not in policy
    assert not policy['permissions']['trendflow']['network']['enabled']
    assert tomllib.loads('\n'.join(settings.config_overrides(tmp_path)))['default_permissions']=='trendflow'

def test_sdk_launch_is_linux_app_server_with_separate_user(tmp_path):
    args=sdk_args(Settings(execution_environment='wsl'),tmp_path)
    assert args[:5]==('wsl.exe','--distribution','Ubuntu-24.04','--user','trendflow')
    assert '/opt/trendflow/codex/codex' in args
    assert args[-3:]==('app-server','--listen','stdio://')
    assert '--dangerously-bypass-approvals-and-sandbox' not in args
