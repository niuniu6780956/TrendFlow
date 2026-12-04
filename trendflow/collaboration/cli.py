"""Production management CLI. Viewing, planning and doctor never send model requests."""
import asyncio
import json
import re
from pathlib import Path
from ..config import ROOT
from ..agents.registry import AgentRegistry
from ..agents.runtime import AgentRuntime
from ..agents.cli import existing_codex_factory
from ..agents.tools import default_tools
from ..gateway.config import Registry
from ..gateway.security import nonsecret
from .store import CollaborationStore
from .scheduler import Scheduler
from .artifacts import ArtifactStore
from .planning import install_plan,install_director_proposal,skip_task,downstream
from .models import TeamPlan,Concurrency
from .templates import standard_plan,minimal_ada_plan


def add_parser(sub):
    p=sub.add_parser('production',help='V0.5.5-C 多岗位依赖、交接、人工确认与断点恢复')
    p.add_argument('--data-dir',default=str(ROOT/'data/collaboration'))
    p.add_argument('--config-dir',default=str(ROOT/'config'))
    actions=p.add_subparsers(dest='production_action',required=True)
    q=actions.add_parser('create');q.add_argument('objective');q.add_argument('--mode',choices=['manual','staged','mock'],default='staged');q.add_argument('--duration',type=float,default=20)
    for name in ('inspect','status','doctor','pause','resume','run','cancel','plan','events','artifacts','approve','retry-task','skip-task','review-budget','revision-preview','revision-confirm'):
        q=actions.add_parser(name);q.add_argument('production_id')
        if name in ('run','resume'):
            q.add_argument('--mock',action='store_true');q.add_argument('--limits',help='Non-sensitive concurrency JSON file')
        if name=='run':q.add_argument('--task');q.add_argument('--once',action='store_true')
        if name=='plan':
            g=q.add_mutually_exclusive_group();g.add_argument('--file');g.add_argument('--seeds');g.add_argument('--ada-seeds');g.add_argument('--director-artifact')
            q.add_argument('--specified-topic',action='store_true')
        if name in ('events','inspect','cancel'):q.add_argument('--task')
        if name=='events':q.add_argument('--after',type=int,default=0);q.add_argument('--role');q.add_argument('--limit',type=int,default=1000)
        if name=='artifacts':q.add_argument('--register');q.add_argument('--type');q.add_argument('--slot')
        if name=='approve':
            q.add_argument('--single-task',action='store_true');q.add_argument('--next-retry',action='store_true')
            q.add_argument('--attempt-output-budget',type=int)
            q.add_argument('--attempt-read-timeout',type=float);q.add_argument('--attempt-timeout',type=float)
            q.add_argument('--preview-task');q.add_argument('--grant-file');q.add_argument('--gate',choices=['plan','research','script','production','final','content','preproduction_content'])
            q.add_argument('--task',default='*');q.add_argument('--signature')
        if name in ('retry-task','skip-task'):q.add_argument('task_id');q.add_argument('--reason',required=True)
        if name=='revision-preview':
            q.add_argument('--report',required=True);q.add_argument('--segments',required=True)
            q.add_argument('--issues',required=True);q.add_argument('--max-rounds',type=int,default=2)
        if name=='revision-confirm':
            q.add_argument('--file',required=True);q.add_argument('--signature',required=True)
        if name=='review-budget':
            q.add_argument('scope');q.add_argument('--reason',required=True)
            q.add_argument('--record-only',action='store_true',help='User explicitly opts this project into recording overages without pausing')


