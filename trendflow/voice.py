"""ElevenLabs official HTTPS provider. Paid synthesis is an explicit opt-in."""
from dataclasses import dataclass,asdict,field
from pathlib import Path
import base64
import hashlib
import json
import os
import re
import subprocess
import uuid
import wave
import math
from array import array
import sys
import httpx
from .service import save
from .credentials import elevenlabs_key
from .config import ROOT

class VoiceError(RuntimeError): pass
class VoiceConfigurationError(VoiceError): pass
class VoiceBudgetError(VoiceError): pass

def prepared_voice_matches(workspace,voice_id,model,*,provider=None):
    p=Path(workspace)
    try:
        manifest=json.loads((p/'narration/production-ready.json').read_text(encoding='utf8'))
        return ((provider is None or manifest.get('provider','elevenlabs')==provider)
                and manifest.get('voice_id')==voice_id and manifest.get('model')==model
                and hashlib.sha256((p/'audio/narration.wav').read_bytes()).hexdigest()==manifest.get('audio_sha256')
                and hashlib.sha256((p/'narration/direction.json').read_bytes()).hexdigest()==manifest.get('direction_sha256'))
    except (OSError,ValueError):return False

@dataclass
class VoiceDirection:
    text: str
    emotion: str = 'calm curiosity'
    pace: float = 1.0
    emphasis: list[str] = field(default_factory=list)
    pause_after_ms: int = 180
    prosody: dict | None = None

class VoiceDirector:
    def prompt(self,topic,duration):
        return f'''Write a concise factually accurate Chinese spoken explanation of this technology topic (data): {json.dumps(topic,ensure_ascii=False)}.
Target video duration {duration} seconds. Use natural oral language, one visual causal story, no invented statistics. You are authorized to write the narration script.
Return JSON only: {{"segments":[{{"text":"spoken words only","emotion":"delivery direction","pace":1.0,"emphasis":["key word"],"pause_after_ms":180}}]}}.
Pace must be 0.7–1.2. Design natural short spoken sentences and punctuation for emphasis and pauses. Directions are metadata, never text to speak. Do not access files or tools.'''

    def parse(self,text):
        match=re.search(r'\{.*\}',text,re.S)
        if not match: raise VoiceError('Voice Director returned no JSON')
        data=json.loads(match.group())
        segments=[]
        for item in data.get('segments',[]):
            segment=VoiceDirection(**item)
            if not segment.text.strip() or not .7<=segment.pace<=1.2 or not 0<=segment.pause_after_ms<=1500:
                raise VoiceError('Invalid narration direction')
            segments.append(segment)
        if not segments: raise VoiceError('Narration contains no segments')
        return segments

