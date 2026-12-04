import copy
import json
from pathlib import Path
import pytest
from agent_helpers import make_registry, run
from trendflow.collaboration import CollaborationStore, Scheduler
from trendflow.collaboration.mock import MockRuntime
from trendflow.collaboration.models import ProductionTask, InputBinding
from trendflow.collaboration.planning import install_plan
from trendflow.collaboration.templates import minimal_ada_plan
from trendflow.collaboration.revisions import propose, confirm
from tools.acceptance_collaboration import mock_seeds


def execute(scheduler, pid, tid):
    spec = scheduler.store.task(pid, tid)['spec']
    for gate in spec['gates']:
        scheduler.approve(pid, gate, tid, scheduler.inputs_signature(pid, tid)[0])
    scheduler.authorize(pid, tid, scheduler.preview(pid, tid, single_task=True), paid=True)
    run(scheduler.run_once(pid, tid))
    return scheduler.store.task(pid, tid)


@pytest.fixture
def revision(tmp_path):
    registry = make_registry(tmp_path)
    from trendflow.agents import AgentRegistry
    from trendflow.gateway import Registry
    # CLI always reloads persisted defaults before fingerprinting.
    registry = AgentRegistry(registry.path, gateway=Registry(registry.path.parent))
    store = CollaborationStore(tmp_path/'state')
    pid = store.create('Revision fixture', 'mock')
    s = Scheduler(store, MockRuntime(registry))
    seeds = mock_seeds(store, registry, pid, media=False)
    install_plan(store, registry, s.artifacts, pid, minimal_ada_plan(registry, pid, seeds))
    for tid in ('hook_director', 'head_writer', 'storyboard_director', 'content_reviewer'):
        assert execute(s, pid, tid)['status'] == 'completed'
    report = next(a for a in store.artifacts(pid) if a['artifact_type']=='content-review.json')
    source = tmp_path/'review.json'
    value = json.loads(s.artifacts.verify(pid, report['artifact_id'])[1].read_text(encoding='utf8'))
    value.update(verdict='revise', issues=[dict(severity='minor', location='segment',
        issue='Tighten attribution', evidence='E1', fix='Retain source attribution')])
    source.write_text(json.dumps(value), encoding='utf8')
    report = s.artifacts.register(pid, source, 'content-review.json', slot=report['slot'],
        creator_role='content_reviewer', creator_task_id='content_reviewer',
        parents=report['parent_artifact_ids'], schema=registry.get('content_reviewer').output_schema['properties']['deliverables']['properties']['content-review.json'],
        evidence_source='mock')
    store.update_task(pid, 'content_reviewer', artifact_ids=[report['artifact_id']])
    script = next(a for a in store.artifacts(pid) if a['artifact_type']=='script.json')
    script_value = json.loads(s.artifacts.verify(pid, script['artifact_id'])[1].read_text(encoding='utf8'))
    s.artifacts.freeze(pid, [a['artifact_id'] for a in store.artifacts(pid) if a['artifact_type'] in ('script.json','narration.md')])
    yield s, pid, report['artifact_id'], script_value['segments'][0]['id']
    store.close()


def test_confirmation_versions_staleness_and_new_review(revision):
    s, pid, report, segment = revision
    old = {a['artifact_id']: a['content_hash'] for a in s.store.artifacts(pid)}
    p = propose(s, pid, report, [segment], [0])
    assert len(s.store.tasks(pid))==4
    c = confirm(s, pid, p, p['signature'])
    assert confirm(s, pid, p, p['signature'])==c
    assert len(s.store.tasks(pid))==7
    assert not s.store.db.execute('select 1 from grants where task=?',(c['task_ids'][0],)).fetchone()
    writer = execute(s,pid,c['task_ids'][0])
    assert writer['status']=='completed',writer
    for aid in writer['artifact_ids']:
        a=s.store.artifact(pid,aid)
        assert a['version']==2
    for aid,h in old.items():
        assert s.artifacts.verify(pid,aid)[0]['content_hash']==h
    # A completed old review cannot fulfill the new reviewer dependency.
    assert s.store.task(pid,c['task_ids'][2])['status']!='completed'
    assert execute(s,pid,c['task_ids'][1])['status']=='completed'
    assert execute(s,pid,c['task_ids'][2])['status']=='completed'
    assert s.store.artifact(pid,s.store.task(pid,c['task_ids'][2])['artifact_ids'][0])['version']==3


