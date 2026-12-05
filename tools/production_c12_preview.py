"""Deliver a clearly labelled local preview from a failed Codex turn's real source.

Never upgrades that turn or fabricates formal role success. No model/TTS calls.
"""
import json,shutil,subprocess
from pathlib import Path
from uuid import uuid4
import imageio_ffmpeg
from tools.production_c12 import Production,OUT,load
from trendflow.agents.technical import prepare_technical_workspace
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json
from trendflow.render_bridge import RenderBridge,host_runtime


def verify(root):
    # Required host documentation is real provenance, not an invented QA pass.
    (root/'requirements/brief.md').write_text('Independent Ada10s local test;1920x1080@30. User requests playable MP4 even when role acceptance fails. Original20s production is untouched.',encoding='utf8')
    (root/'qa/review_log.md').write_text('Original Codex turn failed after writing source. Its Node VM tests passed; direct sandbox Chrome failed setsockopt. Host renders byte-identical candidate source with unchanged Chrome sandbox. Professional review pending; no formal technical-role success claimed.',encoding='utf8')
    from trendflow.production.reviewer import technical_review,contact_sheets
    report,page=technical_review(root,'c12-host')
    sheets=contact_sheets(root,'c12-host',page)
    shutil.copyfile(sheets[0],OUT/'contact-sheet.jpg')
    record={'status':'test_video_created','video_sha256':file_hash(root/'out/final.mp4'),
        'path':str(root/'out/final.mp4'),'qa_passed':report['passed'],'normal_qa':report,
        'formal_roles_passed':False,'release_status':'not approved; local test only',
        'contact_sheets':[str(x) for x in sheets],'model_calls':0,'tts_calls':0}
    atomic_json(root/'receipt.local.json',record)
    print(json.dumps({k:record[k] for k in ('status','video_sha256','path','qa_passed','formal_roles_passed')},ensure_ascii=False),flush=True)
    return record


def render():
    p=Production();root=OUT/'host-preview';prepare_technical_workspace(root)
    try:
        assert p.preproduction_passed()
        receipt=load(OUT/'animation_engineer/receipt.local.json');assert receipt['calls_started']==1
        source=OUT/'animation_engineer/technical'
        hashes={f.relative_to(source/'src').as_posix():file_hash(f) for f in (source/'src').rglob('*') if f.is_file()}
        assert set(hashes)=={'index.html','style.css','motion.js','timeline.js'}
        for folder in ('src','assets','audio','narration','storyboard'):
            for file in (source/folder).rglob('*'):
                if file.is_symlink() or not file.resolve().is_relative_to(source.resolve()):raise ValueError('Unsafe candidate source')
            shutil.copytree(source/folder,root/folder,dirs_exist_ok=True)
        atomic_json(root/'requirements/request.json',{'width':1920,'height':1080,'fps':30,'duration':10})
        atomic_json(root/'requirements/runtime.json',host_runtime())
        for name in ('render.mjs','request_render.py'):shutil.copyfile(Path('trendflow')/name,root/'tools'/name)
        # Use the licensed BGM under locked natural narration. No added SFX.
        ff=imageio_ffmpeg.get_ffmpeg_exe()
        filters=('[0:a]apad=whole_dur=10[v];[1:a]volume=0.055,afade=t=in:st=0.72:d=0.65,'
            'afade=t=out:st=8.3:d=1.7[m];[v][m]amix=inputs=2:normalize=0:duration=first,'
            'loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json[a]')
        command=[ff,'-y','-hide_banner','-i',str(root/'audio/narration.wav'),'-i',str(root/'audio/music.wav'),
            '-filter_complex',filters,'-map','[a]','-t','10','-ar','48000','-ac','1',str(root/'audio/final.wav')]
        result=subprocess.run(command,capture_output=True,check=True,timeout=60)
        (root/'logs/host-mix.log').write_bytes(result.stderr)
        manifest={'source':'failed real Codex animation turn, copied byte-for-byte; NOT a successful role report',
            'source_hashes':hashes,'narration_sha256':file_hash(root/'audio/narration.wav'),
            'music_selection':p.formal('music_director','music-selection.json')[1],
            'mix':'host FFmpeg voice+licensed music; no speech regeneration/trimming/speed change; SFX silence',
            'normal_narrated_QA':True,'formal_three_role_handoff':False}
        atomic_json(root/'provenance.local.json',manifest)
        # The test MP4 is explicitly requested even when professional roles fail.
        with (root/'render-once.lock').open('x'):pass
        rendered=RenderBridge(root).render({'id':uuid4().hex,'mode':'final'})
        atomic_json(root/'render.local.json',rendered)
        assert all(file_hash(root/'src'/name)==value for name,value in hashes.items())
        if not rendered['passed']:raise RuntimeError('Host preview render failed; not retried')
        verify(root)
    finally:p.store.close()

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--verify-existing',action='store_true');args=parser.parse_args()
    if args.verify_existing:verify(OUT/'host-preview')
    else:render()
