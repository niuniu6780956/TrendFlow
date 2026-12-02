"""Actual four-composition and continuous-source-frame inspection, before MP4."""
import json,subprocess
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.music.engine import read
from trendflow.render_bridge import host_runtime
from trendflow.mcp_client import clean_env
from trendflow.resource_gate import HeavyWorkGate
from trendflow.layout import review_layout


def main():
    p=Path(read(ROOT/'output/TrendFlow-Bold-V0.5.4/current.json')['workspace']);runtime=host_runtime();save(p/'requirements/review-runtime.json',runtime)
    save(p/'requirements/review-job.json',read(p/'requirements/preview-job.json'))
    with HeavyWorkGate('d4-design-preview'):
        result=subprocess.run([runtime['node'],str(ROOT/'trendflow/review_page.mjs')],cwd=p,env=clean_env(),capture_output=True,timeout=180)
    (p/'logs/design-preview.log').write_bytes(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError('Actual preview failed; inspect logs/design-preview.log')
    page=read(p/'qa/style-preview/page-review.json');font=ImageFont.truetype(str(p/'assets/fonts/NotoSansSC.ttf'),22)
    for c in range(len(read(p/'requirements/preview-job.json')['transitions'])):
        rows=[r for r in page['strip'] if r['cut_index']==c];sheet=Image.new('RGB',(1920,580),'#191B1C');draw=ImageDraw.Draw(sheet)
        for i,row in enumerate(rows):
            x=(i%4)*480;y=(i//4)*290;image=Image.open(p/row['path']).convert('RGB').resize((480,270));sheet.paste(image,(x,y+20));draw.text((x+8,y),f"{row['time']:.3f}s",font=font,fill='#EFEDE4')
        sheet.save(p/f'qa/style-preview/transition-{c+1}-sheet.jpg',quality=95)
    sheet=Image.new('RGB',(1920,1120),'#191B1C');draw=ImageDraw.Draw(sheet)
    for i,row in enumerate(page['frames'][:4]):
        x=(i%2)*960;y=(i//2)*560;im=Image.open(p/row['path']).convert('RGB').resize((960,540));sheet.paste(im,(x,y+20));draw.text((x+8,y),f"{row['time']:.2f}s",font=font,fill='#EFEDE4')
    sheet.save(p/'qa/style-preview/compositions-sheet.jpg',quality=96)
    if len(page['frames'])>4:
        sheet=Image.new('RGB',(1920,580),'#191B1C');draw=ImageDraw.Draw(sheet)
        for i,row in enumerate(page['frames'][4:]):
            x=(i%4)*480;y=(i//4)*290;im=Image.open(p/row['path']).convert('RGB').resize((480,270));sheet.paste(im,(x,y+20));draw.text((x+8,y),f"{row['time']:.2f}s",font=font,fill='#EFEDE4')
        sheet.save(p/'qa/style-preview/camera-motion-sheet.jpg',quality=96)
    report=review_layout(p);print(json.dumps({'frames':page['frames'],'layout_passed':report['passed'],'layout_samples':report['coverage']['sampled_frames'],'issues':[{k:v for k,v in r.items() if k!='observed_times'} for r in report['issues']]},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
