"""Repair measured D2 subtitle box overflow and mix level, with no model/TTS."""
import json,re,shutil,subprocess,uuid
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.music.openings import BASE,normalize_shot_references
from trendflow.music.library import AssetLibrary
from trendflow.render_bridge import RenderBridge,host_runtime
from trendflow.production.reviewer import technical_review,contact_sheets


def main():
    p=ROOT/'workspaces/bd2d326a8c9d49b491452bb99606daaf';old=p/'out/repair-history/pre-quality-fix';old.mkdir(parents=True,exist_ok=True)
    for rel in ('out/final.mp4','audio/final.wav','src/index.html'):
        dst=old/rel;dst.parent.mkdir(parents=True,exist_ok=True)
        if not dst.exists():shutil.copy2(p/rel,dst)
    html=(p/'src/index.html').read_text(encoding='utf-8')
    marker='/* measured subtitle box repair */'
    if marker not in html:
        html=html.replace('</style>',marker+'#caption{display:flex;justify-content:center;align-items:center;min-height:2.6em;line-height:1.3}#caption span{display:block;line-height:1.3}</style>');(p/'src/index.html').write_text(html,encoding='utf-8')
    ff=host_runtime()['ffmpeg'];tmp=p/'audio/final-normalized.wav'
    result=subprocess.run([ff,'-y','-hide_banner','-i',str(old/'audio/final.wav'),'-af','loudnorm=I=-14:TP=-2:LRA=7:print_format=json','-ar','48000','-c:a','pcm_s16le',str(tmp)],capture_output=True,check=True)
    (p/'logs/d2-level-correction.log').write_bytes(result.stderr);tmp.replace(p/'audio/final.wav')
    ready=read(p/'narration/music-ready.json')
    for item in ready['files']:
        if item['path']=='audio/final.wav':item['sha256']=sha(p/'audio/final.wav')
    ready['post_mix_quality_correction']={'reason':'Measured AAC mix -15.52 LUFS below acceptance range','filter':'loudnorm=I=-14:TP=-2:LRA=7','raw_voice_changed':False,'original_mix_sha256':sha(old/'audio/final.wav')};save(p/'narration/music-ready.json',ready)
    # out/versions is an existing strict-sandbox file placeholder; leave it alone.
    result=RenderBridge(p).render({'id':uuid.uuid4().hex,'mode':'final'});save(p/'qa/quality-repair-render.json',result)
    if not result['passed']:raise RuntimeError(result)
    save(p/'storyboard/shots.json',normalize_shot_references(read(p/'storyboard/shots.json'),read(p/'narration/captions.json')['captions'],read(p/'narration/timeline.json')['segments']))
    report,page=technical_review(p,'review-repaired');contact_sheets(p,'review-repaired',page)
    save(p/'qa/quality-repair.json',{'repaired_at':now(),'problems':['Real subtitle DOM scroll overflow despite in-frame text','AAC mix loudness below -15.5 LUFS','Prior worker could encode but archival returned FileExistsError; fresh trusted bridge uses render-history without changing protected versions placeholder'],
        'repairs':['Flex subtitle container with explicit line height','Normalize prepared mix with -2dBTP ceiling, preserve raw MiniMax voice','Re-render through existing allowlisted host bridge'],
        'before_review':'qa/review-final/technical-review.json','after_review':'qa/review-repaired/technical-review.json','passed':report['passed'],'tts_calls':0})
    assert report['passed'],report['checks']
    target=BASE/('D2-'+p.name);target.mkdir(exist_ok=True)
    for folder in ('audio','src','narration','qa','storyboard','requirements'):shutil.copytree(p/folder,target/folder,dirs_exist_ok=True)
    video=target/'D2-AutoFA-15s.mp4';shutil.copy2(p/'out/final.mp4',video)
    library=AssetLibrary();plan=read(p/'narration/music-plan.json')
    try:
        save(target/'license-proof.json',library.get(plan['asset_id']));library.record_use(plan['asset_id'],p.name,'D2',plan['clip']['start'],plan['clip']['end'],sha(video))
    finally:library.close()
    save(target/'model-calls.json',read(p/'logs/opening-model-calls.json'))
    outputs=read(BASE/'delivered-openings.json')['outputs'];outputs=[r for r in outputs if r['variant']!='D2']
    outputs.append({'variant':'D2','task_id':p.name,'workspace':str(p),'video':str(video),'video_sha256':sha(video),'clip':plan['clip'],'professional_external_music':True,'technical_passed':True,'new_tts_calls':0,'human_review_required':True})
    save(BASE/'delivered-openings.json',{'outputs':outputs});save(BASE/'openings-status.json',{'status':'delivered_pending_user_review','outputs':outputs})
    print('D2 repaired',len(report['checks']),'checks passed',flush=True)


if __name__=='__main__':main()
