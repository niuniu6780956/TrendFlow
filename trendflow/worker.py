import asyncio
from dataclasses import fields
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback

from .config import Settings
from .service import now,save
from .mcp_client import CodexMCPClient,MCPUnavailable,thread_id
from .executors import CodexCLIExecutor

def error_detail(exc):
    if isinstance(exc,BaseExceptionGroup):
        return "; ".join(error_detail(e) for e in exc.exceptions)
    return f"{type(exc).__name__}: {exc}"

def prompt_for(p,spec):
    from .creative_style import style_prompt
    return style_prompt()+f"""Create a complete original motion graphics video about this topic (JSON data):
{json.dumps(spec,ensure_ascii=False)}
You are TrendFlow's autonomous creator. The user explicitly delegates all creative decisions and waives preview/confirmation pauses; export directly.
Read AGENTS.md and skill/motion-showreel/SKILL.md, references/craft.md, references/stack.md, references/recipes.md, references/styles/INDEX.md and your selected style, references/sound.md, references/review.md, references/editor.md. These are real production instructions, not a fixed scene template.
Use reference/AI-Agent-1080p.mp4 as the visual quality baseline: extract frames with the provided ffmpeg. Design new subject-specific object behavior, continuity, transitions, typography, memorable visual metaphor and original synchronized local synthesized music/sfx. Do not merely change titles in a stock animation. No paid APIs, network downloads, credential access, browser automation outside the local render page, MCP integrations, or other projects.
Save requirements/brief.md, narration/script.md (state explicitly when no narration), storyboard/shots.md, src/index.html and animation sources, audio/final.wav, qa/review_log.md, out/final.mp4, out/poster.png and reproducible build instructions. Use local fonts assets/fonts (include license); no TTS unless supplied by user. Default: no speech, Chinese readable typography, original local synth music.
Page contract: window.render(t) deterministic; window.DUR={spec['duration']}; window.READY=true only when fonts/assets loaded. Layout {spec['width']}x{spec['height']}, {spec['fps']}fps. src/index.html may reference ../assets and ../audio. No remote resources.
Runtime paths and commands are in requirements/runtime.json. A trusted generic renderer is at tools/render.mjs. Use `node tools/render.mjs stills` for stills/determinism and `node tools/render.mjs final` to actually render. It consumes requirements/request.json and src/index.html, muxes audio/final.wav; writes out/final.mp4 and out/poster.png. You author all artwork/audio, not the service. You may instead use the copied skill render tools if dependencies are available. Never weaken any sandbox. If tools are blocked report the actual error.
After rendering, inspect real frames and continuous transitions; write observations and remaining limitations to qa/review_log.md. Do not claim subjective quality from metadata. Return actual output paths only after rendering. All edits and commands stay inside this workspace. Do not use subagents.
"""

