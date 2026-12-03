import copy
from test_collaboration import team,task,install
from tools.prepare_downstream_handoff import preview


def test_conditional_preview_preserves_dag_and_does_not_authorize(team):
    store,r,pid,_,s=team;install(team,[task(team,'upstream'),task(team,'downstream',deps=['upstream'])])
    before=copy.deepcopy(store.snapshot(pid));events=store.events(pid)
    proposal=preview(s,pid,'downstream')
    assert proposal['pending_dependencies']==['upstream']
    assert proposal['single_task_authorization_preview'] is None
    assert not proposal['authorization_snapshot_resolvable'] and proposal['max_calls']==1
    assert proposal['estimated_cost']=='unknown' and not proposal['new_authorization_granted']
    assert proposal['input_schema_passed'] and proposal['inputs']
    assert store.snapshot(pid)==before and store.events(pid)==events and not s.runtime.calls
    assert not store.db.execute('SELECT * FROM grants WHERE pid=?',(pid,)).fetchall()


def test_resolvable_preview_is_not_an_execution_permission(team):
    store,r,pid,_,s=team;install(team,[task(team)])
    proposal=preview(s,pid,'hook')
    assert proposal['authorization_snapshot_resolvable']
    expected=proposal['single_task_authorization_preview']
    assert expected['execution_scope']=='single_task'
    assert expected['inputs_signature']==s.inputs_signature(pid,'hook')[0]
    assert proposal['current_attempts']==0 and not s.runtime.calls
    assert not store.attempts(pid)
