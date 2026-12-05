"""Local thumbnails and measured property tags; never remote media analysis."""
from pathlib import Path
import json
import subprocess
from ..collaboration.artifacts import file_hash


def previews(path,directory,analysis):
    p=Path(path);out=Path(directory);out.mkdir(parents=True,exist_ok=True);files=[]
    from PIL import Image,ImageDraw,ImageOps,ImageFont
    if p.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.bmp'):
        with Image.open(p) as image:
            image=ImageOps.contain(image.convert('RGB'),(480,320));target=out/'thumbnail.png';image.save(target);files.append(target)
    if analysis.get('has_video'):
        import imageio_ffmpeg
        duration=analysis['duration']
        for i,fraction in enumerate((.1,.5,.9)):
            target=out/f'keyframe-{i}.png'
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-ss',str(duration*fraction),'-i',str(p),'-frames:v','1','-vf','scale=480:-2',str(target)],capture_output=True,check=True,timeout=45)
            files.append(target)
    if analysis.get('waveform_rms'):
        values=analysis['waveform_rms'];im=Image.new('RGB',(900,220),'#112632');draw=ImageDraw.Draw(im);maximum=max(values) or 1
        for i,value in enumerate(values):
            x=round(i*899/max(1,len(values)-1));h=value/maximum*95;draw.line((x,110-h,x,110+h),fill='#70e0bb')
        target=out/'waveform.png';im.save(target);files.append(target)
    if p.suffix.lower() in ('.ttf','.otf'):
        font=ImageFont.truetype(str(p),48);im=Image.new('RGB',(900,220),'#112632');ImageDraw.Draw(im).text((30,50),'TrendFlow 字体与字幕预览 123',font=font,fill='white')
        target=out/'font-preview.png';im.save(target);files.append(target)
        analysis['font_family'],analysis['font_style']=font.getname()
    return [{'path':str(f),'sha256':file_hash(f),'source':'local deterministic preview'} for f in files]