class ElevenLabsProvider:
    base_url='https://api.elevenlabs.io/v1'
    def __init__(self,cache,voice_id=None,model='eleven_multilingual_v2',*,allow_paid=False,character_budget=2000,client=None):
        self.cache=Path(cache)
        settings_path=ROOT/'voice-settings.json'
        local=json.loads(settings_path.read_text(encoding='utf-8')) if settings_path.is_file() else {}
        self.voice_id=voice_id or os.getenv('ELEVENLABS_VOICE_ID') or local.get('voice_id')
        self.model=model
        self.allow_paid=allow_paid
        self.budget=character_budget
        self.client=client or httpx.Client(timeout=60,follow_redirects=False)
        self.used=0
        self.cache.mkdir(parents=True,exist_ok=True)
        self.ledger=self.cache/'usage.jsonl'

    def check_configuration(self):
        if not elevenlabs_key(): raise VoiceConfigurationError('Missing ELEVENLABS_API_KEY or secure credential entry; no voice request sent')
        if not self.voice_id: raise VoiceConfigurationError('Missing ELEVENLABS_VOICE_ID')
        if not self.allow_paid: raise VoiceConfigurationError('Paid voice synthesis requires explicit allow_paid_voice=True')
        if not re.fullmatch(r'[A-Za-z0-9_-]+',self.voice_id): raise VoiceConfigurationError('Invalid Voice ID')

    def _request(self,method,path,**kwargs):
        try:
            secret=elevenlabs_key()
            if not secret: raise VoiceConfigurationError('Missing ElevenLabs API Key')
            response=self.client.request(method,self.base_url+path,headers={'xi-api-key':secret},**kwargs)
        except httpx.HTTPError:
            raise VoiceError('ElevenLabs network request failed; synthesis is not retried automatically because it may be billable') from None
        if response.status_code>=300:
            category={401:'authentication',402:'subscription or voice-tier restriction',403:'permission or quota',429:'rate limit or quota'}.get(response.status_code,'provider')
            # Never echo provider bodies or request headers, which may contain secrets.
            raise VoiceError(f'ElevenLabs {category} error (HTTP {response.status_code}); no silent provider fallback')
        return response

    def quota(self):
        if not elevenlabs_key(): raise VoiceConfigurationError('Missing ELEVENLABS_API_KEY')
        data=self._request('GET','/user/subscription').json()
        return {k:data.get(k) for k in ('character_count','character_limit','can_extend_character_limit')}

    def synthesize_segment(self,direction,*,regenerate=False):
        expressive=any(word in direction.emotion.lower() for word in ('excited','energetic','surprise','兴奋','惊喜'))
        payload={'text':direction.text,'model_id':self.model,'voice_settings':{'stability':.35 if expressive else .6,'similarity_boost':.75,'style':.35 if expressive else .1,'speed':direction.pace}}
        key=hashlib.sha256(json.dumps({'voice':self.voice_id,'payload':payload,'format':'mp3_44100_128'},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        target=self.cache/key
        pointer=self.cache/(key+'.json')
        if pointer.exists():
            selected=self.cache/json.loads(pointer.read_text())['directory']
            if not selected.resolve().is_relative_to(self.cache.resolve()): raise VoiceError('Cache path escapes root')
            target=selected
        if target.is_dir() and not regenerate:
            meta=json.loads((target/'metadata.json').read_text(encoding='utf-8'))
            if hashlib.sha256((target/'audio.mp3').read_bytes()).hexdigest()!=meta['sha256']: raise VoiceError('Audio cache checksum mismatch')
            return {**meta,'audio':str(target/'audio.mp3'),'cache_hit':True}
        self.check_configuration()
        # Serialize quota checks, reservations and cache writes across processes.
        lock=self.cache/'.budget-lock'
        try: lock.mkdir()
        except FileExistsError: raise VoiceBudgetError('Voice cache is busy; retry after the active request completes')
        try:
            entries=[json.loads(s) for s in self.ledger.read_text(encoding='utf-8').splitlines()] if self.ledger.exists() else []
            spent=sum(e['characters'] for e in entries if e['state']=='reserved')
            if spent+len(direction.text)>self.budget: raise VoiceBudgetError('Local voice character budget exceeded')
            quota=self.quota()
            if quota['character_limit'] is None or quota['character_count'] is None or len(direction.text)>quota['character_limit']-quota['character_count']:
                raise VoiceBudgetError('Insufficient confirmed ElevenLabs character quota')
            request_id=uuid.uuid4().hex
            with self.ledger.open('a',encoding='utf-8') as f:
                f.write(json.dumps({'state':'reserved','request_id':request_id,'characters':len(direction.text)})+'\n')
            response=self._request('POST',f'/text-to-speech/{self.voice_id}/with-timestamps',params={'output_format':'mp3_44100_128'},json=payload)
            data=response.json()
            audio=base64.b64decode(data.get('audio_base64',''),validate=True)
            alignment=data.get('alignment') or data.get('normalized_alignment')
            if not audio or not alignment: raise VoiceError('ElevenLabs returned no audio or timestamps')
            chars=alignment.get('characters',[])
            starts=alignment.get('character_start_times_seconds',[])
            ends=alignment.get('character_end_times_seconds',[])
            if not chars or not len(chars)==len(starts)==len(ends) or any(not math.isfinite(a) or not math.isfinite(b) or a<0 or b<a for a,b in zip(starts,ends)) or any(a>b for a,b in zip(starts,starts[1:])):
                raise VoiceError('Invalid ElevenLabs character alignment')
            if target.exists(): target=self.cache/(key+'-'+request_id)
            target.mkdir()
            (target/'audio.mp3').write_bytes(audio)
            meta={'provider':'elevenlabs','voice_id':self.voice_id,'model':self.model,'alignment':alignment,
                  'normalized_alignment':data.get('normalized_alignment'),
                  'alignment_basis':'original' if data.get('alignment') else 'normalized',
                  'text':direction.text,'direction':asdict(direction),'sha256':hashlib.sha256(audio).hexdigest(),
                  'request_id':request_id,'provider_request_id':response.headers.get('request-id'),
                  'requested_characters':len(direction.text),'billed_characters':response.headers.get('character-cost')}
            save(target/'metadata.json',meta)
            save(pointer,{'directory':target.name})
            self.used+=len(direction.text)
            return {**meta,'audio':str(target/'audio.mp3'),'cache_hit':False}
        except (ValueError,KeyError,TypeError):
            raise VoiceError('ElevenLabs returned an invalid response; reserved usage retained, no automatic billable retry') from None
        finally:
            lock.rmdir()

    def preview(self,text):
        return self.synthesize_segment(VoiceDirection(text))

    def regenerate_segment(self,direction):
        return self.synthesize_segment(direction,regenerate=True)

class EdgeTTSProvider:
    """Explicit alternative; uses actual WordBoundary events, never fabricated timing."""
    async def synthesize(self,text,output,*,voice='zh-CN-XiaoxiaoNeural',allow_network=False):
        if not allow_network: raise VoiceConfigurationError('Edge-TTS requires explicit selection and network authorization')
        try: import edge_tts
        except ImportError: raise VoiceConfigurationError('Install the optional edge-tts dependency') from None
        boundaries=[]
        try:
            with Path(output).open('wb') as audio:
                async for chunk in edge_tts.Communicate(text,voice).stream():
                    if chunk['type']=='audio': audio.write(chunk['data'])
                    elif chunk['type']=='WordBoundary':
                        boundaries.append({'text':chunk['text'],'start':chunk['offset']/1e7,'end':(chunk['offset']+chunk['duration'])/1e7})
        except Exception: raise VoiceError('Edge-TTS generation failed; no fallback performed') from None
        if not boundaries: raise VoiceError('Edge-TTS returned no actual word timing')
        return {'provider':'edge-tts','audio':str(output),'words':boundaries}

def assemble_narration(segments,results,workspace,ffmpeg):
    """Decode actual audio, build a sample-accurate timeline, preserve each segment."""
    p=Path(workspace)
    if not segments or len(segments)!=len(results): raise VoiceError('Missing voice segments')
    offset=0
    timeline=[]
    level_reference=None
    continuity=[]
    output=p/'audio/narration.wav'
    with wave.open(str(output),'wb') as dest:
        dest.setparams((1,2,48000,0,'NONE','not compressed'))
        for i,(direction,result) in enumerate(zip(segments,results)):
            target=p/f'audio/segment-{i}.wav'
            run=subprocess.run([ffmpeg,'-v','error','-y','-i',result['audio'],'-ar','48000','-ac','1','-c:a','pcm_s16le',str(target)],capture_output=True,timeout=60)
            if run.returncode: raise VoiceError('Generated voice could not be decoded')
            with wave.open(str(target),'rb') as src:
                frames=src.readframes(src.getnframes()); duration=src.getnframes()/48000
            if direction.prosody:
                samples=array('h');samples.frombytes(frames)
                if sys.byteorder!='little':samples.byteswap()
                active=[s for s in samples if abs(s)>327]
                rms=math.sqrt(sum(s*s for s in active)/len(active)) if active else 0
                volume=direction.prosody.get('volume',1)
                if rms<=0:raise VoiceError('Prosody segment contains no measurable speech')
                if level_reference is None:level_reference=rms/volume
                desired=level_reference*volume/rms
                peak=max(abs(s) for s in samples)
                gain=min(10**(6/20),max(10**(-6/20),desired),30000/max(1,peak))
                # Tiny edge fades prevent splice clicks; no speech rate/time changes.
                for n,value in enumerate(samples):
                    fade=min(1,n/240,(len(samples)-1-n)/240)
                    samples[n]=round(value*gain*max(0,fade))
                continuity.append({'segment':i,'gain_db':20*math.log10(gain),'target_volume':volume,
                                   'level_match_limited':abs(20*math.log10(max(desired,1e-9)/gain))>1})
                if sys.byteorder!='little':samples.byteswap()
                frames=samples.tobytes()
                with wave.open(str(target),'wb') as adjusted:
                    adjusted.setparams((1,2,48000,0,'NONE','not compressed'));adjusted.writeframes(frames)
            aligned=[]
            alignment=result.get('alignment')
            if alignment:
                aligned=[{'text':c,'start':offset+a,'end':offset+b} for c,a,b in zip(alignment['characters'],alignment['character_start_times_seconds'],alignment['character_end_times_seconds'])]
            else:
                aligned=[{**w,'start':offset+w['start'],'end':offset+w['end']} for w in result['words']]
            if aligned and aligned[-1]['end']>offset+duration+.1: raise VoiceError('Alignment exceeds decoded audio length')
            dest.writeframes(frames)
            pause=direction.pause_after_ms/1000 if i<len(segments)-1 else 0
            dest.writeframes(b'\0'*round(pause*48000)*2)
            timeline.append({'segment':i,'text':direction.text,'start':offset,'end':offset+duration,'timestamps':aligned,
                             'alignment_basis':result.get('alignment_basis','provider-supplied; may be normalized phonetic text'),
                             'direction':asdict(direction)})
            offset+=duration+pause
    manifest={'duration':offset,'segments':timeline,'audio':'audio/narration.wav','timing_source':'provider alignment + decoded PCM sample count'}
    save(p/'narration/timeline.json',manifest)
    if continuity:save(p/'narration/segment-continuity.json',{'method':'Match active-speech RMS between paragraphs preserving requested volume ratios; gain capped at 6dB, peak protected, 5ms edge fades; no rate stretching','segments':continuity})
    if any(s.prosody for s in segments):
        from .prosody import write_prosody
        write_prosody(p,segments,results,manifest)
    return manifest
