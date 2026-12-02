from pathlib import Path
from types import SimpleNamespace
from trendflow.agents.technical import stage_existing_skill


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
