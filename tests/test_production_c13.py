import pytest
from tools.production_c13 import authorize_unit,UNITS

def test_c13_budget_is_nine_distinct_units():
    assert len(UNITS)==9
    authorize_unit('plan',set())
    with pytest.raises(ValueError):authorize_unit('plan',{'plan'})
    with pytest.raises(ValueError):authorize_unit('new_tts',set())

@pytest.mark.parametrize('review',[None,{}, {'verdict':'pass'},{'verdict':'partial'}])
def test_second_round_requires_real_revise(review):
    with pytest.raises(ValueError):authorize_unit('v3_animation_engineer',set(),review)

def test_revision_once_and_deadlines_fit_original_role():
    from trendflow.agents import AgentRegistry
    r=AgentRegistry()
    authorize_unit('v3_animation_engineer',set(),{'verdict':'revise'})
    for rid,seconds in UNITS.values():assert seconds<=r.get(rid).timeout
