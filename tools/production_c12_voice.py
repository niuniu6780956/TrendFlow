"""C.12 only: one original-voice MiniMax synthesis, measured PCM and provider timing."""
import hashlib,json,time,math
from pathlib import Path
import imageio_ffmpeg
from tools.production_c12 import Production,OUT,load
from tools.tts_c11 import measure
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.voice import VoiceDirection,assemble_narration
from trendflow.captions import build_captions
from trendflow.gateway.config import atomic_json


def execute():
    p=Production();provider=None;w=OUT/'voice';started=time.monotonic()
    try:
        if not p.preproduction_passed():raise ValueError('Preproduction content gate closed')
        a,script=p.current_formal('head_writer','script.json');n,narr=p.current_formal('head_writer','narration.md')
        text='\n'.join(x['text'] for x in script['segments']);assert text.strip()==narr.strip()
        w.mkdir(exist_ok=True);provider=MiniMaxProvider(w/'cache',allow_paid=True,character_budget=len(text),request_budget=1)
        assert provider.model=='speech-2.8-hd'
        direction=VoiceDirection(text,pace=1.0,pause_after_ms=0)
        payload=provider.payload_for(direction)
        permission={'max_synthesis_requests':1,'cost':'unknown','model':provider.model,'region':provider.region,
            'voice_id_sha256':hashlib.sha256(provider.voice_id.encode()).hexdigest(),'script_sha256':a['content_hash'],
            'narration_sha256':n['content_hash'],'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
            'payload_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            'pace':1.0,'automatic_retries':0,'authorization':'new C.12 one synthesis; unrelated C.11 grant untouched'}
        atomic_json(w/'preview.local.json',permission)
        with (w/'once.lock').open('x'):pass
        result=provider.synthesize_segment(direction);assert not result.get('cache_hit')
        for name in ('audio','narration'):(w/name).mkdir(exist_ok=True)
        timing=assemble_narration([direction],[result],w,imageio_ffmpeg.get_ffmpeg_exe())
        measured=measure(w/'audio/narration.wav')
        assert abs(timing['duration']-measured['duration'])<1/48000
        atomic_json(w/'narration/direction.json',{'text':text,'pace':1.0})
        atomic_json(w/'narration/production-ready.json',{'provider':'minimax','model':provider.model,
            'voice_id_sha256':permission['voice_id_sha256'],'audio_sha256':hashlib.sha256((w/'audio/narration.wav').read_bytes()).hexdigest(),
            'direction_sha256':hashlib.sha256((w/'narration/direction.json').read_bytes()).hexdigest(),'actual_duration':timing['duration']})
        build_captions(w)
        units=timing['segments'][0]['timestamps'];value={'duration':timing['duration'],'segments':[{'text':x['text'],'start':x['start'],'end':x['end']} for x in units if x['end']>x['start']]}
        atomic_json(w/'speech-timeline.local.json',value)
        ids=[]
        for path,kind in [(w/'audio/narration.wav','audio'),(w/'speech-timeline.local.json','speech_timeline'),(w/'narration/captions.json','captions')]:
            ids.append(p.register(path,kind,'voice/'+kind,[a['artifact_id'],n['artifact_id']],'minimax_tts'))
        receipt={'status':'completed','synthesis_requests':1,'cost':'unknown','duration':measured['duration'],'measurement':measured,
            'usage_characters':result.get('billed_characters'),'requested_characters':result.get('requested_characters'),
            'alignment_basis':result.get('alignment_basis'),'elapsed':time.monotonic()-started,'registered':ids,
            'speech_speed_changed':False,'speech_trimmed':False,'target_duration_feasible':measured['duration']<=10.5,
            'requested_preview_duration':max(9.5,min(10.5,math.ceil((measured['duration']+1.6)*30)/30))}
        atomic_json(w/'receipt.local.json',receipt);print(json.dumps(receipt,ensure_ascii=False),flush=True)
    except Exception as e:
        atomic_json(w/'error.local.json',{'status':'failed','type':type(e).__name__,'reason':str(e) if type(e).__module__.startswith('trendflow') else 'Local verification failed; retained evidence',
            'cost':'unknown','elapsed':time.monotonic()-started,'automatic_retries':0})
        raise
    finally:
        if provider:provider.client.close()
        p.store.close()

if __name__=='__main__':execute()
