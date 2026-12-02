"""Full render only after the actual key compositions and motion are reviewed."""
import json,uuid
from pathlib import Path
from PIL import Image
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.render_bridge import RenderBridge
from trendflow.layout import review_layout
from trendflow.production.reviewer import technical_review,contact_sheets


def main():
    base=ROOT/'output/TrendFlow-Bold-V0.5.4';p=Path(read(base/'current.json')['workspace'])
    keys=read(p/'qa/independent-key-compositions.json');motion=read(p/'qa/independent-motion-preview.json');layout=read(p/'qa/layout-review.json')
    assert keys['verdict']=='acceptable_for_motion_inspection' and motion['verdict']=='acceptable_for_final_render' and layout['passed']
    if (p/'qa/brand-raster-lock.json').exists():assert read(p/'qa/independent-determinism-recheck.json')['verdict']=='acceptable_for_final_render'
    frames=read(p/'qa/style-preview/page-review.json')['frames'][:4]
    assert len(frames)==4 and all(Image.open(p/r['path']).size==(1920,1080) for r in frames)
    expected=read(p/'requirements/audio-reuse.json')['files'];assert all(sha(p/'audio'/name)==value for name,value in expected.items())
    gate={'recorded_at':now(),'key_compositions_review':sha(p/'qa/independent-key-compositions.json'),'motion_review':sha(p/'qa/independent-motion-preview.json'),'pre_export_layout':sha(p/'qa/layout-review.json'),
        'key_frames':[{'path':r['path'],'sha256':sha(p/r['path']),'size':[1920,1080]} for r in frames],'source_files':{str(f.relative_to(p)):sha(f) for f in (p/'src').rglob('*') if f.is_file()},'audio_hashes':expected,
        'complete_mp4_existed_before_gate':(p/'out/final.mp4').exists(),'paid_api_calls':0}
    gate['local_recheck']=sha(p/'qa/independent-determinism-recheck.json') if (p/'qa/independent-determinism-recheck.json').exists() else None
    save(p/'qa/pre-export-gate.json',gate)
    state=read(p/'task.json');state.update(state='running',stage='rendering_d4');save(p/'task.json',state)
    result=RenderBridge(p).render({'id':uuid.uuid4().hex,'mode':'final'});save(p/'qa/final-render.json',result);print('Actual render',result,flush=True)
    if not result['passed']:
        state.update(state='failed',stage='render_failed',error='Actual render/strict determinism check failed');save(p/'task.json',state);raise RuntimeError('Actual full render failed')
    assert gate['source_files']=={str(f.relative_to(p)):sha(f) for f in (p/'src').rglob('*') if f.is_file()}
    assert all(sha(p/'audio'/name)==value for name,value in expected.items())
    technical,page=technical_review(p,'review-final');contact_sheets(p,'review-final',page);layout=review_layout(p)
    print(json.dumps({'technical_passed':technical['passed'],'checks':technical['checks'],'layout_passed':layout['passed'],'layout_samples':layout['coverage']['sampled_frames'],'loudness':technical['loudness']},ensure_ascii=False),flush=True)
    if not technical['passed'] or not layout['passed']:raise RuntimeError('Post-export measured checks failed')
    state.update(state='awaiting_review',stage='independent_final_review',error=None);save(p/'task.json',state)


if __name__=='__main__':main()
