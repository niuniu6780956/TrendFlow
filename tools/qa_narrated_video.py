"""Independent decoded-audio and original-caption checks; no subjective listening claims."""
import argparse,hashlib,json,subprocess,wave,re,math
from pathlib import Path
import numpy as np
import imageio_ffmpeg
from trendflow.service import save

def alignment_matches_script(segment):
    basis=segment.get('alignment_basis')
    if basis not in ('original','minimax-word','minimax-sentence'):return False
    condensed=lambda text:re.sub(r'\s+','',text)
    units=segment.get('timestamps',[])
    return bool(units and condensed(''.join(u['text'] for u in units))==condensed(segment['text'])
                and all(math.isfinite(u['start']) and math.isfinite(u['end']) and segment['start']<=u['start']<=u['end']<=segment['end']+.1 for u in units))

def pcm(ff,path):
    r=subprocess.run([ff,'-v','error','-i',str(path),'-vn','-ac','1','-ar','48000','-f','f32le','-'],capture_output=True,timeout=90)
    if r.returncode:raise RuntimeError('Audio decode failed')
    return np.frombuffer(r.stdout,dtype='<f4').astype(np.float64)

def check_narrated_video(workspace):
    p=Path(workspace).resolve();ff=imageio_ffmpeg.get_ffmpeg_exe()
    timing=json.loads((p/'narration/timeline.json').read_text(encoding='utf8'))
    ready=json.loads((p/'narration/production-ready.json').read_text(encoding='utf8'))
    caps=json.loads((p/'narration/captions.json').read_text(encoding='utf8'))['captions']
    voice=pcm(ff,p/'audio/narration.wav');mixed=pcm(ff,p/'out/final.mp4')
    def condensed(text):return re.sub(r'\s+','',text)
    original=''.join(s['text'] for s in timing['segments'])
    checks={'locked_voice_hash':hashlib.sha256((p/'audio/narration.wav').read_bytes()).hexdigest()==ready['audio_sha256'],
            'actual_voice_duration':abs(len(voice)/48000-timing['duration'])<.01,
            'caption_text_complete':condensed(''.join(c['text'] for c in caps))==condensed(original),
            'caption_order':all(a['end']<=b['start']+.001 for a,b in zip(caps,caps[1:])),
            'caption_bounds':all(0<=c['start']<c['end']<=len(mixed)/48000+.02 for c in caps),
            'provider_alignment_matches_script':all(alignment_matches_script(s) for s in timing['segments'])}
    windows=[]
    for i in range(0,min(len(voice),len(mixed))-9600,9600):
        v=voice[i:i+9600];m=mixed[i:i+9600]
        power=float(np.mean(v*v))
        if power<10**(-38/10):continue
        gain=float(np.dot(v,m)/(np.dot(v,v)+1e-12));speech=gain*v;residual=m-speech
        ratio=10*math.log10((float(np.mean(speech*speech))+1e-12)/(float(np.mean(residual*residual))+1e-12))
        windows.append({'start':i/48000,'estimated_voice_gain':gain,'voice_to_residual_db':ratio})
    loud=subprocess.run([ff,'-hide_banner','-i',str(p/'out/final.mp4'),'-af','loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json','-vn','-f','null','-'],capture_output=True,timeout=90)
    match=re.search(r'\{\s*"input_i".*?\}',loud.stderr.decode(errors='replace'),re.S)
    loudness=json.loads(match.group()) if match else None
    checks['loudness']=bool(loudness and -15.5<=float(loudness['input_i'])<=-12.5)
    checks['true_peak']=bool(loudness and float(loudness['input_tp'])<=-1)
    report={'passed':all(checks.values()),'checks':checks,'speech_duration':len(voice)/48000,'video_audio_duration':len(mixed)/48000,'caption_count':len(caps),
        'loudness':loudness,'median_voice_to_residual_db':float(np.median([w['voice_to_residual_db'] for w in windows])) if windows else None,
        'voice_to_residual_method':'Per 200ms active speech window, fit original narration gain to decoded final mono track; residual includes music, SFX and codec differences. Diagnostic only, not a subjective intelligibility verdict.',
        'speech_windows':windows,'listening_review':'No human listening verdict inferred from these metrics.'}
    save(p/'qa/narration-sync-and-mix.json',report)
    return report


def main():
    parser=argparse.ArgumentParser();parser.add_argument('workspace');args=parser.parse_args()
    report=check_narrated_video(args.workspace)
    print(json.dumps({k:v for k,v in report.items() if k!='speech_windows'},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
