"""One explicitly authorized MiniMax request and measured, provenance-bound timeline."""
import argparse,hashlib,json,time,wave,math,unicodedata
from array import array
from pathlib import Path
import imageio_ffmpeg,jsonschema
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from trendflow.collaboration import CollaborationStore,Scheduler
from trendflow.collaboration.review_stages import state
from trendflow.gateway.config import atomic_json
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.voice import VoiceDirection,assemble_narration


def canonical(text):
    return ''.join(c.casefold() for c in text if unicodedata.category(c)[0] in ('L','N'))


def measure(path):
    with wave.open(str(path),'rb') as src:
        assert src.getsampwidth()==2 and src.getnchannels()==1
        samples=array('h',src.readframes(src.getnframes()));rate=src.getframerate();count=src.getnframes()
    import sys
    if sys.byteorder!='little':samples.byteswap()
    peak=max(abs(n) for n in samples);silences=[];begin=None
    for i,n in enumerate(samples):
        if abs(n)<=100:
            if begin is None:begin=i
        else:
            if begin is not None and i-begin>=round(rate*.12):silences.append({'start':begin/rate,'end':i/rate})
            begin=None
    if begin is not None and count-begin>=round(rate*.12):silences.append({'start':begin/rate,'end':count/rate})
    return {'samples':count,'sample_rate':rate,'channels':1,'duration':count/rate,
        'peak_dbfs':20*math.log10(max(1,peak)/32768),'clipped_samples':sum(abs(n)>=32767 for n in samples),
        'quiet_spans':silences,'quiet_span_basis':'measured PCM abs(sample)<=100 for >=120ms, not inferred linguistic pauses'}


