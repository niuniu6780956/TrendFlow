"""One-off documentary opening. Trusted host media preparation, no synthesis."""
import json,hashlib,shutil,subprocess,wave
from pathlib import Path
import numpy as np
from trendflow.config import ROOT
from trendflow.render_bridge import host_runtime
from trendflow.resource_gate import HeavyWorkGate

BASE=Path('D:/TrendFlow-Productions/Buffett-001');P=BASE/'chapters/00-opening'
CUT=5.777777777777779;GAP=6.;LEAD=1/3;DURATION=40.

def save(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(args):
 result=subprocess.run([host_runtime()['ffmpeg'],'-hide_banner','-y',*map(str,args)],capture_output=True,timeout=180)
 with (P/'logs/audio-preparation.log').open('ab') as f:f.write(result.stderr)
 if result.returncode:raise RuntimeError(result.stderr.decode(errors='replace')[-1800:])

def main():
 for d in ['audio','assets/fonts','tools','requirements','qa','logs','out','storyboard','narration']:(P/d).mkdir(parents=True,exist_ok=True)
 for n in ['NotoSansSC.ttf','Archivo.ttf']:
  src=ROOT/'workspaces/53bc633e34ff4561afd43f1110c51ebe/assets/fonts'/n
  if not (P/'assets/fonts'/n).exists():shutil.copy2(src,P/'assets/fonts'/n)
 for n in ['OFL.txt']:
  for src in (ROOT/'trendflow-v02/fonts').glob(n):shutil.copy2(src,P/'assets/fonts'/src.name)
 shutil.copy2(ROOT/'trendflow/render.mjs',P/'tools/render.mjs')
 runtime=host_runtime();save(P/'requirements/runtime.json',runtime);save(P/'requirements/review-runtime.json',runtime)
 save(P/'requirements/request.json',dict(width=1920,height=1080,fps=30,duration=DURATION))
 source=BASE/'assets/video/medal-freedom-20110215.mp4'
 clips=[('award',1514.8,6.),('legacy',1520.8,10.)]
 for name,start,duration in clips:
  dest=P/'assets'/f'{name}.mp4'
  if not dest.exists():run(['-ss',start,'-i',source,'-t',duration,'-map','0:v:0','-an','-vf','fps=30,setsar=1','-c:v','libx264','-preset','fast','-crf','16','-g','1','-pix_fmt','yuv420p','-movflags','+faststart',dest])
  save(P/'requirements'/f'{name}-source.json',{'original_file':str(source),'sha256':sha(source),'historical_date':'2011-02-15','source_in':start,'source_out':start+duration,'native_resolution':[640,360],'clip_sha256':sha(dest),'final_in':LEAD+CUT if name=='award' else 23.35,'final_out':LEAD+CUT+GAP if name=='award' else 33.35,'rights_evidence':'../../rights/ceremony-public-domain.html'})
 if not (P/'assets/portrait.jpg').exists():run(['-ss',20,'-i',BASE/'assets/video/buffett-profile-20110216.mp4','-frames:v','1','-vf','crop=430:360:210:0','-q:v','2',P/'assets/portrait.jpg'])
 save(P/'requirements/portrait-source.json',{'source_url':'https://obamawhitehouse.archives.gov/photos-and-video/video/2011/02/16/2010-presidential-medal-freedom-recipient-warren-buffett','original_video_sha256':sha(BASE/'assets/video/buffett-profile-20110216.mp4'),'source_time':20,'use':'single portrait still only; not an invented moving performance','federal_author':'USA White House','independent_file_rights_page':'https://commons.wikimedia.org/wiki/File:Warren_Buffett_in_2010.jpg','rights_basis':'PD-USGov, Public Domain Mark identified for the White House portrait from this same source; official source downloaded directly; no assumption that unrelated third-party interviews are licensed','published_date':'2011-02-16','recording_date':None,'portrait_sha256':sha(P/'assets/portrait.jpg')})
 original=P/'narration/original-timeline.json'
 if not original.exists():shutil.copy2(P/'narration/timeline.json',original);shutil.copy2(P/'narration/captions.json',P/'narration/original-captions.json');shutil.copy2(P/'narration/prosody.json',P/'narration/original-prosody.json')
 timing=json.loads(original.read_text(encoding='utf-8'));caps=json.loads((P/'narration/original-captions.json').read_text(encoding='utf-8'))
 for row in caps['captions']:
  offset=LEAD+(GAP if row['start']>=CUT-1e-7 else 0)
  row.update(start=row['start']+offset,end=row['end']+offset)
 save(P/'narration/captions.json',caps)
 def stamp(t):
  ms=round(t*1000);return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'
 (P/'narration/captions.srt').write_text('\n\n'.join(f"{i+1}\n{stamp(r['start'])} --> {stamp(r['end'])}\n{r['text']}" for i,r in enumerate(caps['captions']))+'\n',encoding='utf-8')
 units=timing['segments'][0]['timestamps'];new=[]
 for word in units:
  offset=LEAD+(GAP if word['start']>=CUT-1e-7 else 0);new.append({**word,'start':word['start']+offset,'end':word['end']+offset})
 save(P/'narration/timeline.json',{'duration':40.,'actual_synthesis_duration':timing['duration'],'timestamps':new,'edit_map':[{'source':[0,CUT],'target':[LEAD,LEAD+CUT]},{'source':[CUT,timing['duration']],'target':[LEAD+CUT+GAP,LEAD+GAP+timing['duration']]}],'no_time_stretch':True,'original_provider_timeline':'original-timeline.json','original_sound_interval':[LEAD+CUT,LEAD+CUT+GAP]})
 save(P/'narration/prosody.json',{'source_plan':'original-prosody.json','original_script':(P/'script.txt').read_text(encoding='utf-8'),'actual_voice_timeline':'timeline.json','caption_file':'captions.json','actual_audio_file':'../audio/narration-timeline.wav','edit_kind':'pause Chinese narration for six seconds of actual historical applause; no new speech or altered rate'})
 rate=48000
 with wave.open(str(P/'audio/narration.wav'),'rb') as f:
  assert f.getframerate()==rate and f.getnchannels()==1 and f.getsampwidth()==2
  samples=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2')
 def wav(name,a):
  with wave.open(str(P/'audio'/name),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes(a.astype('<i2').tobytes())
 voice=np.zeros(round(40*rate),dtype=np.int16);k=round(CUT*rate);a=round(LEAD*rate);b=round((LEAD+GAP)*rate)+k
 voice[a:a+k]=samples[:k];voice[b:b+len(samples)-k]=samples[k:];wav('narration-timeline.wav',voice)
 run(['-ss',1514.8,'-t',6,'-i',source,'-t',40,'-map','0:a:0','-af',f'aresample=48000,afade=t=in:d=0.08,afade=t=out:st=5.65:d=0.35,adelay={round((LEAD+CUT)*1000)}|{round((LEAD+CUT)*1000)},apad,atrim=duration=40','-c:a','pcm_s16le',P/'audio/original-sound.wav'])
 music=ROOT/'media-library/music/8e85cdb216ab7bb7fe51a846c873ad1b.mp3'
 run(['-ss',39.358,'-i',music,'-t',40,'-af','aresample=48000,afade=t=in:d=1.0,afade=t=out:st=37.5:d=2.5,volume=.18','-c:a','pcm_s16le',P/'audio/music-selected.wav'])
 run(['-i',P/'audio/music-selected.wav','-i',P/'audio/narration-timeline.wav','-filter_complex','[0:a][1:a]sidechaincompress=threshold=0.025:ratio=6:attack=20:release=350:makeup=1[m]','-map','[m]','-c:a','pcm_s16le',P/'audio/music.wav'])
 rng=np.random.default_rng(154);fx=np.zeros(40*rate,dtype=np.float32)
 events=[(12.111,.32,'paper'),(19.04,.5,'low impact'),(34.528,.62,'rewind'),(36.455,.08,'date tick'),(36.943,.08,'date tick'),(37.419,.08,'date tick')]
 for start,dur,kind in events:
  t=np.arange(round(dur*rate))/rate;noise=rng.normal(0,1,len(t));noise=np.convolve(noise,np.ones(19)/19,mode='same')
  env=np.sin(np.pi*np.arange(len(t))/len(t))**2
  sig=(.045*noise+.035*np.sin(2*np.pi*(75*t+40*t*t)))*env
  st=round(start*rate);fx[st:st+len(sig)]+=sig
 wav('sfx.wav',np.clip(fx*32767,-32768,32767));save(P/'audio/sfx-events.json',{'origin':'original deterministic procedural effects only, not BGM','seed':154,'events':[{'time':t,'duration':d,'purpose':k} for t,d,k in events]})
 inputs=['-i',P/'audio/narration-timeline.wav','-i',P/'audio/music.wav','-i',P/'audio/original-sound.wav','-i',P/'audio/sfx.wav']
 basefilter='[0:a]volume=1.8[v];[2:a]volume=.85[a];[v][1:a][a][3:a]amix=inputs=4:duration=longest:normalize=0,atrim=duration=40'
 rr=subprocess.run([runtime['ffmpeg'],'-hide_banner',*map(str,inputs),'-filter_complex',basefilter+',loudnorm=I=-14:TP=-1.2:LRA=11:print_format=json','-f','null','-'],capture_output=True,timeout=60)
 text=rr.stderr.decode(errors='replace');measurement=json.loads(text[text.rindex('{'):text.rindex('}')+1]);save(P/'qa/mix-first-pass.json',measurement)
 norm=f"loudnorm=I=-14:TP=-1.2:LRA=11:measured_I={measurement['input_i']}:measured_TP={measurement['input_tp']}:measured_LRA={measurement['input_lra']}:measured_thresh={measurement['input_thresh']}:offset={measurement['target_offset']}:linear=true"
 run([*inputs,'-filter_complex',basefilter+','+norm,'-ar',48000,'-c:a','pcm_s16le',P/'audio/final.wav'])
 # Actual first export measured -15.82 LUFS. Correct this production's local
 # master, keeping the documented loudness/peak criteria and cached voice.
 run(['-i',P/'audio/final.wav','-af','volume=1.8dB,alimiter=limit=0.841395:level=false:attack=5:release=80:latency=true','-ar',48000,'-c:a','pcm_s16le',P/'audio/mastered-v2.wav'])
 shutil.copy2(P/'audio/mastered-v2.wav',P/'audio/final.wav')
 save(P/'audio/mix.json',{'duration':40,'voice_offset':LEAD,'voice_pause_inserted_at_provider_time':CUT,'voice_pause_seconds':6,'time_stretch':False,'bgm':{'name':'Fright Night','author':'Michael Ramir C.','source_url':'https://mixkit.co/free-stock-music/mood/mysterious/','license_url':'https://mixkit.co/license/modal/musicFree/','source_sha256':sha(music),'in':39.358,'out':79.358,'library_receipt':str(ROOT/'media-library/music/8e85cdb216ab7bb7fe51a846c873ad1b.json'),'selection':'existing professional external suspense cue; human suitability review pending','new_purchase':False},'ducking':'sidechain narration threshold .025 ratio6 attack20 release350','original_sound':'2011 award ceremony applause, no claimed Buffett quotation','mix_target_lufs':-14,'peak_ceiling_db':-1.2})
 save(P/'requirements/visual-inputs.json',{'four_actual_images_viewed_in_current_codex_session':True,'references':[{'path':str(f),'sha256':sha(f)} for f in sorted((BASE/'creative/references').glob('user-reference-*.png'))],'execution':'current Codex desktop authoring; no new App Server or paid model API call','sandbox_policy_changed':False})
 print(json.dumps({'opening':str(P),'duration':40,'voice_unchanged':sha(P/'audio/narration.wav'),'clips':[x[0] for x in clips],'new_paid_calls':0}))

if __name__=='__main__':
 with HeavyWorkGate('documentary-audio'):main()
