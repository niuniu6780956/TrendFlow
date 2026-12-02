import json
from types import SimpleNamespace

import httpx
import pytest

from trendflow.minimax_voice import MiniMaxProvider, subtitle_timing
from trendflow.voice import VoiceError, VoiceConfigurationError, VoiceBudgetError, VoiceDirection, prepared_voice_matches
from trendflow.service import save


def provider(tmp_path, monkeypatch, *, budget=100, code=0, http_status=200, subtitle_status=200, url='https://filecdn.minimax.chat/test.json'):
    monkeypatch.setattr('trendflow.minimax_voice.minimax_key',lambda:'test-secret')
    calls=[]
    def respond(request):
        calls.append(request)
        if request.method=='GET':
            return httpx.Response(subtitle_status,json=[{'text':'你好。','time_begin':0,'time_end':1000,
                 'timestamped_words':[{'word':'你好。','time_begin':0,'time_end':1000}]}])
        if request.url.path.endswith('/get_voice'):
            return httpx.Response(200,json={'base_resp':{'status_code':0},'system_voice':[{'voice_id':'Chinese (Mandarin)_Warm_Bestie','voice_name':'温暖闺蜜'}]})
        return httpx.Response(http_status,json={'base_resp':{'status_code':code,'status_msg':'test-secret'},
            'data':{'status':2,'audio':b'fixture audio'.hex(),'subtitle_file':url},'extra_info':{'usage_characters':2,'audio_length':1000}})
    p=MiniMaxProvider(tmp_path,'Chinese (Mandarin)_Warm_Bestie','speech-2.8-hd',region='cn',allow_paid=True,
                      character_budget=budget,client=httpx.Client(transport=httpx.MockTransport(respond)))
    return p,calls


def test_minimax_cache_real_timestamps_and_no_secret_forwarding(tmp_path,monkeypatch):
    p,calls=provider(tmp_path,monkeypatch)
    first=p.preview('你好。'); cached=p.preview('你好。')
    assert not first['cache_hit'] and cached['cache_hit']
    assert first['billed_characters']==2 and first['alignment_basis']=='minimax-word'
    assert first['words']==[{'text':'你好。','start':0,'end':1}]
    assert len(calls)==2 and calls[0].url.host=='api.minimax.cn'
    assert json.loads(calls[0].content)['voice_setting']['voice_id']=='Chinese (Mandarin)_Warm_Bestie'
    assert json.loads(calls[0].content)['text']=='你好。'
    assert calls[0].headers['authorization']=='Bearer test-secret'
    assert calls[1].headers.get('authorization','')==''
    for path in tmp_path.rglob('*.json*'): assert 'test-secret' not in path.read_text(encoding='utf-8')
    fresh=p.regenerate_segment(VoiceDirection('你好。'))
    assert fresh['audio']!=first['audio'] and len(calls)==4


def test_minimax_missing_key_or_authorization_does_not_send_request(tmp_path,monkeypatch):
    p,calls=provider(tmp_path,monkeypatch)
    p.allow_paid=False
    with pytest.raises(VoiceConfigurationError,match='explicit'):p.preview('你好。')
    monkeypatch.setattr('trendflow.minimax_voice.minimax_key',lambda:None)
    p.allow_paid=True
    with pytest.raises(VoiceConfigurationError,match='MINIMAX_API_KEY'):p.preview('你好。')
    assert not calls and not p.ledger.exists()


@pytest.mark.parametrize('code,http_status,match',[(1004,200,'authentication'),(1008,200,'balance'),(0,429,'HTTP 429')])
def test_minimax_business_errors_and_reservations(tmp_path,monkeypatch,code,http_status,match):
    p,calls=provider(tmp_path,monkeypatch,budget=3,code=code,http_status=http_status)
    with pytest.raises(VoiceError,match=match) as exc:p.preview('你好。')
    assert 'test-secret' not in str(exc.value)
    with pytest.raises(VoiceBudgetError):p.preview('你好。')
    assert len(calls)==1


