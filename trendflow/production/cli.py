import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import psutil

from ..config import ROOT,Settings
from ..service import VideoService,save
from .models import ProductionTask
from .store import ProductionStore
from .services import read


def add_parser(sub):
    parser=sub.add_parser('pipeline',help='Local LangGraph production and review workflow')
    commands=parser.add_subparsers(dest='pipeline_action',required=True)
    for name in ('run','status','resume','cancel','review','revise','artifacts'):
        command=commands.add_parser(name)
        if name=='run':
            command.add_argument('topic',nargs='?');command.add_argument('--event-id');command.add_argument('--automatic',action='store_true');command.add_argument('--feedback-test',action='store_true')
            command.add_argument('--music-mode',choices=['original','library','hybrid'],default=None)
        else:command.add_argument('task_id')
        if name=='revise':command.add_argument('feedback')
        if name in ('run','resume','revise'):
            command.add_argument('--wait',action='store_true');command.add_argument('--allow-paid-voice',action='store_true',default=argparse.SUPPRESS)
            command.add_argument('--stop-after',choices=['research','script','fact_review','prosody','voice','render','review'])
        if name=='resume':command.add_argument('--retry-uncertain-model',action='store_true')


def owned_worker(task):
    if not task.worker_pid or not task.worker_created:return False
    try:return abs(psutil.Process(task.worker_pid).create_time()-task.worker_created)<.01 and psutil.Process(task.worker_pid).is_running()
    except psutil.Error:return False


def launch(task,store,resume=False):
    if owned_worker(task):raise RuntimeError('Production task is already running')
    p=Path(task.workspace);(p/'pipeline-cancel.request').unlink(missing_ok=True);(p/'cancel.request').unlink(missing_ok=True)
    task.status='queued';store.put(task);env=os.environ.copy();env['PYTHONPATH']=str(ROOT);env['PYTHONUTF8']='1'
    # LangGraph is local-only; do not auto-enable remote tracing from the host.
    for name in list(env):
        if name.startswith(('LANGCHAIN_','LANGSMITH_')):env.pop(name)
    env['LANGCHAIN_TRACING_V2']='false';env['LANGSMITH_TRACING']='false'
    command=[sys.executable,'-m','trendflow.production.worker',task.task_id]+(['--resume'] if resume else [])
    with (p/'logs/pipeline-worker.log').open('ab') as stream:
        process=subprocess.Popen(command,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=stream,stderr=stream,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    current=store.get(task.task_id)
    if current.status=='queued':
        current.worker_pid=process.pid
        try:current.worker_created=psutil.Process(process.pid).create_time()
        except psutil.Error:pass
        store.put(current)
    return process.pid


def cancel_owned_worker(task):
    """Bounded cooperative interrupt, then only the verified owned process tree."""
    p=Path(task.workspace);(p/'pipeline-cancel.request').touch();(p/'cancel.request').touch()
    deadline=time.monotonic()+8
    while owned_worker(task) and time.monotonic()<deadline:time.sleep(.2)
    if not owned_worker(task):return False
    process=psutil.Process(task.worker_pid)
    # Process objects preserve creation identity; do not kill by a recycled PID.
    children=process.children(recursive=True)
    for child in reversed(children):
        try:child.kill()
        except psutil.Error:pass
    try:process.kill()
    except psutil.Error:pass
    psutil.wait_procs([*children,process],timeout=3)
    return True


def main(args):
    store=ProductionStore()
    try:
        action=args.pipeline_action
        if action=='run':
            if not args.automatic and not args.topic and not args.event_id:raise ValueError('Provide topic/event-id or --automatic')
            config=read(ROOT/'config/production.json')
            settings=Settings(model=config['model'],timeout=config['animation_timeout_seconds'],voice_provider='minimax',allow_paid_voice=args.allow_paid_voice,
                voice_character_budget=config['voice_character_budget'],prosody_profile='B')
            service=VideoService(settings);identifier=service.create_video(args.topic or 'Autonomous evidence-backed topic',duration=60,prepare_only=True)
            p=service.workspace(identifier)
            for folder in ('research','logs','tools','.tmp','.cache','.config'): (p/folder).mkdir(exist_ok=True)
            task=ProductionTask(task_id=identifier,workspace=str(p),topic={'title':args.topic or '',**({'event_id':args.event_id} if args.event_id else {})},
                options={'automatic':args.automatic,'feedback_test':args.feedback_test,'allow_paid_voice':args.allow_paid_voice,'stop_after':args.stop_after,'music_mode':args.music_mode,
                    'voice_authorization':'Explicit production CLI opt-in; economical single-video scope, at most700 estimated billable characters and4 calls' if args.allow_paid_voice else 'not authorized'})
            store.put(task);pid=launch(task,store);result={'task_id':identifier,'pid':pid,'workspace':str(p)}
        else:
            task=store.get(args.task_id);p=Path(task.workspace);identifier=task.task_id
            if action in ('resume','revise'):
                if action=='resume' and task.status=='delivered':raise RuntimeError('Task already delivered; use status/artifacts or explicit revise instead of restarting production')
                if action=='revise':
                    if task.status not in ('delivered','waiting_human','failed'):raise RuntimeError('Task is not available for revision')
                    task.options['manual_feedback']=args.feedback;task.options['feedback_test']=False
                if args.allow_paid_voice:
                    task.options['allow_paid_voice']=True;task.options['voice_authorization']='Explicit pipeline resume --allow-paid-voice; configured budget enforced'
                task.options['stop_after']=args.stop_after
                if action=='resume':task.options['retry_uncertain_model']=args.retry_uncertain_model
                store.put(task);result={'task_id':identifier,'pid':launch(task,store,resume=action=='resume')}
            elif action=='cancel':
                forced=cancel_owned_worker(task);task=store.get(identifier);task.status='cancelled';store.put(task)
                result={'task_id':identifier,'cancel_requested':True,'status':task.status,'owned_tree_force_stopped':forced,'inflight_remote_usage':'Reservations retained; an already-submitted request cannot be refunded by local cancellation'}
            elif action=='status':
                if task.status in ('running','queued') and task.worker_pid and not owned_worker(task):task.status='interrupted';store.put(task)
                result=task.model_dump(mode='json')
            elif action=='review':result=read(p/task.review_report) if task.review_report else {'status':'not_yet_reviewed','stage':task.stage}
            else:
                result={'task_id':identifier,'workspace':str(p),'artifacts':[{'path':str(path.resolve()),'bytes':path.stat().st_size} for folder in ('research','narration','storyboard','src','assets','audio','out','qa','logs') for path in (p/folder).rglob('*') if path.is_file() and path.resolve().is_relative_to(p)]}
        print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
        if action in ('run','resume','revise') and args.wait:
            while True:
                current=store.get(identifier)
                if current.status not in ('queued','running'):
                    print(json.dumps(current.model_dump(mode='json'),ensure_ascii=False,indent=2));break
                if current.worker_pid and not owned_worker(current):current.status='interrupted';store.put(current);break
                time.sleep(1)
    finally:store.close()