def test_tampered_confirmation_and_invalid_scope(revision):
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0])
    changed=copy.deepcopy(p);changed['cycle']['segments']=['unknown']
    with pytest.raises(ValueError):confirm(s,pid,changed,p['signature'])
    with pytest.raises(ValueError):propose(s,pid,report,['unknown'],[0])
    with pytest.raises(ValueError):propose(s,pid,report,[segment],[9])
    with pytest.raises(ValueError):propose(s,pid,report,[segment],[0],3)
    assert len(s.store.tasks(pid))==4


def test_stale_inputs_block_and_single_attempt(revision):
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
    assert execute(s,pid,c['task_ids'][0])['status']=='completed'
    old_spec=ProductionTask.model_validate(s.store.task(pid,'content_reviewer')['spec'])
    with pytest.raises(ValueError,match='Superseded'):
        s._stage(pid,old_spec,s.store.root/'stale')
    # No new round until the current independent reviewer has completed.
    with pytest.raises(ValueError):propose(s,pid,report,[segment],[0])


def test_failed_revision_cannot_be_automatically_retried(revision):
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
    s.runtime.failures['head_writer']='timeout'
    assert execute(s,pid,c['task_ids'][0])['status']=='failed'
    with pytest.raises(ValueError,match='one attempt'):
        s.retry_task(pid,c['task_ids'][0],'try again')
    assert len(s.store.attempts(pid,c['task_ids'][0]))==1
    assert not s.store.body(pid).get('superseded_artifacts')


def test_dual_registration_is_atomic(revision, monkeypatch):
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
    count=len(s.store.artifacts(pid))
    register=s.artifacts.register
    seen=[]
    def fail_second(*args,**kwargs):
        seen.append(True)
        if len(seen)==2:
            raise ValueError('offline simulated registration failure')
        return register(*args,**kwargs)
    monkeypatch.setattr(s.artifacts,'register',fail_second)
    assert execute(s,pid,c['task_ids'][0])['status']=='failed'
    assert len(s.store.artifacts(pid))==count
    assert not s.store.body(pid).get('superseded_artifacts')


def test_round_limit_and_latest_report_required(revision):
    s,pid,report,segment=revision
    for number in (1,2):
        p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
        for tid in c['task_ids']:
            assert execute(s,pid,tid)['status']=='completed'
        report=s.store.task(pid,c['task_ids'][2])['artifact_ids'][0]
        artifact,path=s.artifacts.verify(pid,report)
        # Fixture-only next review report, registered as a new immutable artifact.
        value=json.loads(path.read_text(encoding='utf8'));value['verdict']='revise'
        value['issues']=[dict(severity='minor',location='segment',issue='fixture',evidence='E1',fix='fixture')]
        source=s.store.root/'next-review.json';source.write_text(json.dumps(value),encoding='utf8')
        a=s.artifacts.register(pid,source,'content-review.json',slot=artifact['slot'],
            creator_role='content_reviewer',creator_task_id=c['task_ids'][2],
            parents=artifact['parent_artifact_ids'],validated=True,evidence_source='mock')
        report=a['artifact_id']
        s.store.update_task(pid,c['task_ids'][2],artifact_ids=[report])
    with pytest.raises(ValueError,match='limit'):
        propose(s,pid,report,[segment],[0])
