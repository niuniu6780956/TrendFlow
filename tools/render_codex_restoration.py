"""Render only proven Codex-authored source through the existing trusted bridge."""
import json,math,shutil,struct,wave
from pathlib import Path
from uuid import uuid4
from trendflow.config import ROOT
from trendflow.agents.technical import prepare_technical_workspace
from trendflow.wsl_runtime import runtime_manifest
from trendflow.render_bridge import RenderBridge
from trendflow.validation import validate_video
from trendflow.gateway.config import atomic_json
from tools.accept_codex_restoration import sha


def seed_workspace(root):
    root=prepare_technical_workspace(root)
    for name,text in {'requirements/brief.md':'Isolated technical acceptance:6 seconds,640x360,15fps; no production task.',
        'narration/script.md':'No narration or TTS. Local quiet synthetic 330Hz test tone only.',
        'storyboard/shots.md':'0-2 circle moves left to center;2-4 square enters;4-6 shapes exchange continuously.',
        'qa/review_log.md':'Technical fixture only. No subjective production-film acceptance claimed.'}.items():
        (root/name).write_text(text,encoding='utf8')
    atomic_json(root/'requirements/request.json',{'width':640,'height':360,'fps':15,'duration':6})
    atomic_json(root/'requirements/runtime.json',runtime_manifest())
    shutil.copyfile(ROOT/'trendflow/render.mjs',root/'tools/render.mjs')
    if not (root/'audio/final.wav').exists():
        with wave.open(str(root/'audio/final.wav'),'wb') as audio:
            audio.setparams((1,2,48000,0,'NONE','not compressed'))
            audio.writeframes(b''.join(struct.pack('<h',int(1400*math.sin(i*2*math.pi*330/48000))) for i in range(6*48000)))
    return root


def render():
    out=ROOT/'reports/codex-restoration/l4';source=out.parent/'l3';receipt=json.loads((source/'receipt.local.json').read_text())
    if receipt['status']!='passed':raise ValueError('Codex source generation did not pass')
    root=seed_workspace(out/'technical')
    for name,digest in receipt['source_hashes'].items():
        old=source/'technical'/name
        if sha(old)!=digest:raise ValueError('Codex source changed')
        target=root/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(old,target)
    with (out/'once.lock').open('x'):pass
    result=RenderBridge(root).render({'id':uuid4().hex,'mode':'final'})
    atomic_json(out/'render.local.json',result)
    if not result['passed']:raise RuntimeError('Single render failed; no repeat')
    import imageio_ffmpeg
    verified=validate_video(root,{'width':640,'height':360,'fps':15,'duration':6},imageio_ffmpeg.get_ffmpeg_exe())
    deterministic=json.loads((root/'qa/determinism.json').read_text())
    result={'stage':'L4','status':'passed','model_turns':0,'render_executions':1,
        'source_provenance':'actual L3 Codex files copied byte-for-byte; host did not author animation',
        'source_hashes':receipt['source_hashes'],'video_sha256':sha(root/'out/final.mp4'),
        'video_bytes':(root/'out/final.mp4').stat().st_size,'validation':verified,'determinism':deterministic,
        'path':str(root/'out/final.mp4'),'audio_origin':'local synthetic technical tone, not speech or licensed music service'}
    atomic_json(out/'receipt.local.json',result);print(json.dumps(result,ensure_ascii=False))
    return result


if __name__=='__main__':render()
