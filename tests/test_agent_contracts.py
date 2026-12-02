import copy
import json
import jsonschema
import pytest
from agent_helpers import make_registry
from trendflow.agents.fixtures import fixture
from trendflow.agents.validation import validate_semantics
from trendflow.agents.base import AgentBlocked
from test_agent_registry import EXPECTED


@pytest.mark.parametrize('role_id',EXPECTED)
def test_each_role_input_output_and_professional_semantic_contract(tmp_path,role_id):
    role=make_registry(tmp_path).get(role_id);task,inputs,output=fixture(role)
    jsonschema.validate(inputs,role.input_schema);jsonschema.validate(output,role.output_schema)
    assert validate_semantics(role,output,inputs)['semantic_checks_passed']
    bad=copy.deepcopy(output);bad['deliverables'].clear()
    with pytest.raises(jsonschema.ValidationError):jsonschema.validate(bad,role.output_schema)


def test_fact_verification_requires_literal_source_and_no_unearned_verified(tmp_path):
    role=make_registry(tmp_path).get('fact_checker');_,inputs,output=fixture(role)
    claim=output['deliverables']['fact-check-report.json']['claims'][0]
    claim.update(verdict='verified',source_ids=[],quote='')
    with pytest.raises(AgentBlocked,match='REQUIRES_EXACT'):validate_semantics(role,output,inputs)
    claim.update(source_ids=['E1'],quote='Alpha was founded in 2001.')
    with pytest.raises(AgentBlocked,match='UPGRADE'):validate_semantics(role,output,inputs)
    claim.update(verdict='source_claim',quote='invented source quote')
    with pytest.raises(AgentBlocked,match='QUOTE_NOT'):validate_semantics(role,output,inputs)


def test_three_hooks_must_differ_and_fit_documentary_duration(tmp_path):
    role=make_registry(tmp_path).get('hook_director');_,inputs,output=fixture(role)
    options=output['deliverables']['hook-options.json']['options']
    options[1]['mechanism']=options[0]['mechanism']
    with pytest.raises(AgentBlocked,match='NOT_DISTINCT'):validate_semantics(role,output,inputs)
    options[1]['mechanism']='行动';options[0]['duration_seconds']=30
    with pytest.raises(AgentBlocked,match='DURATION'):validate_semantics(role,output,inputs)


def test_narration_cannot_drift_from_script(tmp_path):
    role=make_registry(tmp_path).get('head_writer');_,inputs,output=fixture(role)
    output['deliverables']['narration.md']='unapproved rewrite'
    with pytest.raises(AgentBlocked,match='MISMATCH'):validate_semantics(role,output,inputs)


def test_voice_contract_is_checked_by_existing_planner(tmp_path):
    role=make_registry(tmp_path).get('voice_director');_,inputs,output=fixture(role)
    output['deliverables']['prosody.json']['segments'][0]['B']['speed']=1.8
    with pytest.raises(AgentBlocked,match='EXISTING_PROSODY'):validate_semantics(role,output,inputs)


def test_research_and_assets_cannot_invent_provenance(tmp_path):
    r=make_registry(tmp_path)
    for role_id,file in [('researcher','evidence.json'),('asset_researcher','asset-manifest.json')]:
        role=r.get(role_id);_,inputs,output=fixture(role)
        row=output['deliverables'][file]['sources' if role_id=='researcher' else 'assets'][0]
        row['url']='https://invented.invalid/source'
        with pytest.raises(AgentBlocked):validate_semantics(role,output,inputs)


def test_storyboard_and_editing_must_use_input_duration(tmp_path):
    r=make_registry(tmp_path)
    for role_id,file,key in [('storyboard_director','storyboard.json','shots'),('editing_director','master-timeline.json','clips')]:
        role=r.get(role_id);_,inputs,output=fixture(role)
        output['deliverables'][file][key][0]['end']=50
        with pytest.raises(AgentBlocked):validate_semantics(role,output,inputs)


def test_news_scout_checks_real_event_source_pair(tmp_path):
    role=make_registry(tmp_path).get('news_scout');_,inputs,output=fixture(role)
    assert validate_semantics(role,output,inputs)
    output['deliverables']['hotspot-candidates.json']['candidates'][0]['event_id']='invented'
    with pytest.raises(AgentBlocked,match='INVENTED'):validate_semantics(role,output,inputs)
