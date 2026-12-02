import asyncio
import json
import os
import shutil
from pathlib import Path
import time
from typing import TypedDict

import psutil
from langgraph.graph import StateGraph,START,END
from langgraph.types import interrupt,Command
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from ..config import ROOT
from ..resource_gate import HeavyWorkGate
from ..service import now,save
from .models import NeedsHuman,ProductionCancelled,STAGES
from .store import ProductionStore
from .services import ProductionServices,read


class GraphState(TypedDict):
    task:dict


def review_route(task,report,maximum=2):
    if report.get('repair_tasks') or not report['technical']['passed']:
        return 'repair' if len(task.revisions)<maximum else 'human'
    if task.options.get('manual_feedback') or (task.options.get('feedback_test') and not task.revisions):
        return 'repair' if len(task.revisions)<maximum else 'human'
    return 'delivery'


class StageMeter:
    def __init__(self):self.started=time.monotonic();self.peak=0;self.min_available=None;self.cpu=[];self.stop=False
    async def watch(self):
        proc=psutil.Process();psutil.cpu_percent()
        while not self.stop:
            rss=0
            for child in [proc,*proc.children(recursive=True)]:
                try:rss+=child.memory_info().rss
                except psutil.Error:pass
            self.peak=max(self.peak,rss);available=psutil.virtual_memory().available
            self.min_available=min(self.min_available or available,available);self.cpu.append(psutil.cpu_percent())
            await asyncio.sleep(.25)
    def report(self):
        return {'elapsed_seconds':time.monotonic()-self.started,'windows_process_tree_peak_rss_mib':self.peak/2**20,
            'minimum_system_available_memory_mib':(self.min_available or 0)/2**20,'average_system_cpu_percent':sum(self.cpu)/max(1,len(self.cpu)),
            'memory_scope':'Sum of Windows worker descendants RSS; shared pages may overcount. Linux App Server RSS is not separately measured; system available memory includes WSL VM pressure.'}


def make_graph(services,checkpointer):
    graph=StateGraph(GraphState);store=services.store
    def node(name):
        async def execute(state,config):
            task=store.get(state['task']['task_id']);services.task=task
            if (services.p/'pipeline-cancel.request').exists():raise ProductionCancelled('Cancellation requested before '+name)
            step=config.get('metadata',{}).get('langgraph_step')
            prior=next((metric for metric in task.stage_metrics if metric.get('stage')==name and metric.get('graph_step')==step and metric.get('status')=='completed'),None)
            if prior:
                store.event(task,'completed_stage_reused',{'stage':name,'graph_step':step})
            else:
                task.stage=name;task.status='running';store.put(task);store.event(task,'stage_started',{'graph_step':step})
                meter=StageMeter();watch=asyncio.create_task(meter.watch());issue=None;error=None;was_cancelled=False
                attempt=store.db.execute('INSERT INTO stage_attempts(task_id,stage,started_at,status) VALUES(?,?,?,?)',(task.task_id,name,now(),'running')).lastrowid;store.db.commit()
                try:
                    available=psutil.virtual_memory().available/2**20
                    if name in ('voice','music','animation','render') and available<services.config['min_available_memory_mib']:raise NeedsHuman('Insufficient available memory; no heavy work started')
                    if name in ('voice','music','animation','render') and shutil.disk_usage(services.p).free/2**20<services.config.get('min_free_disk_mib',768):raise NeedsHuman('Insufficient workspace disk space; no heavy work started')
                    await getattr(services,name)()
                except NeedsHuman as exc:issue=str(exc)
                except asyncio.CancelledError:was_cancelled=True
                except Exception as exc:error=exc
                finally:
                    meter.stop=True;await watch
                was_cancelled=was_cancelled or (services.p/'pipeline-cancel.request').exists()
                metrics=dict(stage=name,graph_step=step,status='cancelled' if was_cancelled else 'waiting_human' if issue else 'failed' if error else 'completed',**meter.report())
                task.stage_metrics.append(metrics)
                detail={'type':type(error).__name__,'message':str(error)} if error else {'type':'NeedsHuman','message':issue} if issue else None
                with store.db:store.db.execute('UPDATE stage_attempts SET finished_at=?,status=?,metrics_json=?,error_json=? WHERE id=?',(now(),metrics['status'],json.dumps(metrics),json.dumps(detail) if detail else None,attempt))
                if detail:
                    task.errors.append({'stage':name,'at':now(),**detail});task.status='waiting_human' if issue else 'failed'
                store.put(task);store.event(task,'stage_finished',{'metrics':metrics,'error':detail})
                if was_cancelled:raise ProductionCancelled('Cancelled during '+name)
                if error:raise error
                if issue:
                    # GraphInterrupt must not be caught as an application error.
                    interrupt({'task_id':task.task_id,'stage':name,'reason':issue,'resume':'pipeline resume; paid/uncertain requests require explicit flags'})
                    # If a resumed invocation still reaches this unresolved
                    # gate, never advance to a later production stage.
                    raise NeedsHuman('Requirement remains unresolved after resume: '+issue)
            if task.options.get('stop_after')==name:
                task.status='waiting_human';store.put(task)
                interrupt({'task_id':task.task_id,'stage':name,'reason':'Requested stage breakpoint; artifacts already persisted'})
            return {'task':task.model_dump(mode='json')}
        return execute
    for name in STAGES:graph.add_node(name,node(name))
    async def human(state):
        task=store.get(state['task']['task_id']);task.status='waiting_human';store.put(task)
        interrupt({'task_id':task.task_id,'stage':'review','reason':'Maximum2 automatic revisions reached; inspect report and provide explicit manual feedback'})
        return {'task':task.model_dump(mode='json')}
    graph.add_node('human',human)
    graph.add_conditional_edges(START,lambda state:'repair' if state['task']['options'].get('manual_feedback') else 'collection',{'repair':'repair','collection':'collection'})
    ordered=STAGES[:STAGES.index('review')+1]
    for a,b in zip(ordered,ordered[1:]):graph.add_edge(a,b)
    async def route(state):
        task=store.get(state['task']['task_id']);report=read(Path(task.workspace)/task.review_report)
        return review_route(task,report,services.config['max_auto_revisions'])
    graph.add_conditional_edges('review',route,{'repair':'repair','human':'human','delivery':'delivery'})
    graph.add_edge('repair','render');graph.add_edge('human',END);graph.add_edge('delivery',END)
    return graph.compile(checkpointer=checkpointer)


