import pytest
from test_revision_cycle_c7 import revision
from trendflow.collaboration.store import dumps


def test_timeout_override_is_exact_and_recovery_only(revision):
    s,pid,_,_=revision
    with pytest.raises(ValueError):
        s.preview(pid,'storyboard_director',single_task=True,attempt_read_timeout=180,attempt_timeout=240)
    row=s.store.task(pid,'storyboard_director');spec=dict(row['spec'],stage='storyboard_recovery_c11',timeout=240)
    s.store.db.execute('update tasks set spec=? where pid=? and id=?',(dumps(spec),pid,'storyboard_director'))
    original=s.registry.gateway.providers[s.binding(spec)['provider']].timeout
    value=s.preview(pid,'storyboard_director',single_task=True,attempt_read_timeout=180,attempt_timeout=240)
    assert value['attempt_read_timeout']==180 and value['timeout']==240
    assert s.preview(pid,'storyboard_director',single_task=True)==value
    assert s.registry.gateway.providers[s.binding(spec)['provider']].timeout==original
    with pytest.raises(ValueError,match='single-task'):
        s.authorize(pid,'storyboard_director',s.preview(pid,'storyboard_director'),paid=True)
    with pytest.raises(ValueError):
        s.preview(pid,'storyboard_director',single_task=True,attempt_read_timeout=181,attempt_timeout=240)


def test_other_roles_cannot_inherit_storyboard_timeout(revision):
    s,pid,_,_=revision
    with pytest.raises(ValueError):
        s.preview(pid,'head_writer',single_task=True,attempt_read_timeout=180,attempt_timeout=240)