def read(path):
    value=json.loads(Path(path).read_text(encoding='utf-8'))
    def metadata_for_check(item):
        if isinstance(item,list):return [metadata_for_check(x) for x in item]
        if isinstance(item,dict):
            result={}
            for key,data in item.items():
                if key=='authorization_scope':
                    if not isinstance(data,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',data):
                        raise ValueError('Invalid authorization scope identifier')
                    # This is a bounded scope name, not an HTTP Authorization credential.
                    nonsecret(data)
                else:result[key]=metadata_for_check(data)
            return result
        return item
    nonsecret(metadata_for_check(value));return value


def run(args):
    store=CollaborationStore(args.data_dir)
    try:
        action=args.production_action
        if action=='create':return {'production_id':store.create(args.objective,args.mode,args.duration),'model_requests':0}
        pid=args.production_id;body=store.body(pid)
        registry=AgentRegistry(Path(args.config_dir)/'agents.yaml',gateway=Registry(args.config_dir))
        mock=body['production_mode']=='mock'
        if mock:
            from .mock import MockRuntime
            runtime=MockRuntime(registry)
        else:
            # Individual runtime factories retain the existing App Server and WSL policy.
            runtime=AgentRuntime(registry,codex_factory=existing_codex_factory)
        scheduler=Scheduler(store,runtime)
        artifacts=scheduler.artifacts
        if action=='revision-preview':
            from .revisions import propose
            return propose(scheduler,pid,args.report,args.segments.split(','),[int(i) for i in args.issues.split(',')],args.max_rounds)
        if action=='revision-confirm':
            from .revisions import confirm
            proposal=read(args.file)
            return confirm(scheduler,pid,proposal.get('proposal',proposal),args.signature)
        if action=='plan':
            if args.file:install_plan(store,registry,artifacts,pid,TeamPlan.model_validate(read(args.file)))
            if args.seeds:
                plan=standard_plan(registry,pid,read(args.seeds),specified_topic=args.specified_topic,mock=mock)
                install_plan(store,registry,artifacts,pid,plan)
                if args.specified_topic:
                    for tid in ('news_scout','topic_planner'):skip_task(store,pid,tid,'用户已指定主题；不进行热点发现和选题推荐。')
            if args.ada_seeds:install_plan(store,registry,artifacts,pid,minimal_ada_plan(registry,pid,read(args.ada_seeds)))
            if args.director_artifact:install_director_proposal(store,registry,artifacts,pid,args.director_artifact)
            return {'plan':store.tasks(pid),'plan_hash':store.body(pid).get('plan_hash'),
                    'authorization_previews':[scheduler.preview(pid,r['spec']['task_id']) for r in store.tasks(pid)],'model_requests':0}
        if action in ('status','inspect'):
            tasks=store.tasks(pid)
            if getattr(args,'task',None):tasks=[store.task(pid,args.task)]
            return {'production':store.snapshot(pid),'tasks':tasks,'attempts':store.attempts(pid,getattr(args,'task',None)),'model_requests':0}
        if action=='events':return store.events(pid,args.after,args.task,args.role,args.limit)
        if action=='artifacts':
            if args.register:
                if not args.type:raise ValueError('Artifact type is required')
                schemas=[r.input_schema['properties'][args.type] for r in registry.roles.values() if args.type in r.input_schema.get('properties',{})]
                if args.type not in ('image','audio','video') and not schemas:raise ValueError('Known input type required')
                return artifacts.register(pid,args.register,args.type,slot=args.slot or 'input/'+args.type,
                    schema=schemas[0] if args.type not in ('image','audio','video') else None,
                    evidence_source='mock' if mock else 'real')
            return store.artifacts(pid)
        if action=='doctor':
            return {'models':runtime.doctor(),'tasks':[dict(task_id=r['spec']['task_id'],status=r['status'],reason=r.get('reason'),
                    downstream=downstream(store.tasks(pid),r['spec']['task_id'])) for r in store.tasks(pid)],'model_requests':0,
                    'authority':'SQLite tasks, artifacts, attempts, grants and approvals; LangGraph stores execution cursors'}
        if action=='approve':
            if args.preview_task:
                signature=None
                if args.gate:
                    signature=store.body(pid)['plan_hash'] if args.gate=='plan' else scheduler.inputs_signature(pid,args.preview_task)[0]
                result={'signature':signature}
                if args.preview_task!='*':result['expected']=scheduler.preview(pid,args.preview_task,single_task=args.single_task,next_retry=args.next_retry,attempt_output_budget=args.attempt_output_budget,attempt_read_timeout=args.attempt_read_timeout,attempt_timeout=args.attempt_timeout)
                return result
            if args.grant_file:
                entries=read(args.grant_file)
                if not isinstance(entries,list):raise ValueError('Grant file must contain an explicit list of task grants')
                result=[]
                for grant in entries:
                    if set(grant)-{'expected','paid','codex','media_ids','reference_hashes','network','retry_transient'}:raise ValueError('Unknown grant field')
                    for flag in ('paid','codex','network','retry_transient'):
                        if flag in grant and not isinstance(grant[flag],bool):raise ValueError('Authorization flag must be boolean')
                    result.append(scheduler.authorize(pid,grant['expected']['task_id'],**grant))
                return result
            if not args.gate or not args.signature:raise ValueError('Reviewed gate signature required')
            scheduler.approve(pid,args.gate,args.task,args.signature);return {'approved':args.gate,'task':args.task}
        if action=='retry-task':return scheduler.retry_task(pid,args.task_id,args.reason)
        if action=='skip-task':return {'downstream':skip_task(store,pid,args.task_id,args.reason)}
        if action=='review-budget':
            scheduler.clear_budget_hold(pid,args.scope,args.reason,record_only=args.record_only)
            return {'scope_reviewed':args.scope,'budget_policy':store.body(pid).get('budget_policy','pause_on_overage')}
        if action=='pause':store.set_status(pid,'paused');return store.snapshot(pid)
        if action=='cancel':
            if args.task:
                with store.transaction():
                    row=store.task(pid,args.task)
                    if row['status']=='completed':raise ValueError('Completed tasks cannot be cancelled')
                    store.update_task(pid,args.task,**({'cancel_requested':True} if row['status']=='running' else {'status':'cancelled','reason':'USER_CANCELLED'}))
                    store.event(pid,'task_cancel_requested','用户取消指定任务。',args.task,row['spec']['role_id'])
            else:store.set_status(pid,'cancelled')
            return store.snapshot(pid)
        if action in ('run','resume'):
            if action=='run' and (bool(args.task)!=args.once):raise ValueError('--task and --once must be used together')
            if args.mock!=mock:raise ValueError('Mock flag must match production mode')
            if args.limits:scheduler.limits=Concurrency.model_validate(read(args.limits))
            if action=='resume':store.set_status(pid,'active');scheduler.recheck(pid)
            return asyncio.run(scheduler.run_once(pid,args.task) if action=='run' and args.once else scheduler.run(pid))
        raise ValueError('Unknown production action')
    finally:store.close()


def main(args):
    try:print(json.dumps(run(args),ensure_ascii=False,indent=2))
    except Exception:
        print(json.dumps({'status':'failed','error':'INVALID_PRODUCTION_INPUT_OR_STATE','model_requests_automatically_retried':0}));raise SystemExit(1) from None
