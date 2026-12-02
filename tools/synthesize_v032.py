"""Authorized bounded production synthesis; reuses cached audio on subsequent runs."""
import json,hashlib,shutil
from dataclasses import asdict
from trendflow.config import ROOT
from trendflow.service import VideoService,save,now
from trendflow.voice import VoiceDirector,ElevenLabsProvider,assemble_narration
import imageio_ffmpeg

def main():
    tid=json.loads((ROOT/'logs/v032-current.json').read_text())['task_id']
    service=VideoService();p=service.workspace(tid)
    direction=p/'narration/direction.json'
    segments=VoiceDirector().parse(json.dumps({'segments':json.loads(direction.read_text(encoding='utf8'))},ensure_ascii=False))
    total=sum(len(s.text) for s in segments)
    if total>200:raise RuntimeError('This approved production draft exceeds the 200-character conservative request budget')
    provider=ElevenLabsProvider(ROOT/'.voice-cache'/tid,allow_paid=True,character_budget=400)
    approval={'authorized':True,'recorded_at':now(),'scope':'User delegated voice spending with instruction to conserve and explicitly selected Lily Xu. One fixed draft per selected voice; no automatic retry. Cumulative local cap 400 permits the already-in-flight Sarah draft plus the requested Lily draft.',
              'script_sha256':hashlib.sha256(''.join(s.text for s in segments).encode()).hexdigest(),'maximum_submitted_characters_per_request':200,'maximum_cumulative_submitted_characters':400,'automatic_retry':False}
    save(p/'requirements/voice-authorization.json',approval)
    try:
        before=provider.quota();results=[]
        for i,segment in enumerate(segments):
            result=provider.synthesize_segment(segment)
            results.append(result)
            shutil.copy2(result['audio'],p/f'audio/elevenlabs-{i}.mp3')
            save(p/f'narration/provider-{i}.json',{k:v for k,v in result.items() if k!='audio'})
        timing=assemble_narration(segments,results,p,imageio_ffmpeg.get_ffmpeg_exe())
        after=provider.quota()
        usage={'provider':'elevenlabs','voice_id':provider.voice_id,'model':provider.model,'submitted_characters':sum(r['requested_characters'] for r in results if not r['cache_hit']),
               'provider_reported_character_cost':[r.get('billed_characters') for r in results],
               'quota_before':before,'quota_after':after,'cache_hits':sum(r['cache_hit'] for r in results),'synthesis_requests':sum(not r['cache_hit'] for r in results),'monetary_cost':None}
        save(p/'narration/voice-usage.json',usage)
        ready={'voice_id':provider.voice_id,'model':provider.model,'audio_sha256':hashlib.sha256((p/'audio/narration.wav').read_bytes()).hexdigest(),
               'direction_sha256':hashlib.sha256(direction.read_bytes()).hexdigest(),'actual_duration':timing['duration']}
        save(p/'narration/production-ready.json',ready)
        cfg=json.loads((p/'settings.json').read_text(encoding='utf8'));cfg.update(allow_paid_voice=True,voice_character_budget=400)
        save(p/'settings.json',cfg)
        print(json.dumps({'task_id':tid,'actual_duration':timing['duration'],'voice_usage':usage,
            'alignment_basis':[r.get('alignment_basis') for r in results],
            'aligned_text':[''.join(r['alignment']['characters']) for r in results],
            'audio_path':str(p/'audio/narration.wav')},ensure_ascii=False,indent=2))
    finally:provider.client.close()

if __name__=='__main__':main()
