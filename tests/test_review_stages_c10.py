import json
import pytest
from test_revision_cycle_c7 import revision
from trendflow.collaboration.review_stages import state,register_obligations,close_obligation
from trendflow.collaboration.store import dumps
from trendflow.collaboration.models import ProductionTask,TeamPlan
from trendflow.collaboration.planning import validate_plan
from test_collaboration import team


def scoped_report(revision,verdict='pass'):
    s,pid,aid,_=revision
    a,p=s.artifacts.verify(pid,aid);doc=json.loads(p.read_text(encoding='utf8'))
    doc['verdict']=verdict;doc['issues']=[] if verdict=='pass' else doc['issues']
    path=s.store.root/'scoped.json';path.write_text(json.dumps(doc),encoding='utf8')
    old=s.store.task(pid,a['creator_task_id']);spec=dict(old['spec'],stage='preproduction_review')
    s.store.db.execute('update tasks set spec=? where pid=? and id=?',(dumps(spec),pid,spec['task_id']))
    current=s.artifacts.register(pid,path,'content-review.json',slot=a['slot'],creator_role='content_reviewer',
        creator_task_id=a['creator_task_id'],parents=a['parent_artifact_ids'],validated=True,evidence_source='mock')
    s.store.update_task(pid,a['creator_task_id'],artifact_ids=[current['artifact_id']])
    body=s.store.body(pid);body.setdefault('superseded_artifacts',[]).append(aid);s.store.put(pid,body)
    return s,pid,current


def test_scoped_pass_allows_preproduction_not_release(revision):
    s,pid,a=scoped_report(revision)
    status=state(s.store,pid)
    assert status['preproduction_content_accepted']
    assert not status['final_release_accepted']
    assert not s.store.snapshot(pid)['content_review_accepted']
    with pytest.raises(ValueError,match='Final release'):s.approve(pid,'final','head_writer','unused')
    assert not s.gate_ok(pid,'final','head_writer')
    with pytest.raises(ValueError,match='Final release'):s.inputs_signature(pid,'*')
    row=s.store.task(pid,'head_writer');spec=dict(row['spec'],gates=['preproduction_content'])
    s.store.db.execute('update tasks set spec=? where pid=? and id=?',(dumps(spec),pid,'head_writer'))
    signature,ids=s.inputs_signature(pid,'head_writer')
    assert a['artifact_id'] in ids
    s.approve(pid,'preproduction_content','head_writer',signature)
    assert s.gate_ok(pid,'preproduction_content','head_writer')


def test_partial_never_becomes_stage_pass(revision):
    s,pid,a=scoped_report(revision,'partial')
    assert not state(s.store,pid)['preproduction_content_accepted']
    with pytest.raises(ValueError):s.approve(pid,'preproduction_content','head_writer','unknown')


def test_obligations_idempotent_block_final_and_reject_mock_closure(revision):
    s,pid,aid,_=revision
    items=[{'stage':'production_review','source_field':'issues','source_index':0,
        'required_evidence':'actual narration with measured timing'}]
    one=register_obligations(s,pid,aid,items)
    assert register_obligations(s,pid,aid,items)==one
    assert len(state(s.store,pid)['unresolved_review_obligations'])==1
    with pytest.raises(ValueError,match='Final release'):s.inputs_signature(pid,'*')
    with pytest.raises(ValueError):close_obligation(s,pid,one[0]['id'],aid)


def test_review_input_supersession_revokes_stage_pass(revision):
    s,pid,a=scoped_report(revision)
    assert state(s.store,pid)['preproduction_content_accepted']
    body=s.store.body(pid);body['superseded_artifacts'].append(a['parent_artifact_ids'][0]);s.store.put(pid,body)
    assert not state(s.store,pid)['preproduction_content_accepted']


def test_implicit_review_gate_cycle_rejected(revision):
    s,pid,_,_=revision
    tasks=[ProductionTask.model_validate(t['spec']) for t in s.store.tasks(pid)]
    for t in tasks:
        if t.role_id=='head_writer':t.gates=['preproduction_content']
        if t.role_id=='content_reviewer':t.stage='preproduction_review'
    with pytest.raises(ValueError,match='Cyclic review gate'):
        validate_plan(TeamPlan(source='mock',tasks=tasks),s.registry,pid,s.artifacts)


