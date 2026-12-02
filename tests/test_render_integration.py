"""Opt-in trusted renderer fixture, separate from autonomous Codex acceptance."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import wave
import struct
import math
import pytest
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.validation import validate_video

@pytest.mark.skipif(os.getenv('TRENDFLOW_TEST_RENDER')!='1',reason='Set TRENDFLOW_TEST_RENDER=1 for real Chrome/ffmpeg render')
def test_real_render(tmp_path):
    import imageio_ffmpeg
    for folder in ('src','audio','out','qa','requirements','narration','storyboard','logs'):
        (tmp_path/folder).mkdir()
    spec = {'width':640,'height':360,'fps':15,'duration':2}
    save(tmp_path/'requirements/request.json',spec)
    node = Path(shutil.which('node')).resolve()
    modules = node.parent.parent/'node_modules'
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    save(tmp_path/'requirements/runtime.json',{'node_modules':str(modules),'ffmpeg':ff})
    (tmp_path/'src/index.html').write_text('''<canvas id="c" width="640" height="360"></canvas><style>body{margin:0}</style><script>
    const x=c.getContext('2d'); window.DUR=2;
    window.render=t=>{x.fillStyle='#182843';x.fillRect(0,0,640,360);x.fillStyle='#f4ca67';x.beginPath();x.arc(100+t*180,180,45,0,Math.PI*2);x.fill()};window.READY=true;
    </script>''',encoding='utf-8')
    with wave.open(str(tmp_path/'audio/final.wav'),'wb') as w:
        w.setparams((1,2,48000,0,'NONE','not compressed'))
        w.writeframes(b''.join(struct.pack('<h',int(1500*math.sin(i*2*math.pi*220/48000))) for i in range(96000)))
    for name in ('requirements/brief.md','narration/script.md','storyboard/shots.md','qa/review_log.md'):
        (tmp_path/name).write_text('Renderer test fixture; no creative quality claim.',encoding='utf-8')
    run = subprocess.run([str(node),str(ROOT/'trendflow/render.mjs'),'final'],cwd=tmp_path,capture_output=True,timeout=120)
    assert run.returncode==0,run.stderr.decode('utf-8',errors='replace')
    assert validate_video(tmp_path,spec,ff)['passed']
