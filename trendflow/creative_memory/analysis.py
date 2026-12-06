"""Bounded local diagnostics. Never execute imported animation source."""
import json
import re
import subprocess
from pathlib import Path


def analyze(path,kind):
    p=Path(path);suffix=p.suffix.lower();result={'method':'local_deterministic','remote_requests':0,'limitations':[]}
    if suffix in ('.jpg','.jpeg','.png','.webp','.bmp'):
        from PIL import Image,ImageStat
        with Image.open(p) as im:
            im=im.convert('RGB');result['width'],result['height']=im.size
            small=im.copy();small.thumbnail((128,128))
            pal=small.quantize(colors=6);palette=pal.getpalette()
            result['palette']=[{'rgb':palette[i*3:i*3+3],'fraction':n/(small.width*small.height)} for n,i in sorted(pal.getcolors(),reverse=True)]
            gray=small.convert('L');result['mean_luminance']=ImageStat.Stat(gray).mean[0]
            result['composition_quadrant_luminance']=[ImageStat.Stat(gray.crop(box)).mean[0] for box in
                ((0,0,gray.width//2,gray.height//2),(gray.width//2,0,gray.width,gray.height//2),
                 (0,gray.height//2,gray.width//2,gray.height),(gray.width//2,gray.height//2,gray.width,gray.height))]
        result['limitations']=['Color/luminance measurements do not identify semantic subjects or aesthetic quality']
    elif suffix in ('.mp4','.mov','.webm','.mkv','.wav','.mp3','.flac','.m4a'):
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
        probe=subprocess.run([ff,'-hide_banner','-i',str(p)],capture_output=True,timeout=20)
        log=probe.stderr.decode('utf8',errors='replace');match=re.search(r'Duration: (\d+):(\d+):([\d.]+)',log)
        if not match:raise ValueError('Unrecognized media duration')
        result['duration']=sum(float(v)*k for v,k in zip(match.groups(),(3600,60,1)))
        result.update(has_video='Video:' in log,has_audio='Audio:' in log)
        if result['has_video']:
            video_line=next((line for line in log.splitlines() if 'Video:' in line),'')
            size=re.search(r'\b(\d{2,5})x(\d{2,5})\b',video_line)
            fps=re.search(r'([\d.]+) fps',video_line)
            if size:result.update(width=int(size[1]),height=int(size[2]))
            if fps:result['fps']=float(fps[1])
            sampled=min(60,result['duration'])
            check=subprocess.run([ff,'-hide_banner','-i',str(p),'-t',str(sampled),'-an','-vf',"select='gt(scene,0.3)',showinfo",'-f','null','-'],capture_output=True,timeout=90)
            if check.returncode:raise ValueError('Local video analysis failed')
            result['shot_change_candidates']=[float(x) for x in re.findall(r'pts_time:([\d.]+)',check.stderr.decode('utf8',errors='replace'))][:100]
            result['analyzed_seconds']=sampled
            result['limitations'].append('Scene-change candidates are not semantic shot labels or complete video understanding')
        if result['has_audio']:
            import numpy as np
            sampled=min(60,result['duration']);rate=8000
            result['audio_analyzed_seconds']=sampled
            audio=subprocess.run([ff,'-v','error','-i',str(p),'-t',str(sampled),'-vn','-ac','1','-ar',str(rate),'-f','f32le','-'],capture_output=True,timeout=40)
            if audio.returncode:raise ValueError('Local audio decode failed')
            x=np.frombuffer(audio.stdout,dtype='<f4');window=800;n=len(x)//window
            rms=np.sqrt(np.mean(x[:n*window].reshape(n,window)**2,axis=1)) if n else np.array([])
            peaks=[i for i in range(1,len(rms)-1) if rms[i]>rms[i-1] and rms[i]>rms[i+1] and rms[i]>np.median(rms)*1.2]
            result.update(waveform_rms=[round(float(v),5) for v in rms],waveform_step_seconds=.1,
                onset_candidates=[round(i*.1,2) for i in peaks[:200]],peak=float(np.max(np.abs(x))) if len(x) else 0)
            result['mood_candidates']=[{'tag':'平静' if len(rms) and float(np.mean(rms))<.08 else '强烈',
                'origin':'local_energy_heuristic_only','confidence':.2,'status':'candidate'}]
            result['limitations'].append('RMS/onsets do not infer emotion or guarantee true musical beats; existing licensed-library beat analysis is preserved separately')
    elif kind=='animation' or suffix in ('.json','.md','.txt','.css','.js','.mjs','.html','.svg'):
        text=p.read_text(encoding='utf8')[:200000]
        result.update(declared_exports=re.findall(r'export\s+(?:const|function|class)\s+(\w+)',text)[:60],
            parameter_candidates=sorted(set(re.findall(r'(?:config|options|params)\.(\w+)',text)))[:60],
            render_contract='render' in text and ('READY' in text or suffix in ('.js','.mjs')))
        result['limitations'].append('Static declarations only; source was not executed or proven reusable in every scene')
    else:result['limitations'].append('No local analyzer for this file type')
    return result
