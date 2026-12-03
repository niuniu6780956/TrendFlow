"""Independent role CLI; test is explicitly offline unless live execution is requested."""
import argparse
import asyncio
from contextlib import asynccontextmanager
import json
import sys
from pathlib import Path
import jsonschema
from ..config import ROOT, Settings
from ..gateway.config import Registry, atomic_json
from .base import AgentTask, ArtifactInput
from .registry import AgentRegistry
from .runtime import AgentRuntime
from .tools import default_tools


def add_parser(sub):
    team=sub.add_parser('team',help='24岗位注册、绑定和状态检查')
    team.add_argument('--config-dir',default=str(ROOT/'config'))
    actions=team.add_subparsers(dest='team_action',required=True)
    actions.add_parser('list');actions.add_parser('doctor')
    p=actions.add_parser('inspect');p.add_argument('role_id')
    p=actions.add_parser('assign');p.add_argument('role_id');p.add_argument('model_alias')
    agent=sub.add_parser('agent',help='独立岗位任务，不启动多Agent协作')
    agent.add_argument('--config-dir',default=str(ROOT/'config'))
    actions=agent.add_subparsers(dest='agent_action',required=True)
    p=actions.add_parser('test');p.add_argument('role_id')
    p=actions.add_parser('run');p.add_argument('role_id');p.add_argument('--input',required=True)
    p.add_argument('--workspace');p.add_argument('--max-output-tokens',type=int,default=2048)
    p.add_argument('--task-timeout',type=float,default=120)
    p.add_argument('--allow-paid',action='store_true');p.add_argument('--allow-media',action='store_true')
    p.add_argument('--allow-network',action='store_true');p.add_argument('--allow-codex',action='store_true')
    p.add_argument('--retry-unavailable',action='store_true',help='Explicit single attempt despite a cached transient outage; preserves history and all other gates')


@asynccontextmanager
async def existing_codex_factory(workspace,event,role):
    from ..app_server import CodexAppServerExecutor
    from ..render_bridge import RenderBridge
    config=json.loads((ROOT/'config/production.json').read_text(encoding='utf-8'))
    settings=Settings(model=config['model'],timeout=config['animation_timeout_seconds'],voice_provider='none')
    if settings.execution_environment!='wsl':raise RuntimeError('Existing validated WSL2 environment required')
    from .technical import stage_existing_skill
    stage_existing_skill(settings,workspace,role)
    def safe_event(payload):
        # Forward only stable metadata, never entire prompt/source/RPC payloads.
        metadata={'session_id':payload.get('session_id'),'active_turn_id':payload.get('active_turn_id'),'method':payload.get('method')}
        if payload.get('method')=='error':
            from ..diagnostics import classify
            params=payload.get('params') or {}
            metadata['error_category']=classify((params.get('error') or {}).get('message',''))
            if isinstance(params.get('willRetry'),bool):
                metadata['will_retry']=params['willRetry']
        event('codex_metadata',metadata)
    async with CodexAppServerExecutor(settings,workspace,safe_event).connect() as executor:
        await executor.start()  # a fresh context for this independent technical role
        watch=asyncio.create_task(RenderBridge(workspace).watch()) if 'render_existing_scene' in role.allowed_tools else None
        try:yield executor
        finally:
            if watch:
                watch.cancel()
                try:await watch
                except asyncio.CancelledError:pass


def run(args):
    directory=Path(args.config_dir)
    registry=AgentRegistry(directory/'agents.yaml',gateway=Registry(directory))
    runtime=AgentRuntime(registry)
    if args.action=='team':
        if args.team_action=='list':
            return [{'role_id':r.role_id,'name':r.display_name,'department':r.department,'model_alias':r.model_alias,
                     'model_family':r.model_family,**runtime.availability(r)} for r in registry.roles.values()]
        if args.team_action=='inspect':return registry.get(args.role_id).model_dump()
        if args.team_action=='assign':
            registry.assign(args.role_id,args.model_alias);return {'role_id':args.role_id,'model_alias':args.model_alias,'saved':True}
        return {'roles':runtime.doctor(),'network_requests_sent':0,'schema_validation':'passed'}
    role=registry.get(args.role_id)
    if args.agent_action=='test':
        from .fixtures import fixture
        from .validation import validate_semantics
        task,inputs,output=fixture(role)
        jsonschema.validate(inputs,role.input_schema);jsonschema.validate(output,role.output_schema)
        checked=validate_semantics(role,output,inputs)
        receipt={'role_id':role.role_id,'evidence_source':'mock','status':'contract_passed',
                 'validation':checked,'model_requests_sent':0,'note':'仅离线契约样本，不代表真实模型或真实媒体能力通过'}
        atomic_json(ROOT/'reports/role-system/mock'/(role.role_id+'.json'),receipt)
        return receipt
    value=json.loads(Path(args.input).read_text(encoding='utf-8'))
    if 'role_id' in value:
        task=AgentTask.model_validate(value)
        if task.role_id!=args.role_id:raise ValueError('Input role mismatch')
    else:
        task=AgentTask(role_id=args.role_id,objective='完成本岗位专业独立任务，依据输入材料，不补造缺失信息。',
                       input_artifacts=[ArtifactInput(artifact_type=k,data=v) for k,v in value.items()],
                       max_output_tokens=args.max_output_tokens,timeout=args.task_timeout)
    workspace=Path(args.workspace or ROOT/'workspaces'/('agent-'+task.task_id)).resolve()
    runtime=AgentRuntime(registry,tools=default_tools(ROOT,workspace),codex_factory=existing_codex_factory if args.allow_codex else None)
    print(json.dumps({'plan':{'role_id':role.role_id,'model_alias':role.model_alias,'max_calls':1,
                             'max_output_tokens':task.max_output_tokens,'timeout':min(task.timeout,role.timeout),
                             'media_upload_authorized':args.allow_media,'paid_call_authorized':args.allow_paid,
                             'codex_execution_authorized':args.allow_codex,'cost':'unknown','automatic_retries':0}},ensure_ascii=False),file=sys.stderr,flush=True)
    result=asyncio.run(runtime.run(task,workspace,allow_paid=args.allow_paid,allow_media=args.allow_media,
                                  allow_network=args.allow_network,allow_codex=args.allow_codex,retry_unavailable=args.retry_unavailable))
    return result.model_dump()


def main(args):
    try:
        value=run(args);print(json.dumps(value,ensure_ascii=False,indent=2))
        if isinstance(value,dict) and value.get('status') in ('failed','unavailable','capability_missing','unconfigured','awaiting_authorization','cancelled','disabled'):raise SystemExit(1)
    except Exception:
        print(json.dumps({'status':'failed','error':{'code':'INVALID_AGENT_CONFIGURATION_OR_INPUT'}}));raise SystemExit(1) from None
