import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from trendflow.production.models import ProductionTask,NeedsHuman,STAGES
from trendflow.production.store import ProductionStore
from trendflow.production.workflow import make_graph,review_route
from trendflow.production.research import validate_facts
from trendflow.production.reviewer import caption_checks,timeline_checks
from trendflow.production.cli import owned_worker
from trendflow.service import save


def test_task_protocol_rejects_paths_as_ids_and_preserves_all_artifact_fields(tmp_path):
    with pytest.raises(ValidationError):ProductionTask(task_id='../secrets',workspace=str(tmp_path))
    task=ProductionTask(task_id='a'*32,workspace=str(tmp_path))
    assert task.human_review_required and not task.videos
    assert all(key in task.model_dump() for key in ('evidence','speech_timeline','shots','model_consumption','errors','revisions'))


def test_research_requires_literal_evidence_and_attribution():
    source={'id':'primary','body':'This research preview may be incomplete or inaccurate.'}
    report={'facts':[{'id':f'F{i}','statement':'Source reports a research preview','source_id':'primary','quote':'research preview','attribution_required':True} for i in range(3)]}
    assert validate_facts(report,[source])==report
    report['facts'][0]['quote']='perfectly verified experiment'
    with pytest.raises(ValueError):validate_facts(report,[source])
    report['facts'][0]['quote']='research preview';report['facts'][0]['attribution_required']=False
    with pytest.raises(ValueError):validate_facts(report,[source])


def test_actual_caption_geometry_and_text_fail_closed():
    element={'visible':True,'text':'实际字幕','font_size':52,'scroll_overflow':False,'rect':{'left':120,'right':1800,'top':900,'bottom':1000}}
    page={'layout':[{'caption_id':1,'at':1.5,'expected':'实际字幕','elements':[element]}]}
    assert caption_checks(page,[{}],1920,1080)==[]
    element['rect']['right']=1930
    assert any('outside' in r['issue'] for r in caption_checks(page,[{}],1920,1080))
    element['text']='伪造字幕'
    assert any('differs' in r['issue'] for r in caption_checks(page,[{}],1920,1080))


def test_timeline_checks_never_invent_normalized_word_alignment():
    timing={'duration':2,'segments':[{'text':'AI','start':0,'end':2,'timestamps':[{'text':'A I','start':0,'end':2}],'alignment_basis':'phonetic_unverified'}]}
    checks=timeline_checks(timing,[{'text':'AI','start':0,'end':2}],[{'start':0,'end':4}],4)
    assert not checks['provider_timing_matches_script']
    assert checks['shot_timeline_contiguous']


def test_two_revision_limit_and_human_coverage_are_explicit(tmp_path):
    task=ProductionTask(task_id='b'*32,workspace=str(tmp_path),options={'feedback_test':True})
    assert review_route(task,{'technical':{'passed':True},'repair_tasks':[]})=='repair'
    task.revisions=[{'round':1},{'round':2}]
    assert review_route(task,{'technical':{'passed':False},'repair_tasks':[{}]})=='human'
    assert review_route(task,{'technical':{'passed':True},'repair_tasks':[]})=='delivery'


def test_worker_ownership_rejects_reused_or_unset_pid(tmp_path):
    task=ProductionTask(task_id='c'*32,workspace=str(tmp_path))
    assert not owned_worker(task)
    import os
    task.worker_pid=os.getpid();task.worker_created=1
    assert not owned_worker(task)


def test_consumption_counts_internal_coding_requests_and_keeps_threads_separate(tmp_path):
    from trendflow.production.services import ProductionServices
    task=ProductionTask(task_id='e'*32,workspace=str(tmp_path))
    task.model_consumption=[
        {'turn_id':'t1','session_id':'a','usage':{'total':{'inputTokens':100,'outputTokens':20,'totalTokens':120},'last':{'inputTokens':100}}},
        {'turn_id':'t2','session_id':'a','usage':{'total':{'inputTokens':1000,'outputTokens':100,'totalTokens':1100},'last':{'inputTokens':5}}},
        {'turn_id':'review','session_id':'b','usage':{'total':{'inputTokens':50,'outputTokens':10,'totalTokens':60}}},
    ]
    obj=object.__new__(ProductionServices);obj.task=task;obj.p=tmp_path;obj.config={'model':'test-fixture'}
    report=obj.usage_report()
    assert report['thread_total_deltas_summed']['inputTokens']==1050
    assert report['thread_total_deltas_summed']['totalTokens']==1160
    assert report['actual_app_server_turns']==3


