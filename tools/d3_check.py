import argparse,json,uuid
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.music.engine import read
from trendflow.render_bridge import RenderBridge
from trendflow.layout import review_layout
from trendflow.production.reviewer import technical_review,contact_sheets


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['stills-layout','final-review']);args=parser.parse_args()
    p=Path(read(ROOT/'output/TrendFlow-Opening-V0.5.3/current.json')['workspace'])
    if args.mode=='stills-layout':
        result=RenderBridge(p).render({'id':uuid.uuid4().hex,'mode':'stills'});save(p/'qa/stills-result.json',result);print('Stills:',result,flush=True)
        if not result['passed']:raise RuntimeError('Actual still preview failed')
        result=review_layout(p);print(json.dumps({'layout_passed':result['passed'],'sampled_frames':result['coverage']['sampled_frames'],'issues':[{k:v for k,v in i.items() if k!='observed_times'} for i in result['issues']]},ensure_ascii=False),flush=True)
    else:
        result=RenderBridge(p).render({'id':uuid.uuid4().hex,'mode':'final'});save(p/'qa/final-render.json',result);print('Render:',result,flush=True)
        if not result['passed']:raise RuntimeError('Actual final rendering failed')
        result,page=technical_review(p,'review-final');contact_sheets(p,'review-final',page);print(json.dumps({'technical_passed':result['passed'],'checks':result['checks'],'loudness':result['loudness'],'caption_failures':result['caption_failures']},ensure_ascii=False),flush=True)
        if not result['passed']:raise RuntimeError('Actual technical QA did not pass')


if __name__=='__main__':main()