def execute(root,pid):
    root=Path(root);out=root/'reports/collaboration/c11';work=out/'real-voice'
    (work/'audio').mkdir(parents=True,exist_ok=True);(work/'narration').mkdir(exist_ok=True)
    store=CollaborationStore(root/'data/collaboration');s=Scheduler(store,AgentRuntime(AgentRegistry()))
    provider=None;started=time.monotonic()
    try:
        review=state(store,pid)
        if not review['preproduction_content_accepted']:raise ValueError('Preproduction review must pass before paid TTS')
        writer=store.task(pid,'attribution_head_writer');items=[s.artifacts.verify(pid,a) for a in writer['artifact_ids']]
        manuscript=next(a for a,p in items if a['artifact_type']=='script.json')
        narration,path=next((a,p) for a,p in items if a['artifact_type']=='narration.md')
        script=json.loads(next(p for a,p in items if a['artifact_type']=='script.json').read_text(encoding='utf8'))
        text='\n'.join(row['text'] for row in script['segments'])
        assert text==path.read_text(encoding='utf8') and manuscript['version']==3
        original=json.loads((root/'docs/collaboration/c10/tts-preview.json').read_text(encoding='utf8'))
        provider=MiniMaxProvider(work/'cache',allow_paid=True,character_budget=len(text),request_budget=1)
        direction=VoiceDirection(text);payload=provider.payload_for(direction)
        assert manuscript['content_hash']==original['script_sha256']
        assert hashlib.sha256(text.encode()).hexdigest()==original['text_sha256']
        assert hashlib.sha256(provider.voice_id.encode()).hexdigest()==original['voice_id_sha256']
        assert provider.model==original['model']=='speech-2.8-hd' and provider.region==original['region']
        preview={'script_id':manuscript['artifact_id'],'script_sha256':manuscript['content_hash'],
            'narration_sha256':narration['content_hash'],'text_sha256':hashlib.sha256(text.encode()).hexdigest(),
            'voice_id_sha256':original['voice_id_sha256'],'payload_fingerprint':hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            'model':provider.model,'region':provider.region,'max_synthesis_requests':1,'cost':'unknown','automatic_retries':0,
            'preproduction_review':review['scoped_review_reports'],'characters':len(text)}
        atomic_json(out/'tts-permission.local.json',preview)
        with (out/'tts-once.lock').open('x'):pass
        budget=json.loads((out/'budget.local.json').read_text());assert budget['tts']==0
        budget['tts']=1;atomic_json(out/'budget.local.json',budget)
        store.event(pid,'tts_c11_authorized','用户C.11授权当前确认稿、当前音色一次MiniMax合成。',script_sha256=manuscript['content_hash'],payload_fingerprint=preview['payload_fingerprint'],max_calls=1)
        result=provider.synthesize_segment(direction)
        assert not result.get('cache_hit')
        timeline=assemble_narration([direction],[result],work,imageio_ffmpeg.get_ffmpeg_exe())
        measurement=measure(work/'audio/narration.wav')
        assert abs(timeline['duration']-measurement['duration'])<1/measurement['sample_rate']
        words=timeline['segments'][0]['timestamps']
        positive=[{'text':w['text'],'start':w['start'],'end':w['end']} for w in words if w['end']>w['start']]
        aligned=canonical(''.join(w['text'] for w in positive))==canonical(text)
        if not positive or any(w['start']<0 or w['end']>measurement['duration']+.1 for w in positive):raise ValueError('Invalid actual provider boundaries')
        report={'status':'completed' if aligned else 'audio_complete_subtitle_mapping_unverified','new_tts_requests':1,
            'elapsed_seconds':time.monotonic()-started,'usage_characters':result.get('billed_characters'),
            'requested_characters':result.get('requested_characters'),'provider_audio_length_ms':result.get('provider_audio_length_ms'),
            'provider_request_id':result.get('provider_request_id'),'request_id':result.get('request_id'),'cost':'unknown',
            'model':provider.model,'voice_id_sha256':original['voice_id_sha256'],'script_sha256':manuscript['content_hash'],
            'measurement':measurement,'provider_alignment_basis':result.get('alignment_basis'),
            'canonical_subtitle_text_matches':aligned,'normalization':'Unicode letters/numbers, casefold; punctuation/whitespace ignored only for comparison',
            'speech_trimmed':False,'speech_speed_changed':False,'artifacts':[]}
        parents=[manuscript['artifact_id'],narration['artifact_id'],*[r['artifact_id'] for r in review['scoped_review_reports'] if r['stage']=='preproduction_review']]
        audio=s.artifacts.register(pid,work/'audio/narration.wav','audio',slot='c11/actual-narration',creator_role='minimax_tts',parents=parents)
        report['artifacts'].append(audio)
        if aligned:
            value={'duration':measurement['duration'],'segments':positive}
            schema=s.registry.get('editing_director').input_schema['properties']['speech_timeline'];jsonschema.validate(value,schema)
            atomic_json(out/'speech-timeline.local.json',value)
            registered=s.artifacts.register(pid,out/'speech-timeline.local.json','speech_timeline',slot='c11/speech-timeline',creator_role='measured_audio',parents=[audio['artifact_id'],*parents],schema=schema)
            report['artifacts'].append(registered)
        atomic_json(out/'tts-result.local.json',report)
        store.event(pid,'tts_c11_completed','真实音频已测量，字句边界来自供应商，不插值或裁切旁白。',duration=measurement['duration'],subtitle_text_matches=aligned)
        print(report['status'],'duration',measurement['duration'],'billed characters',result.get('billed_characters'))
        return report
    except Exception as error:
        # Preserve original cache/audio, including subtitle-fetch failures. Never synthesize again.
        atomic_json(out/'tts-error.local.json',{'status':'failed','type':type(error).__name__,
            'reason':str(error) if type(error).__module__.startswith('trendflow') else 'Local verification or environment failure; inspect local evidence',
            'elapsed_seconds':time.monotonic()-started,'cost':'unknown','automatic_retries':0})
        raise
    finally:
        if provider:provider.client.close()
        store.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true');args=parser.parse_args()
    if not args.execute:parser.error('Explicit --execute and a user-authorized production are required')
    from trendflow.config import ROOT
    execute(ROOT,'39f058e1af684dc993da664c228b3684')