def test_cancel_cooperatively_stops_only_owned_fixture_worker(tmp_path):
    import subprocess,sys,time
    import psutil
    from trendflow.production.cli import cancel_owned_worker
    # Explicit test process, no Codex/API/video work.
    script='import pathlib,time; p=pathlib.Path("pipeline-cancel.request"); pathlib.Path("ready").touch();\nwhile not p.exists(): time.sleep(.02)'
    child=subprocess.Popen([sys.executable,'-c',script],cwd=tmp_path)
    try:
        deadline=time.monotonic()+5
        while not (tmp_path/'ready').exists() and time.monotonic()<deadline:time.sleep(.02)
        task=ProductionTask(task_id='f'*32,workspace=str(tmp_path),worker_pid=child.pid,worker_created=psutil.Process(child.pid).create_time())
        assert not cancel_owned_worker(task)
        child.wait(timeout=3)
        assert (tmp_path/'pipeline-cancel.request').exists()
    finally:
        if child.poll() is None:child.kill();child.wait(timeout=3)


def test_legacy_lock_recovers_only_empty_readonly_placeholder(tmp_path):
    import stat
    from trendflow.production.services import prepare_legacy_lock
    lock=tmp_path/'.running';lock.write_bytes(b'');lock.chmod(stat.S_IREAD)
    prepare_legacy_lock(tmp_path);assert lock.is_dir();lock.rmdir()
    lock.write_text('unexpected user content')
    with pytest.raises(ValueError):prepare_legacy_lock(tmp_path)
    assert lock.read_text()=='unexpected user content'


def test_failed_revision_preserves_requested_feedback_for_resume(tmp_path):
    from trendflow.production.services import ProductionServices
    task,store=setup_fixture(tmp_path)
    for folder in ('audio','out','requirements'):(tmp_path/folder).mkdir()
    (tmp_path/'audio/narration.wav').write_bytes(b'Unit audio hash fixture')
    (tmp_path/'out/final.mp4').write_bytes(b'Unit video hash fixture, not a real acceptance video')
    save(tmp_path/'requirements/request.json',{'duration':47})
    save(tmp_path/'qa/fixture-review.json',{'repair_tasks':[]})
    task.review_report='qa/fixture-review.json';task.options['manual_feedback']='Fix actual crowded labels at9.8s';store.put(task)
    service=ProductionServices(task,store)
    async def failed(*args):raise RuntimeError('Injected pre-model fixture failure')
    service.legacy_operation=failed
    async def exercise():
        with pytest.raises(RuntimeError):await service.repair()
        assert task.options['manual_feedback']=='Fix actual crowded labels at9.8s'
        assert not task.revisions
    try:asyncio.run(exercise())
    finally:store.close()


def test_render_cache_invalidates_when_only_audio_mix_changes(tmp_path):
    from trendflow.production.services import render_input_hash
    for folder in ('src','audio','requirements'):(tmp_path/folder).mkdir()
    (tmp_path/'src/index.html').write_text('Unit source fixture')
    (tmp_path/'audio/final.wav').write_bytes(b'Unit mix1')
    save(tmp_path/'requirements/request.json',{'duration':47})
    before=render_input_hash(tmp_path);(tmp_path/'audio/final.wav').write_bytes(b'Unit mix2')
    assert render_input_hash(tmp_path)!=before


