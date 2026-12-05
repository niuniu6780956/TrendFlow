import argparse
import asyncio
import json
from pathlib import Path
import subprocess
import tempfile
import time
from .config import Settings,default_environment,default_voice_provider
from .service import VideoService
from .mcp_client import CodexMCPClient

def main():
    parser = argparse.ArgumentParser(description="TrendFlow V0.5 local autonomous news, production and review service")
    parser.add_argument("--codex")
    parser.add_argument("--timeout",type=float,default=1800)
    parser.add_argument("--model")
    parser.add_argument('--executor',choices=['app-server','cli','mcp'],default='app-server')
    parser.add_argument('--environment',choices=['windows','wsl'],default=default_environment())
    parser.add_argument('--voice',choices=['minimax','elevenlabs','edge','none'],default=default_voice_provider())
    parser.add_argument('--voice-id')
    parser.add_argument('--voice-model')
    parser.add_argument('--minimax-region',choices=['cn','global'])
    parser.add_argument('--prosody-profile',choices=['A','B','C'])
    parser.add_argument('--allow-paid-voice',action='store_true')
    parser.add_argument('--voice-character-budget',type=int,default=2000)
    parser.add_argument("--allow-cli-fallback",action="store_true",help="Explicitly permit CLI only when MCP cannot connect")
    sub = parser.add_subparsers(dest="action",required=True)
    from .creative_memory.cli import add_parser as add_creative_parser
    add_creative_parser(sub)
    from .studio.cli import add_parser as add_studio_parser
    add_studio_parser(sub)
    from .news.cli import add_parser as add_news_parser
    add_news_parser(sub)
    from .production.cli import add_parser as add_pipeline_parser
    add_pipeline_parser(sub)
    from .music.cli import add_parser as add_music_parser
    add_music_parser(sub)
    from .gateway.cli import add_parser as add_gateway_parser
    add_gateway_parser(sub)
    from .agents.cli import add_parser as add_agent_parser
    add_agent_parser(sub)
    from .collaboration.cli import add_parser as add_collaboration_parser
    add_collaboration_parser(sub)
    setup_models = sub.add_parser('model-setup', help='中文交互式模型配置与逐项授权测试')
    setup_models.add_argument('--config-dir')
    setup_models.add_argument('--report-dir')
    sub.add_parser("doctor")
    sub.add_parser('minimax-setup')
    layout=sub.add_parser('layout-review',help='Opt-in semantic layout review; does not enable full-pipeline rollout')
    layout.add_argument('task_id')
    create = sub.add_parser("create")
    create.add_argument("topic")
    create.add_argument("--duration",type=float,default=12)
    create.add_argument("--wait",action="store_true")
    for name in ("status","artifacts","cancel","wait","revise"):
        p = sub.add_parser(name)
        p.add_argument("task_id")
        if name=="revise":
            p.add_argument("feedback")
    args = parser.parse_args()
    if args.action=='creative':
        from .creative_memory.cli import main as creative_main
        creative_main(args);return
    if args.action=='produce':
        from .studio.cli import main as studio_main
        studio_main(args);return
    if args.action=='production':
        from .collaboration.cli import main as collaboration_main
        collaboration_main(args);return
    if args.action in ('team','agent'):
        from .agents.cli import main as agent_main
        agent_main(args); return
    if args.action == 'model-setup':
        from .gateway.wizard import Wizard
        Wizard(args.config_dir, args.report_dir).run(); return
    if args.action in ('provider', 'model'):
        from .gateway.cli import main as gateway_main
        gateway_main(args); return
    if args.action=='layout-review':
        import re
        from .config import ROOT
        from .layout import review_layout
        if not re.fullmatch('[a-f0-9]{32}',args.task_id):raise ValueError('Expected owned task ID')
        print(json.dumps(review_layout(ROOT/'workspaces'/args.task_id),ensure_ascii=False,indent=2));return
    if args.action=='music':
        from .music.cli import main as music_main
        music_main(args);return
    if args.action=='pipeline':
        from .production.cli import main as pipeline_main
        pipeline_main(args);return
    if args.action=='news':
        from .news.cli import main as news_main
        news_main(args);return
    if args.action=='minimax-setup':
        from .minimax_setup import main as setup
        setup();return
    settings = Settings(codex=args.codex,timeout=args.timeout,model=args.model,allow_cli_fallback=args.allow_cli_fallback,
                        executor=args.executor,voice_provider=args.voice,elevenlabs_voice_id=args.voice_id if args.voice=='elevenlabs' else None,
                        elevenlabs_model=(args.voice_model or 'eleven_multilingual_v2') if args.voice=='elevenlabs' else 'eleven_multilingual_v2',
                        minimax_voice_id=args.voice_id if args.voice=='minimax' else None,minimax_model=args.voice_model if args.voice=='minimax' else None,
                        minimax_region=args.minimax_region,
                        prosody_profile=args.prosody_profile,
                        allow_paid_voice=args.allow_paid_voice,voice_character_budget=args.voice_character_budget,
                        execution_environment=args.environment)
    service = VideoService(settings)
    def emit(value):
        print(json.dumps(value,ensure_ascii=False,indent=2),flush=True)
    if args.action=="doctor":
        async def doctor():
            p = settings.root/"logs/mcp-doctor"
            (p/"logs").mkdir(parents=True,exist_ok=True)
            emit({"binary":settings.binary(),"skill":str(settings.skill_path()),"auth_status":settings.verify_auth(),"policy":settings.policy(p)})
            if settings.executor=='mcp':
                async with CodexMCPClient(settings,p).connect() as c:
                    emit({"handshake":"passed","tools":{k:v.inputSchema for k,v in c.tools.items()}})
            else:
                from .app_server import CodexAppServerExecutor
                async with CodexAppServerExecutor(settings,p,emit).connect():
                    from .credentials import elevenlabs_key,minimax_key
                    emit({'handshake':'passed','executor':'app-server','voice_provider':settings.voice_provider,
                          'elevenlabs_key_available':bool(elevenlabs_key()),'minimax_key_available':bool(minimax_key())})
        asyncio.run(doctor())
        return
    if args.action=="create":
        tid = service.create_video(args.topic,duration=args.duration)
        emit({"task_id":tid})
        if not args.wait:
            return
    else:
        tid = args.task_id
        if args.action=="status":
            emit(service.get_task_status(tid)); return
        if args.action=="artifacts":
            emit(service.get_artifacts(tid)); return
        if args.action=="cancel":
            emit(service.cancel_task(tid)); return
        if args.action=="revise":
            emit({"task_id":service.revise_video(tid,args.feedback)}); return
    while True:
        state = service.get_task_status(tid)
        if state['state'] not in ("queued","running","validating"):
            emit(state)
            if state['state']!="succeeded":
                raise SystemExit(1)
            return
        time.sleep(1)

if __name__=="__main__":
    main()
