"""Refine conservative DOM-range warnings using actual decoded glyph ink.

Only supports the distinct red date / dark-green fact pair in this project.
Other collision types remain unresolved, never silently waived.
"""
import argparse,json,subprocess,math
from pathlib import Path
import numpy as np
import imageio_ffmpeg
from trendflow.gateway.config import atomic_json

def check(root,trajectory):
    root=Path(root);d=json.loads(Path(trajectory).read_text(encoding='utf8'))
    warnings={x['f']:x for x in d['text_collisions']};evidence=[];unsupported=[]
    ff=imageio_ffmpeg.get_ffmpeg_exe();process=subprocess.Popen([ff,'-v','error','-i',str(root/'out/final.mp4'),'-an','-vf','scale=960:540','-pix_fmt','rgb24','-f','rawvideo','-'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for f in range(300):
            raw=process.stdout.read(960*540*3)
            if len(raw)!=960*540*3:raise ValueError('Incomplete actual frame decode')
            if f not in warnings:continue
            row=warnings[f]
            if row['collisions']!=[['date','fact']]:unsupported.append(f);continue
            frame=np.frombuffer(raw,dtype=np.uint8).reshape(540,960,3)
            bounds={}
            for name in ('date','fact'):
                box=next(x['rect'] for x in row['entries'] if x['id']==name)
                x0=max(0,math.floor(box['left']/2));x1=min(960,math.ceil(box['right']/2));y0=max(0,math.floor(box['top']/2));y1=min(540,math.ceil(box['bottom']/2))
                pixels=frame[y0:y1,x0:x1].astype(np.int16);r,g,b=pixels[:,:,0],pixels[:,:,1],pixels[:,:,2]
                mask=(r>110)&(r>g*1.4)&(g<140)&(b<130) if name=='date' else (r<100)&(g<150)&(b<130)&(g>r*1.1)
                ys,xs=np.where(mask)
                if len(xs)<20:raise ValueError('Insufficient decoded glyph pixels')
                bounds[name]={'left':int(xs.min()+x0)*2,'right':int(xs.max()+x0+1)*2,'top':int(ys.min()+y0)*2,'bottom':int(ys.max()+y0+1)*2}
            a,b=bounds['date'],bounds['fact'];overlap=a['left']<b['right'] and a['right']>b['left'] and a['top']<b['bottom'] and a['bottom']>b['top']
            evidence.append({'frame':f,'time':f/30,'decoded_ink_bounds':bounds,'overlap':overlap,'vertical_gap':b['top']-a['bottom']})
        err=process.stderr.read();code=process.wait(timeout=30)
        if code:raise ValueError('FFmpeg decode failed')
    finally:
        if process.poll() is None:process.kill();process.wait(timeout=10)
    report={'passed':not unsupported and all(not e['overlap'] for e in evidence),'original_DOM_range_warnings':len(warnings),'supported_refinements':len(evidence),'unsupported_frames':unsupported,
        'actual_decoded_frames':300,'evidence':evidence,'scope':'Only distinct red date and green fact glyph extents within their measured DOM ranges, sampled every actual encoded frame at half spatial resolution; other warnings not excused. Human/complete-video review remains separate.'}
    atomic_json(root/'qa/actual-glyph-separation.json',report);return report

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('workspace');p.add_argument('trajectory');args=p.parse_args();r=check(args.workspace,args.trajectory);print(json.dumps({k:v for k,v in r.items() if k!='evidence'},ensure_ascii=False))