def test_resume_delivered_task_never_starts_another_worker(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from trendflow.production import cli
    task,store=setup_fixture(tmp_path);task.status='delivered';store.put(task)
    monkeypatch.setattr(cli,'ProductionStore',lambda:store)
    monkeypatch.setattr(cli,'launch',lambda *a,**kw:pytest.fail('Must not restart completed production'))
    with pytest.raises(RuntimeError,match='already delivered'):cli.main(SimpleNamespace(pipeline_action='resume',task_id=task.task_id))


def test_interrupted_started_turn_without_usage_is_unknown_not_free(tmp_path):
    from trendflow.production.services import ProductionServices
    (tmp_path/'logs').mkdir()
    event={'time':'2026-12-01T12:00:00Z','active_turn_id':'cancelled-turn','session_id':'s'}
    (tmp_path/'logs/pipeline-app-server.jsonl').write_text(json.dumps(event)+'\n')
    task=ProductionTask(task_id='a'*32,workspace=str(tmp_path));obj=object.__new__(ProductionServices);obj.task=task;obj.p=tmp_path;obj.config={'model':'fixture'}
    report=obj.usage_report()
    assert report['actual_app_server_turns']==1
    assert not report['token_measurement_complete']
    assert report['turns_without_reported_totals']==['cancelled-turn']
    assert report['turns'][0]['measured_stage_token_delta'] is None


def test_other_topics_are_not_forced_into_autofa_story_and_authoring_defers_encoding(tmp_path):
    from trendflow.production.services import ProductionServices
    task,store=setup_fixture(tmp_path);task.topic={'title':'量子点为什么改变颜色'}
    for folder in ('research','requirements','src','storyboard'):(tmp_path/folder).mkdir()
    save(tmp_path/'research/report.json',{'summary':'Synthetic orchestration fixture only'})
    save(tmp_path/'requirements/request.json',{'duration':47})
    service=ProductionServices(task,store)
    async def author_only(action,feedback):
        instructions=(tmp_path/'requirements/production.md').read_text(encoding='utf-8')
        assert task.topic['title'] in instructions and 'commissioned AutoFA' not in instructions
        assert json.loads((tmp_path/'requirements/request.json').read_text())['author_only']
        save(tmp_path/'storyboard/shots.json',{'shots':[{'id':'unit','start':0,'end':47}]})
        (tmp_path/'src/index.html').write_text('Unit source fixture only')
    service.legacy_operation=author_only
    try:asyncio.run(service.animation());assert task.shots
    finally:store.close()


class FixtureServices:
    """Synthetic orchestration test only, never an actual acceptance video."""
    def __init__(self,task,store,fail_once=None):
        self.task=task;self.store=store;self.p=Path(task.workspace);self.config={'min_available_memory_mib':0,'min_free_disk_mib':0,'max_auto_revisions':2};self.calls=[];self.fail_once=fail_once
    def __getattr__(self,name):
        if name not in STAGES:raise AttributeError(name)
        async def call():
            self.calls.append(name)
            if name==self.fail_once:self.fail_once=None;raise RuntimeError('Injected reversible unit fixture failure')
            if name=='review':
                self.task.review_report='qa/fixture-review.json';save(self.p/self.task.review_report,{'technical':{'passed':True},'repair_tasks':[]})
            if name=='repair':self.task.revisions.append({'round':1,'fixture':True})
            if name=='delivery':self.task.status='delivered'
        return call


def setup_fixture(tmp_path):
    (tmp_path/'logs').mkdir();(tmp_path/'qa').mkdir()
    store=ProductionStore(tmp_path/'production.sqlite3');task=ProductionTask(task_id='d'*32,workspace=str(tmp_path))
    store.put(task);return task,store


def test_real_langgraph_sqlite_checkpoint_recovers_failed_node_without_repeating_prior_nodes(tmp_path):
    async def exercise():
        task,store=setup_fixture(tmp_path);services=FixtureServices(task,store,fail_once='script')
        try:
            async with AsyncSqliteSaver.from_conn_string(str(tmp_path/'checkpoint.sqlite3')) as saver:
                graph=make_graph(services,saver);config={'configurable':{'thread_id':task.task_id}}
                with pytest.raises(RuntimeError):await graph.ainvoke({'task':task.model_dump(mode='json')},config,durability='sync')
                assert store.get(task.task_id).stage=='script'
                await graph.ainvoke(None,config,durability='sync')
                assert services.calls.count('collection')==1 and services.calls.count('research')==1
                assert services.calls.count('script')==2
                assert store.get(task.task_id).status=='delivered'
        finally:store.close()
    asyncio.run(exercise())


def test_langgraph_actual_interrupt_resumes_completed_stage_and_bounded_feedback_loop(tmp_path):
    async def exercise():
        task,store=setup_fixture(tmp_path);task.options={'stop_after':'research','feedback_test':True};store.put(task)
        services=FixtureServices(task,store)
        try:
            async with AsyncSqliteSaver.from_conn_string(str(tmp_path/'checkpoint.sqlite3')) as saver:
                graph=make_graph(services,saver);config={'configurable':{'thread_id':task.task_id},'recursion_limit':40}
                result=await graph.ainvoke({'task':task.model_dump(mode='json')},config,durability='sync')
                assert result.get('__interrupt__') and store.get(task.task_id).status=='waiting_human'
                latest=store.get(task.task_id);latest.options['stop_after']=None;latest.status='running';store.put(latest)
                await graph.ainvoke(Command(resume={'continue':True}),config,durability='sync')
                assert services.calls.count('research')==1
                assert services.calls.count('repair')==1 and services.calls.count('review')==2
                assert store.get(task.task_id).status=='delivered'
        finally:store.close()
    asyncio.run(exercise())


def test_unresolved_human_requirement_cannot_advance_to_voice_or_animation(tmp_path):
    async def exercise():
        task,store=setup_fixture(tmp_path);services=FixtureServices(task,store)
        async def gate():raise NeedsHuman('Unit fixture: no paid authorization')
        services.voice=gate
        try:
            async with AsyncSqliteSaver.from_conn_string(str(tmp_path/'checkpoint.sqlite3')) as saver:
                graph=make_graph(services,saver);config={'configurable':{'thread_id':task.task_id}}
                result=await graph.ainvoke({'task':task.model_dump(mode='json')},config)
                assert result.get('__interrupt__') and 'animation' not in services.calls
                with pytest.raises(NeedsHuman):await graph.ainvoke(Command(resume={'continue':True}),config)
                assert 'animation' not in services.calls
        finally:store.close()
    asyncio.run(exercise())
