"""Measured AAC overshoot repair: preserve artwork/voice source, remux audio."""
import subprocess,shutil
from pathlib import Path
from trendflow.config import ROOT
from trendflow.music.engine import read,sha,SkillAudioEngine
from trendflow.render_bridge import host_runtime
from trendflow.service import save

def main():
    base=ROOT/'output/TrendFlow-Music-V0.5.1';p=base/'A';ff=host_runtime()['ffmpeg'];original=p/'audio/pre-codec-headroom.wav'
    if not original.exists():shutil.copy2(p/'audio/final.wav',original)
    subprocess.run([ff,'-v','error','-y','-i',str(original),'-af','volume=-1.4dB,afade=t=out:st=14.75:d=0.25','-ar','48000','-ac','2',str(p/'audio/final.wav')],check=True,capture_output=True)
    mix=read(p/'audio/mix.json');mix['postmaster']={'reason':'Actual MP4 AAC true peak measured-0.19dBTP despite original WAV-1.5dBTP; repair required','source_sha256':sha(original),'gain_db':-1.4,'tail_fade_seconds':.25,'voice_source_unchanged':True};mix['audioSha256']=sha(p/'audio/final.wav');save(p/'audio/mix.json',mix)
    target=p/'out/codec-headroom.mp4'
    subprocess.run([ff,'-v','error','-y','-i',str(p/'out/final.mp4'),'-i',str(p/'audio/final.wav'),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k','-t','15','-movflags','+faststart',str(target)],check=True,capture_output=True)
    target.replace(p/'out/final.mp4');shutil.copy2(p/'out/final.mp4',base/'A-AutoFA-15s.mp4')
    results=read(base/'audition-results.json')
    for item in results:
        if item['case']=='A':item['video_sha256']=sha(p/'out/final.mp4');item['codec_headroom_repair']=mix['postmaster']
    save(base/'audition-results.json',results)
    SkillAudioEngine().run(p,'narration',['check',str(p),'--duration','15','--audio',str(p/'audio/final.wav')])
    print('A actual AAC peak repair completed; all visual frames stream-copied, locked voice input reused')
if __name__=='__main__':main()
