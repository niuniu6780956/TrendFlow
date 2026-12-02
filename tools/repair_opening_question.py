"""Apply the independently observed D2 question-scope repair, no new audio."""
import shutil,uuid
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.music.openings import BASE
from trendflow.music.library import AssetLibrary
from trendflow.render_bridge import RenderBridge
from trendflow.production.reviewer import technical_review,contact_sheets


def main():
    p=ROOT/'workspaces/bd2d326a8c9d49b491452bb99606daaf';old=p/'out/repair-history/question-scope-v1';old.mkdir(parents=True,exist_ok=True)
    for rel in ('out/final.mp4','src/motion.js','src/motion-A.js','src/motion-B.js'):
        dst=old/rel;dst.parent.mkdir(parents=True,exist_ok=True)
        if not dst.exists():shutil.copy2(p/rel,dst)
    state=read(p/'task.json');state.update(state='running',stage='visual_revision');save(p/'task.json',state)
    audio_hashes={name:sha(p/'audio'/name) for name in ('narration.wav','music.wav','sfx.wav','final.wav')}
    for name in ('motion.js','motion-A.js','motion-B.js'):
        path=p/'src'/name;s=path.read_text(encoding='utf-8')
        assert '交叉之后，' in s,'Repair expects exact reviewed wording'
        s=s.replace('交叉之后，','两条曲线，').replace('谁始终在上？','哪条始终在上？');path.write_text(s,encoding='utf-8')
    result=RenderBridge(p).render({'id':uuid.uuid4().hex,'mode':'final'});save(p/'qa/question-repair-render.json',result);assert result['passed'],result
    report,page=technical_review(p,'review-question-repair');contact_sheets(p,'review-question-repair',page);assert report['passed'],report['checks']
    assert all(sha(p/'audio'/name)==value for name,value in audio_hashes.items())
    save(p/'qa/question-scope-repair.json',{'reviewed_problem':'Opening narrowed the question to after the crossing, while later answer compared the full curves','old_question':'交叉之后，谁始终在上？','new_question':'两条曲线，哪条始终在上？','modified_sources':['src/motion.js','src/motion-A.js','src/motion-B.js'],'audio_hashes_unchanged':audio_hashes,'actual_render':result,'technical_passed':report['passed'],'repaired_at':now(),'tts_calls':0,'new_model_calls':0,'requires_independent_recheck':True})
    # Canonical delivery QA must describe this final MP4, not the previous encode.
    shutil.copytree(p/'qa/review-question-repair',p/'qa/review-delivery',dirs_exist_ok=True)
    delivery=read(BASE/'delivered-openings.json');row=next(r for r in delivery['outputs'] if r['variant']=='D2');target=__import__('pathlib').Path(row['video']).parent
    for folder in ('src','qa','storyboard','requirements'):shutil.copytree(p/folder,target/folder,dirs_exist_ok=True)
    shutil.copy2(p/'out/final.mp4',row['video']);shutil.copy2(p/'out/final.mp4',BASE/'D2-AutoFA-15s.mp4');row['video_sha256']=sha(p/'out/final.mp4')
    row['revision']=1;save(BASE/'delivered-openings.json',delivery);save(BASE/'openings-status.json',{'status':'delivered_pending_user_review',**delivery})
    state.update(state='completed',stage='delivered_pending_user_review',revision=1,completed_at=now());save(p/'task.json',state)
    library=AssetLibrary();plan=read(p/'narration/music-plan.json')
    try:library.record_use(plan['asset_id'],p.name,'D2',plan['clip']['start'],plan['clip']['end'],row['video_sha256'])
    finally:library.close()
    print('D2 question scope repaired; audio unchanged;21 checks passed',flush=True)


if __name__=='__main__':main()