async def execute(identifier,*,resume=False):
    store=ProductionStore();task=store.get(identifier);p=Path(task.workspace);services=ProductionServices(task,store)
    cancelled=None
    try:
        with HeavyWorkGate('production',path=ROOT/'data/production.lock',timeout=0):
            with store.db:store.db.execute('UPDATE stage_attempts SET status=?,metrics_json=? WHERE task_id=? AND status=?',('interrupted',json.dumps({'observed_interruption_at':now(),'actual_end_time':None}),identifier,'running'))
            task.worker_pid=os.getpid();task.worker_created=psutil.Process().create_time();task.status='running';store.put(task)
            async with AsyncSqliteSaver.from_conn_string(str(ROOT/'data/production-checkpoints.sqlite3')) as saver:
                graph=make_graph(services,saver);config={'configurable':{'thread_id':identifier},'recursion_limit':60}
                snapshot=await graph.aget_state(config)
                if resume and snapshot.next:
                    pending_interrupt=any(t.interrupts for t in snapshot.tasks)
                    supplied=Command(resume={'continue':True}) if pending_interrupt else None
                else:supplied={'task':task.model_dump(mode='json')}
                work=asyncio.create_task(graph.ainvoke(supplied,config,durability='sync'))
                async def cancellation():
                    while not work.done():
                        if (p/'pipeline-cancel.request').exists():
                            (p/'cancel.request').touch()
                            if services.exe:await services.exe.interrupt()
                            work.cancel();return
                        await asyncio.sleep(.2)
                cancelled=asyncio.create_task(cancellation())
                try:await work
                except asyncio.CancelledError:raise ProductionCancelled('Pipeline interrupted; completed checkpoints and audio reservations retained')
    except ProductionCancelled as exc:
        task=store.get(identifier);task.status='cancelled';task.errors.append({'stage':task.stage,'at':now(),'type':'ProductionCancelled','message':str(exc)});store.put(task);store.event(task,'cancelled',{'reason':str(exc)})
    except Exception as exc:
        task=store.get(identifier);task.status='failed';task.errors.append({'stage':task.stage,'at':now(),'type':type(exc).__name__,'message':str(exc)});store.put(task);store.event(task,'pipeline_failed',{'type':type(exc).__name__,'message':str(exc)})
    finally:
        if cancelled:cancelled.cancel()
        await services.close();store.close()
