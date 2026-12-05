"""One public CLI for application callers; no independent per-role scripts."""
import asyncio
import json
from pathlib import Path
from .config import load_config
from .app import ProductionApp


def add_parser(sub):
    p=sub.add_parser('produce',help='可恢复的主题驱动视频生产入口（默认仅预览）')
    p.add_argument('operation',choices=['preview','run','resume','status','revise'])
    p.add_argument('--config',required=True)
    p.add_argument('--topic');p.add_argument('--duration',type=float)
    p.add_argument('--style');p.add_argument('--output-dir');p.add_argument('--voice-id')
    p.add_argument('--width',type=int);p.add_argument('--height',type=int);p.add_argument('--fps',type=int)
    p.add_argument('--aspect');p.add_argument('--max-revisions',type=int)
    p.add_argument('--team',choices=['full','reduced'])
    p.add_argument('--reference',action='append',dest='references')
    p.add_argument('--requirement',action='append',dest='requirements')
    for group in ('content','preproduction','technical','review','revision','tts'):
        p.add_argument('--budget-'+group,type=int)
    p.add_argument('--output-tokens',type=int)
    p.add_argument('--creative-root',help='显式接入本地创作记忆库；检索快照绑定任务输入')
    p.add_argument('--entry-stage',choices=['topic','research','script','storyboard','voice','source','video'])
    p.add_argument('--imports',dest='import_manifest')
    p.add_argument('--chapter');p.add_argument('--patch')
    p.add_argument('--allow-paid',action='store_true');p.add_argument('--allow-tts',action='store_true');p.add_argument('--allow-media',action='store_true')


def main(args):
    keys=('topic','duration','style','output_dir','voice_id','width','height','fps','aspect','max_revisions','team','references','requirements','entry_stage','import_manifest')
    config=load_config(args.config,**{k:getattr(args,k) for k in keys})
    from .config import Budgets
    budgets=config.budgets.model_dump()
    budgets.update({g:getattr(args,'budget_'+g) for g in ('content','preproduction','technical','review','revision','tts') if getattr(args,'budget_'+g) is not None})
    if args.output_tokens is not None:budgets['output_tokens']=args.output_tokens
    config=config.model_copy(update={'budgets':Budgets.model_validate(budgets)})
    if args.operation=='status':
        print((Path(config.output_dir)/'status.local.json').read_text(encoding='utf8'));return
    if args.operation=='preview':
        # Preview does not create a billable project or mutate its stage state.
        from ..agents import AgentRegistry
        from ..agents.runtime import AgentRuntime
        registry=AgentRegistry();runtime=AgentRuntime(registry)
        print(json.dumps({'config':config.model_dump(),'structure':config.structure(),'cost':'unknown',
            'automatic_retries':0,'max_agent_units':sum(getattr(config.budgets,k) for k in ('content','preproduction','technical','review','revision')),
            'capabilities':{k:runtime.availability(r) for k,r in registry.roles.items()},
            'entry_stage':config.entry_stage,'imports':config.import_manifest,
            'long_video':'bounded local chapter engine; missing Agent/voice inputs block without paid calls'},ensure_ascii=False,indent=2));return
    from ..creative_memory import CreativeLibrary
    memory=CreativeLibrary(args.creative_root) if args.creative_root else None
    multi=bool(config.import_manifest or config.entry_stage!='topic' or config.duration>config.chapter_seconds)
    from .service import open_production
    app=open_production(config,resume=args.operation in ('resume','revise'),creative_memory=memory,allow_paid=args.allow_paid,allow_tts=args.allow_tts,allow_media=args.allow_media)
    if multi:
        if args.operation=='revise':
            if not args.chapter or not args.patch:raise ValueError('Chapter revision requires --chapter and --patch')
            app.revise(args.chapter,json.loads(Path(args.patch).read_text(encoding='utf8')))
    try:
        result=asyncio.run(app.run())
        if result['status'].startswith('blocked'):raise SystemExit(2)
    finally:
        app.close()
        if memory:memory.close()