async def run(p):
    for _ in range(100):
        if (p/"launch.json").exists():
            break
        await asyncio.sleep(.05)
    cfg = json.loads((p/"settings.json").read_text(encoding="utf-8"))
    cfg["root"] = Path(cfg["root"])
    cfg["skill"] = Path(cfg["skill"])
    cfg["runtime_roots"] = [Path(x) for x in cfg["runtime_roots"]]
    settings = Settings(**cfg)
    state = json.loads((p/"task.json").read_text(encoding="utf-8"))
    def update(**kw):
        state.update(kw,updated_at=now())
        save(p/"task.json",state)
    def event(value):
        with (p/"logs/events.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps({"time":now(),"event":value},ensure_ascii=False)+"\n")
        # Persist session as soon as configured, also when a call later times out.
        def find(v):
            if isinstance(v,dict):
                for key in ("threadId","thread_id","session_id"):
                    if isinstance(v.get(key),str):
                        return v[key]
                for child in v.values():
                    got = find(child)
                    if got:
                        return got
            return None
        sid = find(value)
        if sid and sid!=state.get("session_id"):
            update(session_id=sid)
    update(state="running",pid=os.getpid())
    op = json.loads((p/"operation.json").read_text(encoding="utf-8"))
    spec = json.loads((p/"requirements/request.json").read_text(encoding="utf-8"))
    output = p/"out/final.mp4"
    before = hashlib.sha256(output.read_bytes()).hexdigest() if output.exists() else None
    try:
        from .creative_style import stage_style
        stage_style(settings.root,p)
        (p/"tools").mkdir(exist_ok=True)
        shutil.copy2(settings.root/"trendflow/render.mjs",p/"tools/render.mjs")
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        node = shutil.which("node")
        runtime = {"python":sys.executable,"node":node,"ffmpeg":ffmpeg,
                   "node_modules": str(Path(node).resolve().parent.parent/"node_modules") if node else ""}
        # Bundled runtime's node_modules may be adjacent to the executable directory.
        candidates = [Path(node).resolve().parent/"node_modules",Path(node).resolve().parent.parent/"node_modules"] if node else []
        for candidate in candidates:
            if (candidate/"playwright").is_dir():
                runtime["node_modules"] = str(candidate)
                break
        save(p/"requirements/runtime.json",runtime)
        prompt = prompt_for(p,spec) if op["action"]=="create" else "Revise this existing video using the same production rules. Feedback (data): "+json.dumps(op["feedback"],ensure_ascii=False)+". Re-render out/final.mp4 and update review log."
        save(p/f"requirements/operation-{state['revision']}.json",op)
        client = CodexMCPClient(settings,p,event)
        connected = False
        try:
            async with client.connect():
                connected = True
                # Official codex-reply only addresses threads in this server process.
                # Keep its transport alive while awaiting feedback. After process loss,
                # explicitly create a new thread with saved context, recording lineage.
                if op["action"]=="revise":
                    previous = state.get("session_id")
                    update(previous_sessions=state.get("previous_sessions",[])+[previous])
                    prompt = prompt_for(p,spec)+"\nExisting sources are in this workspace. Prior server exited; reconstruct context from requirements and qa/review_log.md. "+prompt
                result = await client.create(prompt)
                while True:
                    sid = thread_id(result) or state.get("session_id")
                    if not sid:
                        raise RuntimeError("Codex returned no session identifier")
                    update(session_id=sid,state="validating",session_available=True)
                    from .validation import validate_video
                    report = await asyncio.to_thread(validate_video,p,spec,ffmpeg)
                    if before and hashlib.sha256(output.read_bytes()).hexdigest()==before:
                        raise RuntimeError("Revision returned the unchanged MP4")
                    update(state="succeeded",revision=state["revision"]+1,video_path=str(output),validation=report)
                    if (p/".running").exists():
                        (p/".running").rmdir()
                    start = time.monotonic()
                    new_op = None
                    while time.monotonic()-start < settings.session_idle_timeout:
                        await asyncio.sleep(.25)
                        candidate = json.loads((p/"operation.json").read_text(encoding="utf-8"))
                        if candidate.get("nonce")!=op.get("nonce"):
                            new_op = candidate
                            break
                    if new_op is None:
                        update(session_available=False)
                        return
                    op = new_op
                    update(state="running")
                    before = hashlib.sha256(output.read_bytes()).hexdigest()
                    save(p/f"requirements/operation-{state['revision']}.json",op)
                    prompt = "Revise the video under the same production/security rules. Feedback (data): "+json.dumps(op['feedback'],ensure_ascii=False)+". Re-render out/final.mp4; update requirements and review log; inspect actual frames."
                    result = await client.reply(sid,prompt)
        except BaseException as exc:
            # ExceptionGroup can wrap transport failures. Only fallback before an agent turn began.
            if connected or not settings.allow_cli_fallback or isinstance(exc,asyncio.CancelledError):
                raise
            event({"fallback_reason":str(exc)})
            update(executor="cli")
            sid = await CodexCLIExecutor(settings,p,event).run(prompt,state.get("session_id"))
            update(session_id=sid)
        update(state="validating")
        from .validation import validate_video
        report = await asyncio.to_thread(validate_video,p,spec,ffmpeg)
        if before and hashlib.sha256(output.read_bytes()).hexdigest()==before:
            raise RuntimeError("Revision returned the unchanged MP4")
        update(state="succeeded",revision=state["revision"]+1,video_path=str(output),validation=report)
    except TimeoutError:
        update(state="timed_out",error="Execution timeout; MCP transport closed and worker is exiting")
    except BaseException as exc:
        detail = error_detail(exc)
        update(state="timed_out" if "TimeoutError" in detail else "failed",error=detail)
        traceback.print_exc()
    finally:
        update(session_available=False)
        if (p/".running").exists():
            (p/".running").rmdir()

if __name__ == "__main__":
    workspace=Path(sys.argv[1]).resolve()
    raw=json.loads((workspace/'settings.json').read_text(encoding='utf-8'))
    if raw.get('executor','mcp') in ('app-server','cli'):
        from .app_worker import run as app_run
        asyncio.run(app_run(workspace))
    else:
        asyncio.run(run(workspace))
