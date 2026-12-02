from collections import Counter
import json
from pathlib import Path
import pytest
from agent_helpers import make_registry
from trendflow.agents.fixtures import fixture

EXPECTED={
 'chief_director':'Claude','news_scout':'Gemini','topic_planner':'GPT','researcher':'Gemini','fact_checker':'DeepSeek',
 'story_planner':'Claude','hook_director':'GPT','head_writer':'Gemini','copy_editor':'Claude','art_director':'Claude',
 'storyboard_director':'GPT','motion_designer':'Claude','asset_researcher':'Gemini','music_director':'Gemini','voice_director':'Claude',
 'editing_director':'Gemini','sound_designer':'GPT','animation_engineer':'Codex','composition_engineer':'Codex','qa_engineer':'Codex',
 'visual_reviewer':'Claude','audiovisual_reviewer':'Gemini','content_reviewer':'DeepSeek','audience_reviewer':'GPT'}


def test_exact_24_unique_roles_and_confirmed_default_assignments(tmp_path):
    r=make_registry(tmp_path)
    assert {k:v.model_family for k,v in r.roles.items()}==EXPECTED
    assert Counter(v.model_family for v in r.roles.values())=={'Claude':7,'Gemini':7,'GPT':5,'DeepSeek':2,'Codex':3}
    for role in r.roles.values():assert role.model_alias=='existing_codex' or role.model_alias in r.gateway.models


@pytest.mark.parametrize('role_id',EXPECTED)
def test_each_professional_prompt_has_12_sections_and_distinct_methods(tmp_path,role_id):
    r=make_registry(tmp_path);role=r.get(role_id)
    prompt=(r.root/role.prompt_path).read_text(encoding='utf-8')
    assert sum(line.startswith('## ') for line in prompt.splitlines())==12
    method=prompt.split('## 5.')[1].split('## 6.')[0]
    assert len(method)>70
    for other in r.roles.values():
        if other.role_id!=role_id:
            assert method!=(r.root/other.prompt_path).read_text(encoding='utf-8').split('## 5.')[1].split('## 6.')[0]


def test_assignment_changes_one_binding_and_cannot_grant_codex(tmp_path):
    r=make_registry(tmp_path);before={k:v.model_dump() for k,v in r.roles.items()}
    r.assign('topic_planner','gemini_writer')
    assert r.get('topic_planner').model_alias=='gemini_writer'
    assert all(v.model_dump()==before[k] for k,v in r.roles.items() if k!='topic_planner')
    with pytest.raises(ValueError):r.assign('head_writer','existing_codex')
    with pytest.raises(ValueError):r.assign('qa_engineer','gpt_planner')
    with pytest.raises(ValueError):r.assign('head_writer','not-a-real-alias')


def test_duplicate_role_id_rejected(tmp_path):
    from trendflow.agents import AgentRegistry
    r=make_registry(tmp_path);value=json.loads(r.path.read_text());value['agents'].append(value['agents'][0]);r.path.write_text(json.dumps(value))
    with pytest.raises(ValueError,match='Duplicate'):AgentRegistry(r.path,gateway=r.gateway)
