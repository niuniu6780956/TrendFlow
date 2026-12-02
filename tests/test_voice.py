import base64
import json
from pathlib import Path
import httpx
import pytest
from trendflow.voice import ElevenLabsProvider,VoiceDirection,VoiceDirector,VoiceConfigurationError,VoiceBudgetError,VoiceError

def provider(tmp_path,monkeypatch,*,budget=100,status=200,alignment=None):
    monkeypatch.setenv('ELEVENLABS_API_KEY','unit-test-secret')
    calls=[]
    def respond(request):
        calls.append(request)
        if request.url.path.endswith('/user/subscription'):
            return httpx.Response(200,json={'character_count':10,'character_limit':1000})
        if status!=200: return httpx.Response(status,json={'detail':'unit-test-secret'})
        return httpx.Response(200,json={'audio_base64':base64.b64encode(b'test fixture audio').decode(),
            'alignment':alignment or {'characters':['光'],'character_start_times_seconds':[0.0],'character_end_times_seconds':[.5]}})
    client=httpx.Client(transport=httpx.MockTransport(respond))
    return ElevenLabsProvider(tmp_path,'testvoice',allow_paid=True,character_budget=budget,client=client),calls

def test_missing_key_never_calls_network(tmp_path,monkeypatch):
    monkeypatch.delenv('ELEVENLABS_API_KEY',raising=False)
    monkeypatch.setattr('trendflow.voice.elevenlabs_key',lambda:None)
    p=ElevenLabsProvider(tmp_path,'voice',allow_paid=True)
    with pytest.raises(VoiceConfigurationError,match='Missing ELEVENLABS_API_KEY'): p.preview('光')
    assert not p.ledger.exists()

def test_explicit_spend_opt_in(tmp_path,monkeypatch):
    p,calls=provider(tmp_path,monkeypatch)
    p.allow_paid=False
    with pytest.raises(VoiceConfigurationError,match='explicit'): p.preview('光')
    assert not calls

def test_cache_and_regeneration(tmp_path,monkeypatch):
    p,calls=provider(tmp_path,monkeypatch)
    first=p.preview('光')
    cached=p.preview('光')
    assert not first['cache_hit'] and cached['cache_hit']
    assert len(calls)==2
    fresh=p.regenerate_segment(VoiceDirection('光'))
    assert fresh['audio']!=first['audio']
    assert p.preview('光')['audio']==fresh['audio']
    assert len(calls)==4
    assert all(r.url.host=='api.elevenlabs.io' for r in calls)
    assert 'unit-test-secret' not in (tmp_path/'usage.jsonl').read_text()

def test_local_budget_and_failed_reservation(tmp_path,monkeypatch):
    p,calls=provider(tmp_path,monkeypatch,budget=1,status=429)
    with pytest.raises(VoiceError,match='HTTP 429') as exc: p.preview('光')
    assert 'unit-test-secret' not in str(exc.value)
    with pytest.raises(VoiceBudgetError): p.preview('光')
    assert len(calls)==2 # GET quota + one POST; never blindly repeat a billable failure

def test_invalid_timing_is_not_success(tmp_path,monkeypatch):
    p,_=provider(tmp_path,monkeypatch,alignment={'characters':['光'],'character_start_times_seconds':[1.0],'character_end_times_seconds':[.5]})
    with pytest.raises(VoiceError,match='alignment'): p.preview('光')

def test_director_metadata_separate_from_spoken_text():
    segments=VoiceDirector().parse('```json\n'+json.dumps({'segments':[{'text':'电子被激发后，会发生什么？','emotion':'curiosity','pace':.95,'emphasis':['激发'],'pause_after_ms':250}]},ensure_ascii=False)+'\n```')
    assert segments[0].text=='电子被激发后，会发生什么？'
    assert segments[0].emphasis==['激发']
    with pytest.raises(VoiceError): VoiceDirector().parse('{"segments":[]}')

def test_prepared_audio_is_bound_to_selected_voice_and_model(tmp_path):
    import hashlib
    from trendflow.voice import prepared_voice_matches
    from trendflow.service import save
    (tmp_path/'audio').mkdir();(tmp_path/'narration').mkdir()
    (tmp_path/'audio/narration.wav').write_bytes(b'audio')
    (tmp_path/'narration/direction.json').write_bytes(b'direction')
    manifest={'voice_id':'sarah','model':'v2','audio_sha256':hashlib.sha256(b'audio').hexdigest(),'direction_sha256':hashlib.sha256(b'direction').hexdigest()}
    save(tmp_path/'narration/production-ready.json',manifest)
    assert prepared_voice_matches(tmp_path,'sarah','v2')
    assert not prepared_voice_matches(tmp_path,'lily','v2')
    assert not prepared_voice_matches(tmp_path,'sarah','other')
    (tmp_path/'audio/narration.wav').write_bytes(b'changed')
    assert not prepared_voice_matches(tmp_path,'sarah','v2')

def test_measured_audio_offsets_and_explicit_pauses(tmp_path):
    import wave
    import imageio_ffmpeg
    from trendflow.voice import assemble_narration
    (tmp_path/'audio').mkdir();(tmp_path/'narration').mkdir()
    results=[]
    for i,duration in enumerate((.2,.3)):
        path=tmp_path/f'voice-{i}.wav'
        with wave.open(str(path),'wb') as w:
            w.setparams((1,2,48000,0,'NONE','not compressed'))
            w.writeframes(b'\x01\x00'*round(duration*48000))
        results.append({'audio':str(path),'alignment':{'characters':['a'],'character_start_times_seconds':[0.0],'character_end_times_seconds':[duration]}})
    timeline=assemble_narration([VoiceDirection('a',pause_after_ms=100),VoiceDirection('b')],results,tmp_path,imageio_ffmpeg.get_ffmpeg_exe())
    assert timeline['duration']==pytest.approx(.6)
    assert timeline['segments'][1]['start']==pytest.approx(.3)
    assert timeline['segments'][1]['timestamps'][0]['end']==pytest.approx(.6)
    assert (tmp_path/'audio/narration.wav').is_file()
