"""Production flow: script -> speech/timing -> visual authoring -> render/QA."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import traceback
from .config import Settings
from .service import save,now
from .worker import prompt_for,error_detail
from .app_server import CodexAppServerExecutor,ExecutionError
from .diagnostics import classify
from .voice import ElevenLabsProvider,VoiceDirector,EdgeTTSProvider,VoiceError,VoiceConfigurationError,assemble_narration,prepared_voice_matches

async def run(p):
    for _ in range(100):
        if (p/'launch.json').exists(): break
        await asyncio.sleep(.05)
    cfg=json.loads((p/'settings.json').read_text(encoding='utf-8'))
    cfg['root']=Path(cfg['root']);cfg['skill']=Path(cfg['skill'])
    cfg['runtime_roots']=[Path(r) for r in cfg['runtime_roots']]
    settings=Settings(**cfg)
    state=json.loads((p/'task.json').read_text(encoding='utf-8'))
    op=json.loads((p/'operation.json').read_text(encoding='utf-8'))
    spec=json.loads((p/'requirements/request.json').read_text(encoding='utf-8'))
    def update(**values):
        state.update(values,updated_at=now());save(p/'task.json',state)
    def event(value):
        with (p/'logs/events.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps({'time':now(),'event':value},ensure_ascii=False)+'\n')
        if value.get('session_id'): update(session_id=value['session_id'])
        if value.get('active_turn_id'): update(turn_id=value['active_turn_id'])
    update(state='running',pid=os.getpid(),stage='preflight',session_available=False,error=None,error_category=None)
    watch=None
    provider=None
    render_watch=None
    try:
        settings.verify_auth()
        from .creative_style import stage_style,run_visual
        stage_style(settings.root,p)
        if settings.voice_provider=='elevenlabs':
            provider=ElevenLabsProvider(settings.root/'.voice-cache'/p.name,settings.elevenlabs_voice_id,settings.elevenlabs_model,
                                       allow_paid=settings.allow_paid_voice,character_budget=settings.voice_character_budget)
            if op['action']=='create': provider.check_configuration()
        elif settings.voice_provider=='minimax':
            from .minimax_voice import MiniMaxProvider
            provider=MiniMaxProvider(settings.root/'.voice-cache'/p.name,settings.minimax_voice_id,settings.minimax_model,
                                    region=settings.minimax_region,allow_paid=settings.allow_paid_voice,character_budget=settings.voice_character_budget)
            if op['action']=='create': provider.check_configuration()
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
        (p/'tools').mkdir(exist_ok=True)
        shutil.copy2(settings.root/'trendflow/render.mjs',p/'tools/render.mjs')
        node=Path(shutil.which('node')).resolve()
        modules=next((x for x in (node.parent/'node_modules',node.parent.parent/'node_modules') if (x/'playwright').is_dir()),node.parent/'node_modules')
        runtime={'python':sys.executable,'node':str(node),'ffmpeg':ff,'node_modules':str(modules)}
        if settings.execution_environment=='wsl':
            from .wsl_runtime import runtime_manifest
            from .render_bridge import RenderBridge
            runtime=runtime_manifest()
            for folder in ('.tmp','.cache','.config'): (p/folder).mkdir(exist_ok=True)
            shutil.copy2(settings.root/'trendflow/request_render.py',p/'tools/request_render.py')
            bridge=RenderBridge(p,event)
            render_watch=asyncio.create_task(bridge.watch())
        save(p/'requirements/runtime.json',runtime)
        from .executors import CodexCLIHarness
        from contextlib import AsyncExitStack
        async with AsyncExitStack() as stack:
            if settings.executor=='cli':
                exe=await stack.enter_async_context(CodexCLIHarness(settings,p,event).connect())
            else:
                try:
                    exe=await stack.enter_async_context(CodexAppServerExecutor(settings,p,event).connect())
                except Exception as exc:
                    if not settings.allow_cli_fallback or settings.execution_environment=='wsl': raise
                    event({'fallback':'cli','reason':str(exc)})
                    update(executor='cli')
                    exe=await stack.enter_async_context(CodexCLIHarness(settings,p,event).connect())
            async def cancel_watch():
                while True:
                    await asyncio.sleep(.1)
                    if (p/'cancel.request').exists():
                        await exe.interrupt()
                        raise asyncio.CancelledError()
            # A watcher notifies the driver; the driver owns cancellation/cleanup.
            async def operation():
                await exe.start(state.get('session_id'))
                save(p/f"requirements/operation-{state['revision']}.json",op)
                before=hashlib.sha256((p/'out/final.mp4').read_bytes()).hexdigest() if (p/'out/final.mp4').is_file() else None
                if op['action']=='revise' and before:
                    archive=p/'out/revisions';archive.mkdir(exist_ok=True)
                    shutil.copy2(p/'out/final.mp4',archive/f"revision-{state['revision']}.mp4")
                audio_ready=bool(provider and prepared_voice_matches(p,provider.voice_id,provider.model,provider=settings.voice_provider))
                if audio_ready: event({'prepared_voice_reused':True,'new_synthesis_requests':0})
                if op['action']=='create' and settings.voice_provider!='none' and not audio_ready:
                    update(stage='narration_script')
                    director=VoiceDirector()
                    prepared=p/'narration/direction.json'
                    if prepared.is_file():
                        segments=director.parse(json.dumps({'segments':json.loads(prepared.read_text(encoding='utf8'))},ensure_ascii=False))
                        event({'prepared_narration_reused':True,'characters':sum(len(s.text) for s in segments)})
                    else:
                        answer=await exe.run(director.prompt(spec['topic'],spec['duration']))
                        event({'voice_director_usage':answer['usage']})
                        segments=director.parse(answer['text'])
                    if settings.voice_provider=='minimax':
                        from .prosody import ProsodyPlanner
                        planner=ProsodyPlanner();script=''.join(s.text for s in segments)
                        plan_path=p/'narration/prosody-plan.json'
                        if plan_path.exists():
                            stored=json.loads(plan_path.read_text(encoding='utf-8'))
                            plan=planner.parse(json.dumps(stored,ensure_ascii=False),script)
                        else:
                            update(stage='prosody_planning')
                            answer=await exe.run(planner.prompt(script))
                            event({'prosody_planner_usage':answer['usage']})
                            plan=planner.parse(answer['text'],script)
                            save(plan_path,plan)
                        local_path=settings.root/'minimax-settings.json'
                        local=json.loads(local_path.read_text(encoding='utf-8')) if local_path.exists() else {}
                        # Preserve baseline A until the user selects a tested default.
                        profile=settings.prosody_profile or local.get('prosody_profile') or 'A'
                        segments=planner.directions(plan,profile)
                    save(p/'narration/direction.json',[__import__('dataclasses').asdict(s) for s in segments])
                    (p/'narration/script.md').write_text('\n\n'.join(s.text for s in segments),encoding='utf-8')
                    update(stage='voice_generation')
                    quota_before=provider.quota() if provider else None
                    results=[]
                    for i,segment in enumerate(segments):
                        if provider:
                            result=await asyncio.to_thread(provider.synthesize_segment,segment)
                        elif settings.voice_provider=='edge':
                            result=await EdgeTTSProvider().synthesize(segment.text,p/f'audio/edge-{i}.mp3',allow_network=True)
                        else: raise VoiceConfigurationError('Unknown voice provider')
                        results.append(result)
                        if provider:
                            shutil.copy2(result['audio'],p/f'audio/{settings.voice_provider}-{i}.mp3')
                            save(p/f'narration/provider-{i}.json',{k:v for k,v in result.items() if k!='audio'})
                    timing=await asyncio.to_thread(assemble_narration,segments,results,p,ff)
                    quota_after=provider.quota() if provider else None
                    save(p/'narration/voice-usage.json',{'requested_characters':sum(r.get('requested_characters',0) for r in results if not r.get('cache_hit')),'provider_reported_character_cost':[r.get('billed_characters') for r in results],
                        'quota_before':quota_before,'quota_after':quota_after,'cache_hits':sum(bool(r.get('cache_hit')) for r in results),'provider':settings.voice_provider})
                    if timing['duration']>spec['duration']-.25:
                        raise VoiceError(f"Actual narration {timing['duration']:.3f}s does not fit requested {spec['duration']}s; no truncation, time stretching or billable regeneration performed")
                    if provider:
                        save(p/'narration/production-ready.json',{'provider':settings.voice_provider,'voice_id':provider.voice_id,'model':provider.model,
                            'audio_sha256':hashlib.sha256((p/'audio/narration.wav').read_bytes()).hexdigest(),
                            'direction_sha256':hashlib.sha256((p/'narration/direction.json').read_bytes()).hexdigest(),'actual_duration':timing['duration']})
                    if settings.voice_provider=='minimax':
                        from .captions import build_captions
                        build_captions(p)
                update(stage='visual_authoring')
                if op['action']=='revise':
                    prompt='Revise the existing video. Feedback (content): '+json.dumps(op['feedback'],ensure_ascii=False)+'. Re-render out/final.mp4, preserve originals under out/revisions/, update review log. Existing recorded narration must not be altered or silently regenerated. If requested changes require new speech, report that explicit voice regeneration authorization is required.'
                else:
                    prompt=prompt_for(p,spec)
                    if (p/'requirements/production.md').is_file():
                        prompt+='\nRead requirements/production.md and requirements/facts.md for this acceptance run.\n'+(p/'requirements/production.md').read_text(encoding='utf8')
                    if settings.execution_environment=='wsl':
                        prompt+='\nWSL rendering integration override: commands run under strict offline Linux isolation. For actual frames/rendering, invoke `python3 tools/request_render.py stills` and `python3 tools/request_render.py final`, not direct node rendering. This queues ONLY the allowlisted operation to the trusted Windows renderer; the engine is unchanged. Inspect actual out/ and qa/ files and logs/render-host.log. Do not weaken the sandbox or invoke Windows executables. Author local WAV audio with Python stdlib or Linux ffmpeg as needed.'
                    if settings.voice_provider!='none':
                        prompt+='\nV0.3.1 voice override: the script was explicitly commissioned and generated by Voice Director. Real speech is ALREADY GENERATED at audio/narration.wav. Read narration/timeline.json and narration/direction.json BEFORE designing storyboards. Preserve actual timing; write the animation timeline using these real character/segment anchors. Mix the narration into audio/final.wav with local original music/sfx ducked below speech. Do not generate TTS or change the speech rate, text, or duration. The renderer must retain the requested total video duration. Inspect and record voice alignment against the actual timestamps.'
                        if (p/'narration/prosody.json').exists():
                            prompt+='\nRead narration/prosody.json: use its measured audio boundaries, original-text subtitles, emphasis and suggested animation/SFX anchors. Suggestions are editorial cues, not permission to move actual speech timing. Never display or read synthesis pause markers or director intent. Keep SFX below voice and avoid emphasizing every sentence.'
                if spec.get('author_only'):
                    prompt+='\nProduction orchestration override: this turn ONLY authors or locally revises sources, audio mix, shots and still previews. Run python3 tools/request_render.py stills to check real frames, but DO NOT request final video rendering. The trusted pipeline render node will perform final encoding after this turn. Return after source/still QA. Preserve existing final.mp4 until the pipeline archives it.'
                answer=await run_visual(exe,p,prompt,event)
                update(model_usage=answer['usage'],stage='validation',state='validating')
                if spec.get('author_only'):
                    required=('src/index.html','audio/final.wav','storyboard/shots.json','qa/determinism.json')
                    if not all((p/name).is_file() and (p/name).resolve().is_relative_to(p) for name in required):raise RuntimeError('Authoring did not produce required source/still artifacts')
                    if not json.loads((p/'qa/determinism.json').read_text(encoding='utf-8')).get('passed'):raise RuntimeError('Authoring determinism check failed')
                    update(state='succeeded',stage='authored',revision=state['revision']+1,error=None,error_category=None,validation={'source_and_stills':True,'final_render':'delegated to trusted pipeline render node'})
                    return
                from .validation import validate_video
                report=await asyncio.to_thread(validate_video,p,spec,ff)
                if before and hashlib.sha256((p/'out/final.mp4').read_bytes()).hexdigest()==before:
                    raise RuntimeError('Revision did not change the MP4')
                if settings.voice_provider!='none' and not (p/'narration/timeline.json').is_file():
                    raise VoiceError('No measured narration timeline')
                update(state='succeeded',stage='completed',error=None,error_category=None,revision=state['revision']+1,video_path=str(p/'out/final.mp4'),validation=report)
            watch=asyncio.create_task(cancel_watch())
            work=asyncio.create_task(operation())
            done,_=await asyncio.wait([watch,work],return_when=asyncio.FIRST_COMPLETED)
            if watch in done:
                work.cancel()
                try: await work
                except BaseException: pass
                update(state='cancelled',stage='interrupted')
            else:
                watch.cancel()
                await work
    except BaseException as exc:
        detail=error_detail(exc)
        category=getattr(exc,'category',None) or ('voice_configuration' if isinstance(exc,VoiceConfigurationError) else 'voice' if isinstance(exc,VoiceError) else classify(detail))
        update(state='timed_out' if category=='timeout' or isinstance(exc,TimeoutError) else 'failed',error=detail,error_category=category)
        traceback.print_exc()
    finally:
        if watch: watch.cancel()
        if render_watch: render_watch.cancel()
        if provider: provider.client.close()
        update(session_available=False)
        (p/'cancel.request').unlink(missing_ok=True)
        if (p/'.running').exists(): (p/'.running').rmdir()
