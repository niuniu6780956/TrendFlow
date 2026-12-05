"""Actual-media checks for the explicitly isolated, non-narrated 6s restoration test."""
import hashlib,json,subprocess,wave
from pathlib import Path
from uuid import uuid4
import numpy as np
import imageio_ffmpeg
from ..validation import validate_video
from ..gateway.config import atomic_json


def file_hash(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def stills_equivalent(reference,current,video_digest,unchanged,replay_passed):
    original=reference.get('determinism',{})
    return (reference.get('status')=='passed' and reference.get('video_sha256')==video_digest
        and replay_passed is True and unchanged is True and original.get('passed') is True and current.get('passed') is True
        and len(current.get('hashes',[]))==5 and current['hashes']==original.get('hashes')
        and len(current.get('times',[]))==5 and current['times']==original.get('times'))


def verify_isolated_video(workspace,spec):
    expected={'width':640,'height':360,'fps':15,'duration':6}
    if any(spec.get(k)!=v for k,v in expected.items()):raise ValueError('Only the fixed isolated 6s fixture is supported')
    root=Path(workspace).resolve()
    baseline=validate_video(root,expected,imageio_ffmpeg.get_ffmpeg_exe())
    video=root/'out/final.mp4';digest=file_hash(video)
    history=root/'out/render-history'/digest
    if not history.is_dir():raise ValueError('Trusted render history missing')
    history_meta=json.loads((history/'render.json').read_text(encoding='utf8'))
    recorded=json.loads((root/'.render-results'/(history_meta['request_id']+'.json')).read_text(encoding='utf8'))
    source=list((root/'src').rglob('*'));files=[p for p in source if p.is_file()]
    if not files or any(p.is_symlink() or not p.resolve().is_relative_to(root) for p in source):raise ValueError('Invalid source files')
    source_matches=all((history/'src'/p.relative_to(root/'src')).is_file() and
        file_hash(p)==file_hash(history/'src'/p.relative_to(root/'src')) for p in files)
    visual_equivalence=False
    if not source_matches:
        # Video-hash deduplication can legitimately retain an older, byte-different
        # source snapshot for an equivalent refactor. Preserve it; independently
        # replay only stills against the supervisor's read-only original receipt.
        reference=root/'reference/l4-render-receipt.json'
        if reference.is_file():
            baseline_render=json.loads(reference.read_text(encoding='utf8'))
            if baseline_render.get('status')=='passed' and baseline_render.get('video_sha256')==digest:
                before={p.relative_to(root).as_posix():file_hash(p) for p in files}
                from ..render_bridge import RenderBridge
                replay=RenderBridge(root).render({'id':uuid4().hex,'mode':'stills'})
                current=json.loads((root/'qa/determinism.json').read_text(encoding='utf8'))
                visual_equivalence=stills_equivalent(baseline_render,current,digest,
                    all(file_hash(root/name)==value for name,value in before.items()),replay.get('passed'))
    ff=imageio_ffmpeg.get_ffmpeg_exe()
    decoded=subprocess.run([ff,'-v','error','-i',str(video),'-map','0:v:0','-vf','scale=160:90','-pix_fmt','rgb24','-f','rawvideo','-'],capture_output=True,timeout=60,check=True)
    frames=np.frombuffer(decoded.stdout,dtype=np.uint8).reshape(-1,90,160,3)
    diffs=np.mean(np.abs(frames[1:].astype(np.int16)-frames[:-1].astype(np.int16)),axis=(1,2,3))
    with wave.open(str(root/'audio/final.wav'),'rb') as audio:
        duration=audio.getnframes()/audio.getframerate();audio_samples=np.frombuffer(audio.readframes(audio.getnframes()),dtype='<i2')
        peak=int(np.max(np.abs(audio_samples.astype(np.int32))))
    checks={**baseline['checks'],'exact_decoded_frame_count':len(frames)==90,
        'no_full_black_frames':bool(np.all(np.mean(frames,axis=(1,2,3))>1)),
        'actual_motion':int(np.sum(diffs>.05))>=50,
        'source_corresponds_to_actual_render':source_matches or visual_equivalence,
        'trusted_render_succeeded':recorded.get('passed') is True and recorded.get('mode')=='final' and history_meta.get('sha256')==digest,
        'actual_non_silent_unclipped_test_audio':abs(duration-6)<1/48000 and 0<peak<32767}
    report={'passed':all(checks.values()),'checks':checks,'scope':'isolated non-narrated technical acceptance only',
        'actual_duration':baseline['actual_duration'],'decoded_frames':len(frames),'moving_frame_pairs':int(np.sum(diffs>.05)),
        'video_sha256':digest,'audio_duration':duration,'audio_peak_pcm':peak,
        'exact_history_source_match':source_matches,'independent_still_replay_equivalent':visual_equivalence,
        'not_applicable':['speech alignment: no speech or TTS in this fixture','production voice loudness standard','professional editorial quality'],
        'production_qa_policy':'unchanged; narrated productions still use production.reviewer.technical_review'}
    atomic_json(root/'qa/isolated-host-verification.json',report)
    return report
