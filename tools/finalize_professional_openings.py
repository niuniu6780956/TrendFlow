"""Finalize measured D1 sound accents, canonical references and delivery copies.

No model/network/TTS calls. Existing new visuals remain bit-for-bit video packets.
"""
import json,shutil,subprocess
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.music.openings import BASE,opening_sfx,normalize_shot_references
from trendflow.music.service import MusicService
from trendflow.music.library import AssetLibrary
from trendflow.production.reviewer import technical_review,contact_sheets
from trendflow.render_bridge import host_runtime


def main():
    delivery=read(BASE/'delivered-openings.json');assert len(delivery['outputs'])==2,'Both actual new renders required'
    for row in delivery['outputs']:
        p=Path(row['workspace']);variant=row['variant'];plan=read(p/'narration/music-plan.json')
        if variant=='D1' and plan['sfx']!=opening_sfx(variant):
            old=p/'out/repair-history/professional-music-v1';old.mkdir(parents=True,exist_ok=True)
            for rel in ('out/final.mp4','narration/music-plan.json','narration/music-timeline.json','audio/music.wav','audio/sfx.wav','audio/final.wav'):
                dst=old/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p/rel,dst)
            shutil.copy2(p/'narration/music-timeline.json',p/'narration/music-timeline-at-visual-design.json')
            plan.update(sfx=opening_sfx(variant),narrative_music_dip={'start':10.02,'end':10.24,'gain_db':-14});save(p/'narration/music-plan.json',plan)
            clock={**read(p/'narration/timeline.json'),'duration':15,'semantic_events':[{'anchor':'蓝线超过了黄线','start':6.357},{'anchor':'它还是选了黄线','start':10.240}]}
            music=MusicService();music.build(p,plan,15,clock,music.candidates(target_platform='douyin'))
            temporary=p/'out/remix.mp4';ff=host_runtime()['ffmpeg']
            result=subprocess.run([ff,'-y','-v','error','-i',str(old/'out/final.mp4'),'-i',str(p/'audio/final.wav'),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-t','15','-movflags','+faststart',str(temporary)],capture_output=True,check=True)
            temporary.replace(p/'out/final.mp4')
            # Packet hashes prove this polish changed sound, not the new D1 picture.
            def video_hash(file):
                return subprocess.run([ff,'-v','error','-i',str(file),'-map','0:v:0','-c','copy','-f','hash','-hash','sha256','-'],capture_output=True,check=True).stdout.decode().strip()
            before=video_hash(old/'out/final.mp4');after=video_hash(p/'out/final.mp4');assert before==after
            save(p/'qa/audio-polish.json',{'at':now(),'reason':'Add sparse native transition/impact accents and a brief BGM attenuation at the existing semantic reveal; no generated BGM','old_version':str(old),'old_video_packet_hash':before,'new_video_packet_hash':after,'tts_calls':0})
        speech=read(p/'narration/timeline.json')['segments'];caps=read(p/'narration/captions.json')['captions']
        shots=normalize_shot_references(read(p/'storyboard/shots.json'),caps,speech);save(p/'storyboard/shots.json',shots)
        timeline=read(p/'src/timeline.json');timeline['shots']=shots['shots'];save(p/'src/timeline.json',timeline)
        unified=read(p/'narration/music-timeline.json');unified['shots']=shots['shots'];unified['visual_events_document']='src/timeline.json';unified['sfx_score']=plan['sfx'];unified['narrative_music_dip']=plan.get('narrative_music_dip');save(p/'narration/music-timeline.json',unified)
        report,page=technical_review(p,'review-delivery');contact_sheets(p,'review-delivery',page);assert report['passed'],str(report['checks'])
        state=read(p/'task.json');sessions=[]
        for line in (p/'logs/events.jsonl').read_text(encoding='utf-8').splitlines():
            event=json.loads(line)['event']
            if event.get('session_id') and event['session_id'] not in sessions:sessions.append(event['session_id'])
        state.update(state='completed',stage='delivered_pending_user_review',session_id=sessions[-1],session_history=sessions,completed_at=now());save(p/'task.json',state)
        target=Path(row['video']).parent
        for folder in ('audio','src','narration','qa','storyboard','requirements','music'):shutil.copytree(p/folder,target/folder,dirs_exist_ok=True)
        shutil.copy2(p/'out/final.mp4',row['video']);shutil.copy2(p/'out/final.mp4',BASE/(variant+'-AutoFA-15s.mp4'))
        row.update(video_sha256=sha(p/'out/final.mp4'),technical_report=str(target/'qa/review-delivery/technical-review.json'))
        library=AssetLibrary()
        try:library.record_use(plan['asset_id'],row['task_id'],variant,plan['clip']['start'],plan['clip']['end'],row['video_sha256'])
        finally:library.close()
        print(variant,'passed',len(report['checks']),row['video_sha256'],flush=True)
    save(BASE/'delivered-openings.json',delivery);save(BASE/'openings-status.json',{'status':'delivered_pending_user_review',**delivery})


if __name__=='__main__':main()
