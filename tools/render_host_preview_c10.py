"""Local host rendering feasibility only. Never a Codex or Agent delivery."""
import json,shutil,subprocess,sqlite3
from pathlib import Path
from trendflow.collaboration import CollaborationStore
from trendflow.collaboration.artifacts import ArtifactStore,file_hash
from trendflow.agents.context_builder import inspect_media
from trendflow.gateway.config import atomic_json


def render(root,pid):
    root=Path(root).resolve();workspace=root/'reports/collaboration/c10/host-preview'
    for name in ('requirements','src','assets','audio','qa','out'):(workspace/name).mkdir(parents=True,exist_ok=True)
    store=CollaborationStore(root/'data/collaboration')
    try:
        manuscript=max((a for a in store.artifacts(pid) if a['artifact_type']=='script.json'),key=lambda a:a['version'])
        source=ArtifactStore(store).verify(pid,manuscript['artifact_id'])[1]
        script=json.loads(source.read_text(encoding='utf8'))
    finally:store.close()
    runtime=json.loads((root/'output/TrendFlow-Opening-V0.5.3/D3/requirements/runtime.json').read_text(encoding='utf8'))
    assert Path(runtime['ffmpeg']).is_file() and Path(runtime['node_modules']).is_dir()
    atomic_json(workspace/'requirements/runtime.json',runtime)
    atomic_json(workspace/'requirements/request.json',{'width':640,'height':360,'duration':20,'fps':15})
    font=root/'output/TrendFlow-AutoFA-V0.5/assets/fonts/NotoSansSC.ttf'
    shutil.copyfile(font,workspace/'assets/NotoSansSC.ttf')
    shutil.copyfile(font.with_name('OFL.txt'),workspace/'assets/OFL.txt')
    page='''<!doctype html><meta charset="utf-8"><style>
    @font-face{font-family:Noto;src:url('/assets/NotoSansSC.ttf')}
    *{box-sizing:border-box}body{margin:0;background:#111a2a;color:#f3efe5;font-family:Noto}
    main{width:640px;height:360px;padding:30px 36px;overflow:hidden;position:relative}
    small{color:#a0c0d0;font-size:12px}h1{font-size:36px;margin:18px 0 12px}
    p{font-size:19px;line-height:1.65;margin:0;max-width:550px}
    #bar{height:4px;background:#e4b46d;position:absolute;bottom:23px;left:36px;transform-origin:left}
    .disc{position:absolute;width:160px;height:160px;border:1px solid #6594b0;border-radius:50%;right:-40px;top:-50px;opacity:.35}
    </style><main><div class="disc"></div><small>HOST TECHNICAL PREVIEW · NOT CODEX / FINAL</small>
    <h1>译稿与人物线索</h1><p id="text"></p><div id="bar"></div></main><script>
    const lines=LINES; window.render=t=>{const i=t<3.5?0:t<15?1:2;
      document.querySelector('#text').textContent=lines[i];
      document.querySelector('#text').style.transform=`translateY(${8*(1-Math.min(1,(t-(i===0?0:i===1?3.5:15))*2))}px)`;
      document.querySelector('#bar').style.width=`${568*Math.max(0,Math.min(1,t/20))}px`;
      document.querySelector('.disc').style.transform=`translateX(${-t*2}px)`;};
    document.fonts.ready.then(()=>{window.render(0);window.READY=true});</script>'''
    # Use JSON strings as textContent, not untrusted executable HTML.
    lines=json.dumps([s['text'] for s in script['segments']],ensure_ascii=False).replace('<','\\u003c')
    (workspace/'src/index.html').write_text(page.replace('LINES',lines),encoding='utf8')
    c=sqlite3.connect((root/'media-library/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
    items=[(sha,Path(p),json.loads(m)) for sha,p,m in c.execute('select sha256,path,metadata_json from assets')];c.close()
    music=next(x for x in items if x[2]['name']=='Deep Urban')
    path=music[1] if music[1].is_absolute() else root/'media-library'/music[1]
    assert file_hash(path)==music[0]
    subprocess.run([runtime['ffmpeg'],'-y','-v','error','-i',str(path),'-t','20','-af','afade=t=out:st=18:d=2',
        '-ar','44100','-ac','1',str(workspace/'audio/final.wav')],check=True,capture_output=True,timeout=30)
    with (workspace/'render.local.log').open('wb') as log:
        subprocess.run(['node',str(root/'trendflow/render.mjs'),'final'],cwd=workspace,check=True,
            stdout=log,stderr=subprocess.STDOUT,timeout=180)
    video=workspace/'out/final.mp4';inspection=inspect_media(video,'video')
    decode=subprocess.run([runtime['ffmpeg'],'-v','info','-i',str(video),'-f','null','-'],capture_output=True,check=True,timeout=30)
    log=decode.stderr.decode('utf8',errors='replace')
    assert inspection['has_audio'] and inspection['duration']==20
    assert '640x360' in log and '15 fps' in log
    report={'evidence_type':'real local Chrome/FFmpeg host render; not a model call or Codex delivery',
        'manuscript_version':manuscript['version'],'manuscript_sha256':manuscript['content_hash'],
        'status':'technical preview only; storyboard update and preproduction review still pending',
        'sha256':file_hash(video),'bytes':video.stat().st_size,'duration_seconds':20,'width':640,'height':360,'fps':15,
        'complete_decode':True,'audio':'20-second licensed Deep Urban excerpt; no narration or TTS',
        'music_sha256':music[0],'font_sha256':file_hash(font),'source_sha256':file_hash(workspace/'src/index.html'),
        'determinism':json.loads((workspace/'qa/determinism.json').read_text()),'new_model_calls':0,'uploads':0,
        'not_verified':['actual narration timing','musical beat alignment','seven-role or Codex delivery','final film quality']}
    atomic_json(workspace.parent/'host-preview-result.local.json',report)
    print('Host preview decoded',report['duration_seconds'],report['width'],report['height'],report['fps'])


if __name__=='__main__':
    from trendflow.config import ROOT
    render(ROOT,'39f058e1af684dc993da664c228b3684')
