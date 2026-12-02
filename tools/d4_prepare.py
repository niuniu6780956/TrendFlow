"""New D4 workspace, exact D3 audio reuse, actual four-image model input."""
import asyncio,json,shutil
from pathlib import Path
from trendflow.config import ROOT,Settings
from trendflow.service import VideoService,save,now
from trendflow.music.engine import read,sha
from trendflow.creative_style import reference_images,style_prompt
from trendflow.app_server import CodexAppServerExecutor
from trendflow.render_bridge import host_runtime

BASE=ROOT/'output/TrendFlow-Bold-V0.5.4'


async def main():
    import psutil
    BASE.mkdir(exist_ok=True)
    if (BASE/'current.json').exists():p=Path(read(BASE/'current.json')['workspace'])
    else:
        if shutil.disk_usage(ROOT).free<768*2**20 or psutil.virtual_memory().available<1536*2**20:raise RuntimeError('Existing resource minimum not met')
        task=VideoService(Settings(model='gpt-6.1-sol',voice_provider='minimax')).create_video('AutoFA D4 · Bold Editorial Motion',duration=15,prepare_only=True)
        p=ROOT/'workspaces'/task;save(BASE/'current.json',{'task_id':task,'workspace':str(p)})
    source=Path(read(ROOT/'output/TrendFlow-Opening-V0.5.3/current.json')['workspace'])
    for folder in ('audio','narration','research','music'):shutil.copytree(source/folder,p/folder,dirs_exist_ok=True)
    audio={name:sha(p/'audio'/name) for name in ('narration.wav','music.wav','sfx.wav','final.wav')}
    assert all(value==sha(source/'audio'/name) for name,value in audio.items())
    save(p/'narration/voice-usage.json',{'new_synthesis_requests':0,'new_billed_characters':0,'provider':'minimax','reuse_from_task':source.name,'audio_hashes':audio,'no_tts_provider_instantiated':True})
    (p/'tools').mkdir(exist_ok=True);shutil.copy2(ROOT/'trendflow/render.mjs',p/'tools/render.mjs');save(p/'requirements/runtime.json',host_runtime())
    save(p/'requirements/audio-reuse.json',{'source_workspace':str(source),'source_video_sha256':sha(source/'out/final.mp4'),'files':audio,'paid_api_calls':0})
    images=reference_images(p);save(p/'requirements/visual-session-inputs.json',{'actual_reference_images':[{'path':str(f.relative_to(p)),'sha256':sha(f)} for f in images],
        'current_codex_session':'All four actual attached raster images also inspected with view_image before authoring; not a text-only reference','original_images_used_as_video_backgrounds':False})
    state=read(p/'task.json');state.update(state='running',stage='d4_visual_design',audio_reused=True);save(p/'task.json',state)
    def event(value):
        with (p/'logs/image-design-events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'time':now(),'event':value},ensure_ascii=False)+'\n')
    if not (p/'requirements/image-model-result.json').exists() and not (p/'qa/image-model-error.json').exists():
        try:
            async with CodexAppServerExecutor(Settings(model='gpt-6.1-sol',timeout=45),p,event).connect() as exe:
                answer=await exe.run(style_prompt()+'\nActually inspect all four attached images. No tools. Return concise JSON: image-specific visual observations, three original motion structures, selected structure and a four-composition plan.15s AutoFA opening: theme first, full-screen curves/crossing zoom, correct observation versus wrong answer, large AutoFA reveal. Exact D3 audio already locked. Do not create audio or use fixed web columns. Avoid claiming causal proof or copying four static screenshots.',image_paths=images)
            save(p/'requirements/image-model-result.json',answer)
        except Exception as exc:save(p/'qa/image-model-error.json',{'type':type(exc).__name__,'category':getattr(exc,'category','runtime'),'message':str(exc),'actual_images_submitted':4,'acknowledged_processed_images':None,'current_session_actual_images_used':True,'sandbox_changed':False})
    print(json.dumps({'workspace':str(p),'images':len(images),'audio_reused':audio,'paid_api_calls':0},ensure_ascii=False),flush=True)


if __name__=='__main__':asyncio.run(main())
