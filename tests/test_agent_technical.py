from pathlib import Path
from types import SimpleNamespace
from trendflow.agents.technical import stage_existing_skill
from trendflow.agents.technical import prepare_technical_workspace
import pytest
from trendflow.agents.base import AgentBlocked
from trendflow.config import Settings


def test_existing_skill_is_staged_without_changing_executor_or_auth(tmp_path):
    source=tmp_path/'installed-skill';source.mkdir();(source/'SKILL.md').write_text('trusted existing skill')
    (source/'references').mkdir();(source/'references/stack.md').write_text('deterministic render(t)')
    (source/'node_modules').mkdir();(source/'node_modules/not-copied.txt').write_text('dependency cache')
    workspace=tmp_path/'job/technical';workspace.mkdir(parents=True)
    settings=SimpleNamespace(skill_path=lambda:source)
    target=stage_existing_skill(settings,workspace,SimpleNamespace(role_id='animation_engineer'))
    assert (target/'SKILL.md').read_text()=='trusted existing skill'
    assert (target/'references/stack.md').is_file() and not (target/'node_modules').exists()
    assert 'Supervisor state is outside' in (workspace/'AGENTS.md').read_text()
    assert (workspace/'narration').is_dir() and (workspace/'requirements').is_dir()
    assert not (workspace/'audio/narration.wav').exists()


def test_mount_parent_preparation_retains_exact_policy_and_user_files(tmp_path):
    workspace=tmp_path/'job';workspace.mkdir();(workspace/'keep.txt').write_text('preserve')
    settings=Settings(execution_environment='wsl',voice_provider='none')
    before=settings.policy(workspace)
    prepare_technical_workspace(workspace)
    assert settings.policy(workspace)==before
    assert (workspace/'keep.txt').read_text()=='preserve'
    for name in ('narration','audio','requirements','out/render-history','out/versions','.render-results'):
        assert (workspace/name).is_dir()


def test_mount_parent_preparation_rejects_escape_link(tmp_path):
    root=tmp_path/'job';root.mkdir();outside=tmp_path/'outside';outside.mkdir()
    # A junction on Windows does not require creating a privileged symbolic link.
    import os,subprocess
    if os.name=='nt':subprocess.run(['cmd','/c','mklink','/J',str(root/'narration'),str(outside)],capture_output=True,check=True)
    else:(root/'narration').symlink_to(outside,target_is_directory=True)
    with pytest.raises(AgentBlocked):prepare_technical_workspace(root)
    assert not (outside/'script.json').exists()
