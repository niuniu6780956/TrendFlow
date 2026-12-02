"""Trusted test fixture: render the unchanged engine inside the Linux sandbox."""
import json,math,struct,subprocess,shutil,wave
from pathlib import Path
from trendflow.config import Settings
from trendflow.wsl_runtime import linux_path,prefix,runtime_manifest
from trendflow.service import save
from trendflow.validation import validate_video

def main():
    s=Settings(execution_environment='wsl',voice_provider='none')
    p=s.root/'logs/wsl-render-probe'
    for folder in ('tools','src','assets','audio','out','qa','requirements','narration','storyboard','logs','skill','reference','.tmp','.cache','.config'):
        (p/folder).mkdir(parents=True,exist_ok=True)
    spec={'width':640,'height':360,'fps':15,'duration':2}
    save(p/'requirements/request.json',spec);save(p/'requirements/runtime.json',runtime_manifest())
    shutil.copy2(s.root/'trendflow/render.mjs',p/'tools/render.mjs')
    (p/'src/index.html').write_text('''<canvas id="c" width="640" height="360"></canvas><style>body{margin:0}</style><script>const x=c.getContext('2d');window.DUR=2;window.render=t=>{x.fillStyle='#182843';x.fillRect(0,0,640,360);x.fillStyle='#f4ca67';x.beginPath();x.arc(100+t*180,180,45,0,Math.PI*2);x.fill()};window.READY=true;</script>''',encoding='utf8')
    with wave.open(str(p/'audio/final.wav'),'wb') as w:
        w.setparams((1,2,48000,0,'NONE','not compressed'))
        w.writeframes(b''.join(struct.pack('<h',int(1500*math.sin(i*2*math.pi*220/48000))) for i in range(96000)))
    for name in ('requirements/brief.md','narration/script.md','storyboard/shots.md','qa/review_log.md'):
        (p/name).write_text('Engine fixture only. No autonomous creative quality claim.',encoding='utf8')
    args=prefix(s)+['--cd',linux_path(p),'--exec','/opt/trendflow/codex/codex']
    for value in s.config_overrides(p): args+=['--config',value]
    args+=['sandbox','--permission-profile','trendflow','-C',linux_path(p),'--','/opt/trendflow/node/bin/node','tools/render.mjs','final']
    result=subprocess.run(args,capture_output=True,timeout=120)
    report={'returncode':result.returncode,'stdout':result.stdout.decode(errors='replace'),'stderr':result.stderr.decode(errors='replace'),'passed':False}
    if result.returncode==0:
        import imageio_ffmpeg
        report['validation']=validate_video(p,spec,imageio_ffmpeg.get_ffmpeg_exe());report['passed']=report['validation']['passed']
    save(p/'report.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
