"""C.13 local normal-production QA and actual-MP4 comparison, no model calls."""
import argparse,json,subprocess,shutil
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import imageio_ffmpeg
from tools.production_c13 import OUT
from tools.production_c12 import load
from trendflow.config import ROOT
from trendflow.gateway.config import atomic_json
from trendflow.collaboration.artifacts import file_hash

def locate(version):
    formal=OUT/(version+'_composition_engineer')
    if (formal/'receipt.local.json').exists() and load(formal/'receipt.local.json')['status']=='completed':return formal/'technical'
    fallback=OUT/(version+'_host-candidate')
    if (fallback/'out/final.mp4').exists():return fallback
    raise ValueError('No actual candidate MP4')

def extract(ff,video,t,target):
    subprocess.run([ff,'-y','-v','error','-ss',str(t),'-i',str(video),'-frames:v','1',str(target)],capture_output=True,check=True,timeout=30)

def verify(version):
    from trendflow.production.reviewer import technical_review,contact_sheets
    root=locate(version);video=root/'out/final.mp4';before=file_hash(video)
    report,page=technical_review(root,'c13-'+version)
    sheets=contact_sheets(root,'c13-'+version,page)
    dest=OUT/(version+'-comparison');dest.mkdir(exist_ok=True);ff=imageio_ffmpeg.get_ffmpeg_exe()
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',24)
    # Decode matching timestamps from both actual MP4s, including4-5s and ending.
    times=[.5,1.5,3.0,4.1,4.5,4.9,6.7,8.7]
    contact=Image.new('RGB',(1920,8*310),'#15171c');draw=ImageDraw.Draw(contact)
    for i,t in enumerate(times):
        for col,(label,path) in enumerate([('V1',OUT/'frozen/out/final.mp4'),(version.upper(),video)]):
            frame=dest/f'{label}-{i}.png';extract(ff,path,t,frame)
            im=Image.open(frame).convert('RGB');im.thumbnail((960,270));x=col*960
            contact.paste(im,(x,i*310+38));draw.text((x+20,i*310+5),f'{label} | {t:.2f}s | decoded MP4',font=font,fill='white')
    contact.save(dest/'v1-candidate-comparison.jpg',quality=94)
    trans=Image.new('RGB',(1920,4*310),'#15171c');d=ImageDraw.Draw(trans)
    for i,t in enumerate([4.1,4.35,4.65,4.9]):
        for col,(label,path) in enumerate([('V1',OUT/'frozen/out/final.mp4'),(version.upper(),video)]):
            frame=dest/f'transition-{label}-{i}.png';extract(ff,path,t,frame)
            im=Image.open(frame).convert('RGB').resize((960,270));trans.paste(im,(col*960,i*310+38));d.text((col*960+18,i*310+5),f'{label} | {t:.2f}s',font=font,fill='white')
    trans.save(dest/'transition-comparison.jpg',quality=94)
    assert before==file_hash(video)
    protected=load(OUT/'frozen-manifest.local.json')
    actual_voice={n:file_hash(root/n)==h for n,h in protected.items() if n.startswith('audio/') or n.startswith('narration/')}
    record={'version':version,'video_sha256':before,'video_relative_to_project':video.relative_to(ROOT).as_posix(),'bytes':video.stat().st_size,
      'normal_narrated_QA':report,'frozen_audio_and_narration':actual_voice,'contact_sheets':[str(s.relative_to(ROOT)) for s in sheets],
      'v1_comparison':str((dest/'v1-candidate-comparison.jpg').relative_to(ROOT)),'transition_comparison':str((dest/'transition-comparison.jpg').relative_to(ROOT)),
      'frames_origin':'actual MP4 decoding, same timestamps','professional_acceptance':'separate Gemini full-video review; measurements do not certify aesthetics','model_calls':0}
    atomic_json(OUT/(version+'-measurements.local.json'),record)
    print(json.dumps({'version':version,'video':str(video),'QA_passed':report['passed'],'all_audio_frozen':all(actual_voice.values()),'video_sha256':before},ensure_ascii=False),flush=True)
    return record

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('version',choices=['v2','v3']);args=parser.parse_args();verify(args.version)
