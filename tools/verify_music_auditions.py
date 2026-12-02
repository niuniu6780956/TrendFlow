"""Measured QA; never infer naturalness or musical preference from metrics."""
import json,math,subprocess,wave
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.music.engine import sha,read
from trendflow.render_bridge import host_runtime

BASE=ROOT/'output/TrendFlow-Music-V0.5.1'

def main():
    ff=host_runtime()['ffmpeg'];probe=ROOT/'.tools/music-runtime/bin/ffprobe.exe';results=[];voices=[];images=[]
    for case in ('A','B','C'):
        p=BASE/case;video=BASE/f'{case}-AutoFA-15s.mp4'
        cmd=[ff,'-v','info','-i',str(video),'-vf','blackdetect=d=0.05:pix_th=0.02','-f','null','-'];r=subprocess.run(cmd,capture_output=True,timeout=120)
        (p/'qa/full-decode.log').write_bytes(r.stderr)
        data=json.loads(subprocess.check_output([str(probe),'-v','error','-show_streams','-show_format','-of','json',str(video)]))
        v=next(s for s in data['streams'] if s['codec_type']=='video');a=next(s for s in data['streams'] if s['codec_type']=='audio')
        audio=subprocess.check_output([ff,'-v','error','-i',str(p/'audio/final.wav'),'-ac','1','-ar','48000','-f','f32le','-']);mix=np.frombuffer(audio,dtype='<f4')
        voice=subprocess.check_output([ff,'-v','error','-i',str(p/'audio/voice.wav'),'-ac','1','-ar','48000','-f','s16le','-']);voices.append(voice)
        original=subprocess.check_output([ff,'-v','error','-i',str(ROOT/'output/TrendFlow-AutoFA-V0.5/audio/narration.wav'),'-t',str(read(p/'narration/excerpt-source.json')['excerpt_end']),'-ac','1','-ar','48000','-f','s16le','-'])
        boundary=len(original);voice_reused=voice[:boundary]==original and not any(voice[boundary:])
        measured=subprocess.run([ff,'-hide_banner','-i',str(video),'-af','loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json','-f','null','-'],capture_output=True,timeout=60)
        text=measured.stderr.decode(errors='replace');loud=json.JSONDecoder().raw_decode(text[text.rfind('{'):])[0]
        # Rendered semantic accents are on the same explicit times as actual
        # SFX, with sample-level onset diagnostics rather than invented offsets.
        fx=np.frombuffer(subprocess.check_output([ff,'-v','error','-i',str(p/'audio/sfx.wav'),'-ac','1','-ar','48000','-f','f32le','-']),dtype='<f4')
        alignment=[]
        for e in read(p/'src/music-timeline.json')['semantic_events']:
            center=round(e['start']*48000);lo=max(0,center-4800);hi=min(len(fx),center+9600);region=np.abs(fx[lo:hi]);maximum=float(region.max())
            found=np.flatnonzero(region>max(.0001,maximum*.03));at=(lo+int(found[0]))/48000 if len(found) else None
            alignment.append({'anchor':e['anchor'],'provider_anchor_seconds':e['start'],'scheduled_sfx':e['sfx_time'],'measured_sfx_onset':at,
                'onset_error_seconds':at-e['start'] if at is not None else None,'nearest_detected_music_beat':e['nearest_detected_beat'],'beat_error_seconds':e['beat_error_seconds'],
                'basis':'SFX threshold onset in real decoded audio; musical beats are estimated, speech anchors never warped'})
        checks={'full_decode':r.returncode==0,'1080p':(v['width'],v['height'])==(1920,1080),'30fps':v['r_frame_rate']=='30/1','450frames':int(v.get('nb_frames',0))==450,
            '15s_video':abs(float(v['duration'])-15)<.04,'audio_track':a['codec_type']=='audio','no_sustained_black':'black_start:' not in r.stderr.decode(errors='replace'),
            'original_voice_exact_pcm':voice_reused,'mix_duration':abs(len(mix)/48000-15)<.001,'measured_loudness':-15.5<=float(loud['input_i'])<=-12.5,'true_peak':float(loud['input_tp'])<=-1,
            'cue_onsets_within_one_video_frame':all(e['onset_error_seconds'] is not None and abs(e['onset_error_seconds'])<=1/30 for e in alignment)}
        report={'case':case,'checks':checks,'passed':all(checks.values()),'loudness':loud,'timing_alignment':alignment,
            'tail_last_sample_amplitude':float(mix[-1]),'tail_last100ms_rms_db':10*math.log10(float(np.mean(mix[-4800:]**2))+1e-12),
            'speech_listening':'Not assessed; same original audio reused. Musical taste, mix intelligibility and perceived timing require user audition.'}
        save(p/'qa/technical-report.json',report);results.append(report)
        poster=p/'qa/decoded-10s.png';subprocess.run([ff,'-y','-v','error','-ss','10.0','-i',str(video),'-frames:v','1',str(poster)],check=True,capture_output=True);images.append(poster)
    same=all(voice==voices[0] for voice in voices)
    report={'passed':all(r['passed'] for r in results) and same,'voice_pcm_identical_across_ABC':same,'cases':results,'paid_calls_this_upgrade':0,'tts_calls_this_upgrade':0,'human_preference':'pending'}
    save(BASE/'technical-report.json',report)
    canvas=Image.new('RGB',(1280,800),'#191c22');draw=ImageDraw.Draw(canvas);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
    for i,path in enumerate(images):
        x=(i%2)*640;y=(i//2)*400;canvas.paste(Image.open(path).convert('RGB').resize((640,360)),(x,y+40));draw.text((x+8,y+6),('A 原生合成','B Tone.js','C 现有授权音乐＋音效')[i],font=font,fill='white')
    canvas.save(BASE/'comparison-contact.jpg',quality=94)
    print(json.dumps({'passed':report['passed'],'same_voice_pcm':same,'cases':[{ 'case':r['case'],'failed':[k for k,v in r['checks'].items() if not v],'loudness':r['loudness']['input_i']} for r in results]},ensure_ascii=False))
if __name__=='__main__':main()