@pytest.mark.parametrize('open_issue',[False,True])
def test_obligation_closure_requires_scope_and_is_revoked_by_stale_inputs(revision,open_issue):
    s,pid,aid,_=revision
    item=register_obligations(s,pid,aid,[{'stage':'production_review','source_field':'issues','source_index':0,
        'required_role':'content_reviewer','required_evidence':'explicit source confirmation','required_artifact_types':[]}])[0]
    a,p=s.artifacts.verify(pid,aid);doc=json.loads(p.read_text(encoding='utf8'));doc.update(verdict='pass',issues=doc['issues'] if open_issue else [])
    file=s.store.root/'fixture-real-tagged.json';file.write_text(json.dumps(doc),encoding='utf8')
    task=s.store.task(pid,a['creator_task_id']);spec=dict(task['spec'],stage='production_review',objective='Test fixture '+item['id'])
    s.store.db.execute('update tasks set spec=? where pid=? and id=?',(dumps(spec),pid,spec['task_id']))
    # Synthetic isolated fixture with a real evidence tag exercises the acceptance path.
    # It is not a model request and never touches the real production database.
    report=s.artifacts.register(pid,file,'content-review.json',slot=a['slot'],creator_role='content_reviewer',
        creator_task_id=a['creator_task_id'],parents=a['parent_artifact_ids'],validated=True,evidence_source='real')
    s.store.update_task(pid,a['creator_task_id'],artifact_ids=[report['artifact_id']])
    if open_issue:
        with pytest.raises(ValueError):close_obligation(s,pid,item['id'],report['artifact_id'])
        assert state(s.store,pid)['unresolved_review_obligations']
        return
    close_obligation(s,pid,item['id'],report['artifact_id'])
    assert not state(s.store,pid)['unresolved_review_obligations']
    assert not state(s.store,pid)['final_release_accepted']
    body=s.store.body(pid);body.setdefault('superseded_artifacts',[]).append(report['parent_artifact_ids'][0]);s.store.put(pid,body)
    assert len(state(s.store,pid)['unresolved_review_obligations'])==1


def test_a_pass_with_unresolved_content_issues_cannot_open_preproduction(revision):
    s,pid,a=scoped_report(revision)
    _,path=s.artifacts.verify(pid,a['artifact_id']);doc=json.loads(path.read_text(encoding='utf8'))
    doc['issues']=[dict(severity='minor',location='S1',issue='unfixed',evidence='E1',fix='fix first')]
    file=s.store.root/'issue-fixture.json';file.write_text(json.dumps(doc),encoding='utf8')
    report=s.artifacts.register(pid,file,'content-review.json',slot=a['slot'],creator_role='content_reviewer',
        creator_task_id=a['creator_task_id'],parents=a['parent_artifact_ids'],validated=True,evidence_source='mock')
    s.store.update_task(pid,a['creator_task_id'],artifact_ids=[report['artifact_id']])
    assert not state(s.store,pid)['preproduction_content_accepted']


def test_new_input_version_revokes_review_without_rewriting_old_artifact(revision):
    s,pid,a=scoped_report(revision)
    assert state(s.store,pid)['preproduction_content_accepted']
    source=s.store.artifact(pid,a['parent_artifact_ids'][0]);_,path=s.artifacts.verify(pid,source['artifact_id'])
    s.artifacts.register(pid,path,source['artifact_type'],slot=source['slot'],validated=True,evidence_source='mock')
    assert not state(s.store,pid)['preproduction_content_accepted']
    assert s.artifacts.verify(pid,a['artifact_id'])[0]['content_hash']==a['content_hash']


def test_real_preproduction_cannot_omit_scope_gate(team):
    store,registry,pid,_,s=team
    from tools.acceptance_collaboration import mock_seeds
    from trendflow.collaboration.preproduction import preproduction_plan
    plan=preproduction_plan(registry,pid,mock_seeds(store,registry,pid),mock=True)
    plan.source='user_approved'
    with pytest.raises(ValueError,match='scoped content gate'):
        validate_plan(plan,registry,pid,s.artifacts)