@pytest.mark.parametrize('url,status,expected_gets', [('https://evil.invalid/test.json',200,0),('https://filecdn.minimax.chat/test.json',403,2)])
def test_subtitle_failure_preserves_audio_and_never_regenerates(tmp_path,monkeypatch,url,status,expected_gets):
    p,calls=provider(tmp_path,monkeypatch,url=url,subtitle_status=status)
    for _ in range(2):
        with pytest.raises(VoiceError):p.preview('你好。')
    assert len([r for r in calls if r.method=='POST'])==1
    assert len([r for r in calls if r.method=='GET'])==expected_gets
    assert len(list(tmp_path.rglob('audio.mp3')))==1


def test_minimax_catalog_needs_no_synthesis_opt_in(tmp_path,monkeypatch):
    p,calls=provider(tmp_path,monkeypatch);p.allow_paid=False
    assert p.list_voices()[0]['category']=='system_voice'
    assert len(calls)==1 and calls[0].url.path=='/v1/get_voice'
    assert not p.ledger.exists()

def test_official_cn_storage_bucket_allowed_but_other_buckets_rejected(tmp_path,monkeypatch):
    p,calls=provider(tmp_path/'allowed',monkeypatch,url='https://minimax-algeng-chat-tts.oss-cn-wulanchabu.aliyuncs.com/audio/test.title')
    assert p.preview('你好。')['words'] and len(calls)==2
    p,calls=provider(tmp_path/'denied',monkeypatch,url='https://other.oss-cn-wulanchabu.aliyuncs.com/audio/test.title')
    with pytest.raises(VoiceError,match='outside'):p.preview('你好。')
    assert len(calls)==1


def test_subtitle_sentence_fallback_does_not_invent_character_timing():
    words,basis=subtitle_timing([{'text':'你好。','time_begin':100,'time_end':1300,
        'timestamped_words':[{'word':'你好','time_begin':100,'time_end':1200}]}])
    assert basis=='minimax-sentence'
    assert words==[{'text':'你好。','start':.1,'end':1.3}]
    with pytest.raises(VoiceError):subtitle_timing([{'text':'错','time_begin':1000,'time_end':-1}])


def test_minimax_captions_follow_only_provider_sentence_boundaries(tmp_path):
    from trendflow.captions import build_captions
    (tmp_path/'narration').mkdir()
    manifest={'segments':[{'text':'你好。世界！','start':0,'end':3,'alignment_basis':'minimax-sentence',
        'timestamps':[{'text':'你好。','start':.2,'end':1.4},{'text':'世界！','start':1.5,'end':2.9}]}]}
    save(tmp_path/'narration/timeline.json',manifest)
    captions=build_captions(tmp_path)
    assert [c['start'] for c in captions]==[.2,1.5]
    assert [c['end'] for c in captions]==[1.4,2.9]
    assert all('character_start' not in c for c in captions)
    manifest['segments'][0]['text']='另一段文本'
    save(tmp_path/'narration/timeline.json',manifest)
    with pytest.raises(VoiceError,match='differs'):build_captions(tmp_path)


def test_minimax_vault_keeps_separate_credential(monkeypatch):
    import sys
    from trendflow import credentials
    stored={}
    fake=SimpleNamespace(CRED_TYPE_GENERIC=1,CRED_PERSIST_LOCAL_MACHINE=2,CredWrite=lambda value,flags:stored.update(value),
        CredRead=lambda target,kind:{'CredentialBlob':'fixture'.encode('utf-16-le')})
    monkeypatch.setitem(sys.modules,'win32cred',fake);monkeypatch.setattr(credentials.os,'name','nt')
    monkeypatch.delenv('MINIMAX_API_KEY',raising=False)
    credentials.store_minimax_key('fixture')
    assert stored['TargetName']=='TrendFlow/MiniMax/API-Key' and stored['CredentialBlob']=='fixture'
    assert credentials.minimax_key()=='fixture'


def test_minimax_cache_is_not_confused_with_legacy_elevenlabs(tmp_path):
    import hashlib
    (tmp_path/'audio').mkdir();(tmp_path/'narration').mkdir()
    (tmp_path/'audio/narration.wav').write_bytes(b'a');(tmp_path/'narration/direction.json').write_bytes(b'd')
    save(tmp_path/'narration/production-ready.json',{'voice_id':'same','model':'same',
         'audio_sha256':hashlib.sha256(b'a').hexdigest(),'direction_sha256':hashlib.sha256(b'd').hexdigest()})
    assert prepared_voice_matches(tmp_path,'same','same',provider='elevenlabs')
    assert not prepared_voice_matches(tmp_path,'same','same',provider='minimax')
