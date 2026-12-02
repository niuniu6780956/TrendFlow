"""Validate and package the actual MiniMax replacement MP4. No API requests."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import imageio_ffmpeg
from PIL import Image,ImageDraw

from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.validation import validate_video


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    info=read(ROOT/'logs/minimax-revoice.json');p=Path(info['workspace']);ff=imageio_ffmpeg.get_ffmpeg_exe()
    spec=read(p/'requirements/request.json')
    service_report=validate_video(p,spec,ff)
    subprocess.run([sys.executable,str(ROOT/'tools/qa_narrated_video.py'),str(p)],cwd=ROOT,check=True,capture_output=True)
    sync=read(p/'qa/narration-sync-and-mix.json')
    if not sync['checks']['loudness'] and all(value for key,value in sync['checks'].items() if key!='loudness'):
        gain=-14-float(sync['loudness']['input_i'])
        if abs(gain)>6 or float(sync['loudness']['input_tp'])+gain> -1.5:
            raise RuntimeError('Loudness needs a new mix; linear gain would exceed peak limit')
        adjusted=p/'audio/final-adjusted.wav'
        subprocess.run([ff,'-v','error','-y','-i',str(p/'audio/final.wav'),'-af',f'volume={gain:.4f}dB',
                        '-c:a','pcm_s16le',str(adjusted)],check=True,capture_output=True)
        adjusted.replace(p/'audio/final.wav')
        remux=p/'out/remixed.mp4'
        subprocess.run([ff,'-v','error','-y','-i',str(p/'out/final.mp4'),'-i',str(p/'audio/final.wav'),
                        '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k','-t','39',
                        '-movflags','+faststart',str(remux)],check=True,capture_output=True)
        remux.replace(p/'out/final.mp4')
        save(p/'qa/mix-gain-adjustment.json',{'gain_db':gain,'reason':'Final AAC measured below target loudness; adjust mix only, video stream copied, no synthesis retry'})
        service_report=validate_video(p,spec,ff)
        subprocess.run([sys.executable,str(ROOT/'tools/qa_narrated_video.py'),str(p)],cwd=ROOT,check=True,capture_output=True)
        sync=read(p/'qa/narration-sync-and-mix.json')
    assert sync['passed'] and read(p/'qa/determinism.json')['passed']
    engine_unchanged=sha(p/'tools/render.mjs')==sha(ROOT/'trendflow/render.mjs')
    assert engine_unchanged
    times=[.6,2.5,5.5,7.8,10.2,14,17.5,20.8,23.8,26,30,37]
    def sheet(times,target,columns=4):
        rows=(len(times)+columns-1)//columns
        canvas=Image.new('RGB',(480*columns,294*rows),'#f1efe6');draw=ImageDraw.Draw(canvas)
        frame=p/'qa/.extract.png'
        for index,time in enumerate(times):
            subprocess.run([ff,'-v','error','-y','-ss',str(time),'-i',str(p/'out/final.mp4'),'-frames:v','1','-vf','scale=480:270',str(frame)],capture_output=True,check=True)
            with Image.open(frame) as image:canvas.paste(image.convert('RGB'),((index%columns)*480,(index//columns)*294))
            draw.text(((index%columns)*480+8,(index//columns)*294+275),f'{time:.3f} s',fill='#192b30')
        canvas.save(target);frame.unlink(missing_ok=True)
    sheet(times,p/'qa/keyframes-final.png')
    sheet([12+i*.25 for i in range(12)],p/'qa/gpu-camera-continuous.png')
    sheet([24+i*.25 for i in range(12)],p/'qa/cooperation-continuous.png')
    subprocess.run([ff,'-v','error','-y','-ss','17.5','-i',str(p/'out/final.mp4'),'-frames:v','1',str(p/'out/poster.png')],capture_output=True,check=True)
    usage=read(p/'narration/voice-usage.json')
    report={'passed':True,'technical':service_report,'voice_and_mix':sync,'renderer_sha256':sha(p/'tools/render.mjs'),
            'renderer_unchanged':engine_unchanged,'video_sha256':sha(p/'out/final.mp4'),'model_calls_this_replacement':0,
            'model_accounting_scope':'Additional production App Server/model API calls only; parent chat and independent review usage are not exposed and are excluded.',
            'voice_usage':usage,'visual_review':'See independent-review.md if available. Frames do not prove subjective audio naturalness.'}
    save(p/'qa/replacement-report.json',report)
    state=read(p/'task.json');state.update(state='succeeded',stage='completed',updated_at=now(),video_path=str(p/'out/final.mp4'),validation=service_report)
    save(p/'task.json',state)
    dest=ROOT/'output/TrendFlow-GPU-vs-CPU-MiniMax';dest.mkdir(parents=True,exist_ok=True)
    for source,target in {'out/final.mp4':'GPU-vs-CPU-MiniMax-1080p.mp4','out/poster.png':'poster.png',
        'audio/minimax-0.mp3':'MiniMax-配音.mp3','audio/narration.wav':'MiniMax-配音.wav','narration/script.md':'解说稿.txt',
        'narration/captions.srt':'中文字幕.srt','src/timeline.js':'timeline.js','storyboard/shots.md':'分镜.md',
        'qa/keyframes-final.png':'关键帧联系表.png','qa/replacement-report.json':'replacement-report.json',
        'narration/voice-usage.json':'voice-usage.json'}.items():shutil.copy2(p/source,dest/target)
    summary=f'''# GPU/CPU 视频 MiniMax 配音替换版

已保留原Sarah版，本次输出独立MiniMax版。成片39秒、1920×1080、30fps、1170帧；完整解码、音轨、帧数、无持续黑帧、确定性、配音哈希、字幕全文和时间边界检查通过。

用户选择精英青年男声 male-qn-jingying / speech-2.8-hd。原解说稿164字符，实际配音34.1039375秒。真实合成一次，官方usage_characters=299；没有自动重试或购买套餐。此前短试听34计费字符另有独立记录，不包含在本次299中；金额未由接口返回。

本次使用已完成的动画源码，在原语音与MiniMax实测词/句边界之间建立23个单调锚点，重新排字幕、镜头推进和音效，重新混音后逐帧渲染。没有拉伸或加速配音。配音替换未调用额外Codex App Server或模型API，创作执行器新增Token为0；当前聊天和独立审片用量未由接口提供，未纳入。没有更改原渲染引擎、账号配置或WSL安全策略。

混音实测 {sync['loudness']['input_i']} LUFS，真峰值 {sync['loudness']['input_tp']} dBTP。波形/时间戳和抽帧检查不能代替耳机试听与用户终审；沿用原视觉设计，标签靠近引脚等已有瑕疵仍可能可见。

旧版：output/TrendFlow-GPU-vs-CPU/GPU-vs-CPU-1080p.mp4。
本版工作空间：workspaces/{p.name}。
统一时间轴在timeline.js，实测映射在源码包narration/visual-retiming.json。
重建时在当前TrendFlow项目运行 tools/replace_gpu_voice.py stills 和 final；只渲染本地已准备资源，不需要再次合成。源码包包含音频分轨、字体及许可证、解说稿、字幕、分镜和QA材料；不含密钥或账号凭据。
'''
    (dest/'替换与消耗报告.md').write_text(summary,encoding='utf-8')
    (p/'BUILD.md').write_text(summary,encoding='utf-8')
    with zipfile.ZipFile(dest/'animation-source.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        for folder in ('src','assets','audio','narration','storyboard','requirements','qa'):
            for file in sorted((p/folder).rglob('*')):
                if file.is_file() and file.resolve().is_relative_to(p.resolve()):archive.write(file,file.relative_to(p))
        archive.write(p/'BUILD.md','BUILD.md')
    save(dest/'manifest.json',{file.name:{'bytes':file.stat().st_size,'sha256':sha(file)} for file in dest.iterdir() if file.is_file() and file.name!='manifest.json'})
    print(json.dumps({'delivery':str(dest),'passed':True,'speech_seconds':sync['speech_duration'],'billed_characters':usage['billed_characters'],
                      'loudness':sync['loudness']['input_i'],'true_peak':sync['loudness']['input_tp']},ensure_ascii=False))


if __name__=='__main__':main()
