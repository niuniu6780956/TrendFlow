"""Measured documentary QA, including the explicitly interrupted voice track."""
import json,re,subprocess,hashlib,wave
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from trendflow.validation import validate_video
from trendflow.production.reviewer import caption_checks
from trendflow.render_bridge import host_runtime

P=Path('D:/TrendFlow-Productions/Buffett-001/chapters/00-opening')
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 ff=host_runtime()['ffmpeg'];spec=load(P/'requirements/request.json');basic=validate_video(P,spec,ff)
 rr=subprocess.run([ff,'-hide_banner','-i',str(P/'out/final.mp4'),'-af','loudnorm=I=-14:TP=-1.2:LRA=11:print_format=json','-vn','-f','null','-'],capture_output=True,timeout=120)
 txt=rr.stderr.decode(errors='replace');(P/'logs/loudness.log').write_text(txt,encoding='utf-8');m=re.search(r'\{\s*"input_i".*?\}',txt,re.S);loud=json.loads(m[0]) if m else None
 rr=subprocess.run([ff,'-v','error','-i',str(P/'out/final.mp4'),'-map','0:v:0','-vf','scale=160:90','-pix_fmt','gray','-f','rawvideo','pipe:1'],capture_output=True,timeout=120)
 frames=np.frombuffer(rr.stdout,dtype=np.uint8).reshape(-1,90,160);black=np.flatnonzero(frames.mean(axis=(1,2))<.3).tolist()
 page=load(P/'qa/opening-preview/page-review.json');caps=load(P/'narration/captions.json')['captions'];caption_failures=caption_checks(page,caps,1920,1080)
 script=(P/'script.txt').read_text(encoding='utf-8');timing=load(P/'narration/timeline.json');source=load(P/'narration/original-timeline.json')
 def pcm(name):
  with wave.open(str(P/'audio'/name),'rb') as f:return np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').copy(),f.getframerate()
 original,rate=pcm('narration.wav');edited,_=pcm('narration-timeline.wav');k=round(5.777777777777779*rate);lead=round(rate/3);gap=6*rate;b=lead+k+gap
 exact=np.array_equal(original[:k],edited[lead:lead+k]) and np.array_equal(original[k:],edited[b:b+len(original)-k])
 voice_end=max(x['end'] for x in timing['timestamps']);layout=load(P/'qa/layout-review.json');det=load(P/'qa/determinism.json')
 checks={**basic['checks'],'all_1200_frames_decoded':rr.returncode==0 and len(frames)==1200,'no_full_black_frames':not black,'measured_loudness':bool(loud and -15.5<=float(loud['input_i'])<=-12.5),'true_peak':bool(loud and float(loud['input_tp'])<=-1),'all_caption_geometry_and_text':not caption_failures,'caption_text_exact':''.join(c['text'] for c in caps)==script,'no_director_markup_in_subtitles':all('<#' not in c['text'] for c in caps),'caption_order_and_bounds':all(0<=c['start']<c['end']<=40 for c in caps) and all(a['end']<=b['start']+.001 for a,b in zip(caps,caps[1:])),'voice_pcm_preserved_without_rate_change':exact,'chinese_voice_silent_during_original_sound':bool(np.max(np.abs(edited[lead+k:b].astype(float)))==0),'all_spoken_provider_units_retained':''.join(x['text'] for x in timing['timestamps'])==''.join(x['text'] for x in source['segments'][0]['timestamps']),'speech_ends_before_video':voice_end<40,'actual_layout_1200_frames':layout['passed'] and layout['coverage']['sampled_frames']==1200,'strict_renderer_determinism':det['passed'],'unchanged_validated_renderer':sha(P/'tools/render.mjs')=='c928f4b44a9913643bf2999a80df07b484e4e28e19c39ea9a015c83245df1f94'}
 out=P/'qa/final-decoded';out.mkdir(exist_ok=True)
 # Review the actual encoded video, never substitute source-page captures.
 times=[.3,1.5,8,13.6,16.1,18.2,21.5,24.2,27,32.5,38.5];rows=[]
 for i,t in enumerate(times):
  dest=out/f'frame-{i:02d}.png';r=subprocess.run([ff,'-v','error','-ss',str(round(t*30)/30),'-i',str(P/'out/final.mp4'),'-frames:v','1',str(dest),'-y'],capture_output=True,timeout=20)
  if r.returncode:raise RuntimeError('Encoded-frame extraction failed')
  rows.append({'time':round(t*30)/30,'path':str(dest.relative_to(P)),'origin':'decoded_final_mp4','size':list(Image.open(dest).size)})
 sheet=Image.new('RGB',(1920,1540),'#191B1C');draw=ImageDraw.Draw(sheet)
 for i,row in enumerate(rows):
  x=i%3*640;y=i//3*385;sheet.paste(Image.open(P/row['path']).convert('RGB').resize((640,360)),(x,y+24));draw.text((x+8,y+5),f"{row['time']:.2f}s",fill='white')
 sheet.save(out/'contact-sheet.jpg',quality=96)
 (out/'frames.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 report={'passed':all(checks.values()),'checks':checks,'duration':40,'size':[1920,1080],'fps':30,'actual_decoded_frames':len(frames),'loudness':loud,'caption_failures':caption_failures,'black_frame_indices':black,'voice_last_provider_boundary':voice_end,'voice_audio_original_duration':source['duration'],'real_video_intervals':[[6.111111,12.111111],[25.357369,30.9]],'real_video_seconds':6+30.9-25.357369,'real_video_fraction':(6+30.9-25.357369)/40,'video_sha256':sha(P/'out/final.mp4'),'source_page_vs_encoded':'Geometry uses Playwright source DOM; independent final review uses decoded MP4 frames. Not OCR of all frames.','manual_review_required':['Chinese voice listening/pronunciation and music suitability','Full continuous playback, cuts and motion quality','Archival softness at1080p and overall aesthetic acceptance','Final factual/editorial and platform-rights approval'],'no_retention_rate_claim':True}
 (P/'qa/technical-review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False),flush=True)
 if not report['passed']:raise SystemExit(1)

if __name__=='__main__':main()