def test_revision_rejects_output_outside_confirmed_scope(revision):
    import hashlib
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
    original=s.runtime.run
    async def out_of_scope(task,workspace,**flags):
        result=await original(task,workspace,**flags)
        for artifact in result.artifacts:
            if artifact['path'].endswith('script.json'):
                path=Path(artifact['path'])
                value=json.loads(path.read_text(encoding='utf8'))
                value['title']='Unapproved changed title'
                path.write_text(json.dumps(value),encoding='utf8')
                artifact['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        return result
    s.runtime.run=out_of_scope
    row=execute(s,pid,c['task_ids'][0])
    assert row['status']=='failed' and row['reason']['code']=='REVISION_SCOPE_EXCEEDED'
    assert not row['artifact_ids']
    assert not s.store.body(pid).get('superseded_artifacts')
def test_cli_accepts_the_reviewed_preview_wrapper(revision):
    from types import SimpleNamespace
    from trendflow.collaboration.cli import run as cli_run
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0])
    file=s.store.root/'scope.json'
    file.write_text(json.dumps({'proposal':p}),encoding='utf8')
    from trendflow.agents import AgentRegistry
    from trendflow.gateway import Registry
    rr=AgentRegistry(s.registry.path,gateway=Registry(s.registry.path.parent))
    fresh=Scheduler(s.store,MockRuntime(rr))
    other=propose(fresh,pid,report,[segment],[0])
    assert p['models']==other['models'], [(a,b) for a,b in zip(p['models'],other['models']) if a!=b]
    result=cli_run(SimpleNamespace(production_action='revision-confirm',production_id=pid,
        data_dir=str(s.store.root),config_dir=str(s.registry.path.parent),
        file=str(file),signature=p['signature']))
    assert result['signature']==p['signature']
    assert len(s.store.tasks(pid))==7
    assert len(s.runtime.calls)==4  # Only the fixture's original four mock tasks.


def test_reviewer_receives_actual_manuscript_and_storyboard(revision):
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
    assert execute(s,pid,c['task_ids'][0])['status']=='completed'
    assert execute(s,pid,c['task_ids'][1])['status']=='completed'
    spec=ProductionTask.model_validate(s.store.task(pid,c['task_ids'][2])['spec'])
    inputs,records,data=s._stage(pid,spec,s.store.root/'review-stage')
    serialized=json.dumps(data,ensure_ascii=False)
    for producer in c['task_ids'][:2]:
        for aid in s.store.task(pid,producer)['artifact_ids']:
            assert aid in serialized
            assert aid in {r['artifact_id'] for r in records}
    assert all(name in serialized for name in ('script.json','narration.md','storyboard.json'))
def test_minor_storyboard_only_cycle_preserves_manuscript(revision):
    from trendflow.collaboration.revisions import propose_storyboard_revision
    s,pid,report,segment=revision
    p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
    for tid in c['task_ids']:assert execute(s,pid,tid)['status']=='completed'
    writer_ids=s.store.task(pid,c['task_ids'][0])['artifact_ids']
    aid=s.store.task(pid,c['task_ids'][-1])['artifact_ids'][0]
    a,path=s.artifacts.verify(pid,aid);value=json.loads(path.read_text(encoding='utf8'))
    value.update(verdict='partial',issues=[dict(severity='minor',location='storyboard.json shots[0]',issue='fixture',evidence='E1',fix='fixture')])
    src=s.store.root/'board-review.json';src.write_text(json.dumps(value),encoding='utf8')
    report=s.artifacts.register(pid,src,'content-review.json',slot=a['slot'],creator_role='content_reviewer',
        creator_task_id=c['task_ids'][-1],parents=a['parent_artifact_ids'],validated=True,evidence_source='mock')
    s.store.update_task(pid,c['task_ids'][-1],artifact_ids=[report['artifact_id']])
    p=propose_storyboard_revision(s,pid,report['artifact_id'],[0]);c2=confirm(s,pid,p,p['signature'])
    assert len(c2['task_ids'])==2 and all('head_writer' not in t for t in c2['task_ids'])
    for tid in c2['task_ids']:assert execute(s,pid,tid)['status']=='completed'
    assert not set(writer_ids)&set(s.store.body(pid)['superseded_artifacts'])
    with pytest.raises(ValueError):propose_storyboard_revision(s,pid,report['artifact_id'],[0])


def test_partial_report_is_not_a_supervisor_pass(revision):
    s,pid,report,segment=revision
    snapshot=s.store.snapshot(pid)
    assert snapshot['content_revision_required']
    assert not snapshot['content_review_accepted']
    p=propose(s,pid,report,[segment],[0]);c=confirm(s,pid,p,p['signature'])
    assert execute(s,pid,c['task_ids'][0])['status']=='completed'
    snapshot=s.store.snapshot(pid)
    assert all(r['artifact_id']!=report for r in snapshot['current_review_outcomes'])
