import pytest
from test_collaboration import team
from agent_helpers import run
from tools.acceptance_collaboration import mock_seeds,authorize_mock,complete_mock
from trendflow.collaboration.preproduction import preproduction_plan
from trendflow.collaboration.planning import install_plan


def test_seven_role_graph_runs_with_real_local_media_fixtures(team):
    store,r,pid,_,s=team
    seeds=mock_seeds(store,r,pid)
    plan=preproduction_plan(r,pid,seeds,mock=True)
    assert len(plan.tasks)==7
    assert all(r.get(t.role_id).model_family!='Codex' for t in plan.tasks)
    roots=[t.task_id for t in plan.tasks if not t.dependencies]
    assert set(roots)=={'art_director','asset_researcher','music_director','voice_director'}
    install_plan(store,r,s.artifacts,pid,plan)
    authorize_mock(s,pid);state=run(complete_mock(s,pid))
    assert state['status']=='completed'
    assert len(s.runtime.calls)==7 and s.runtime.peak<=s.limits.remote
    count=len(store.artifacts(pid))
    run(s.run(pid))
    assert len(s.runtime.calls)==7 and len(store.artifacts(pid))==count
    assert all(a['evidence_source']=='mock' for a in store.artifacts(pid))


def test_missing_external_inputs_do_not_make_fake_bindings(team):
    store,r,pid,_,s=team
    seeds=mock_seeds(store,r,pid,media=False)
    seeds.pop('speech_timeline')
    with pytest.raises(KeyError):preproduction_plan(r,pid,seeds,mock=True)


def test_supervisor_distinguishes_waiting_from_failure(team):
    store,r,pid,_,s=team
    from test_collaboration import task,install
    install(team,[task(team,'one'),task(team,'two',deps=['one'])])
    run(s.run(pid))
    snapshot=store.snapshot(pid)
    assert snapshot['task_status_counts'].get('completed',0)==0
    assert set(snapshot['waiting_tasks'])=={'one','two'}
    labels={t['task_id']:t['label'] for t in snapshot['task_status_details']}
    assert labels['one']=='等待单次授权' and labels['two']=='等待上游产物'


def test_supervisor_exposes_failed_upstream_before_next_wave(team):
    store,r,pid,_,s=team
    from test_collaboration import task,install
    install(team,[task(team,'one'),task(team,'two',deps=['one'])])
    store.update_task(pid,'one',status='failed',reason='fixture')
    summary=next(t for t in store.snapshot(pid)['task_status_details'] if t['task_id']=='two')
    assert summary['waiting_for']==['one'] and summary['blocked_by']==['one']


def test_text_reviews_do_not_wait_for_technical_qa(team):
    from trendflow.collaboration.templates import standard_plan
    store,r,pid,_,s=team
    seeds=mock_seeds(store,r,pid)
    plan=standard_plan(r,pid,seeds,mock=True)
    rows={t.task_id:t for t in plan.tasks}
    assert 'qa_engineer' not in rows['content_reviewer'].dependencies
    assert 'storyboard_director' in rows['content_reviewer'].dependencies
    assert 'qa_engineer' not in rows['audience_reviewer'].dependencies
    assert 'qa_engineer' in rows['visual_reviewer'].dependencies
    assert 'qa_engineer' in rows['audiovisual_reviewer'].dependencies
def test_available_subgraph_does_not_block_independent_roles(team):
    from trendflow.collaboration.preproduction import available_preproduction_plan
    store,r,pid,_,s=team
    seeds=mock_seeds(store,r,pid,media=False)
    for key in ('assets','speech_timeline','music_analysis','video'):seeds.pop(key,None)
    plan,blocked=available_preproduction_plan(r,pid,seeds,mock=True)
    assert {t.role_id for t in plan.tasks}=={'art_director','motion_designer','voice_director'}
    assert blocked['asset_researcher']['missing_inputs']==['assets']
    assert 'music_director' in blocked['editing_director']['waiting_roles']
    empty,blocked=available_preproduction_plan(r,pid,{},mock=True)
    assert empty is None and len(blocked)==7
