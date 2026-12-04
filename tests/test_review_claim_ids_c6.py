"""Original review contract rejects altered claim inventories."""
import copy
import json
import jsonschema
import pytest
from agent_helpers import make_registry
from trendflow.agents.base import AgentBlocked
from trendflow.agents.context_builder import ContextBuilder
from trendflow.agents.fixtures import fixture
from trendflow.agents.validation import validate_semantics


@pytest.mark.parametrize('mutation', ['prefix', 'suffix', 'renumber', 'omit', 'duplicate', 'additional'])
def test_review_rejects_changed_claim_inventory(tmp_path, mutation):
    role = make_registry(tmp_path).get('content_reviewer')
    _, inputs, output = fixture(role)
    claims = output['deliverables']['content-review.json']['claims']
    if mutation == 'prefix':
        claims[0]['claim_id'] = 'C-' + claims[0]['claim_id']
    elif mutation == 'suffix':
        claims[0]['claim_id'] += '-review'
    elif mutation == 'renumber':
        claims[0]['claim_id'] = '1'
    elif mutation == 'omit':
        claims.pop()
    elif mutation == 'duplicate':
        claims.append(copy.deepcopy(claims[0]))
    else:
        added = copy.deepcopy(claims[0])
        added['claim_id'] = 'invented-fact'
        claims.append(added)
    # A valid JSON shape alone does not satisfy the original inventory check.
    jsonschema.validate(output, role.output_schema)
    with pytest.raises(AgentBlocked, match='CLAIMS_NOT_REVIEWED_EXACTLY_ONCE'):
        validate_semantics(role, output, inputs)


def test_review_prompt_lists_exact_input_ids_and_valid_output_passes(tmp_path):
    registry = make_registry(tmp_path)
    role = registry.get('content_reviewer')
    task, inputs, output = fixture(role)
    builder = ContextBuilder(registry.root)
    built = builder.build(role, task, tmp_path, 'chat')
    system, user = builder.prompt(role, task, built, lambda value: value)
    assert json.loads(user)['required_claim_ids'] == [fact['id'] for fact in inputs['facts']]
    assert '禁止添加前缀、后缀、重新编号' in system
    assert validate_semantics(role, output, inputs)['semantic_checks_passed']
