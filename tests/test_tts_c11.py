import math,wave
from array import array
import pytest
from test_revision_cycle_c7 import revision
from tools.tts_c11 import canonical,measure,execute


def test_pcm_measurement_is_sample_based(tmp_path):
    file=tmp_path/'synthetic.wav';rate=48000
    samples=array('h',[0]*(rate//2)+[int(8000*math.sin(2*math.pi*440*n/rate)) for n in range(rate//2)])
    import sys
    if sys.byteorder!='little':samples.byteswap()
    with wave.open(str(file),'wb') as audio:
        audio.setparams((1,2,rate,0,'NONE','not compressed'));audio.writeframes(samples.tobytes())
    result=measure(file)
    assert result['samples']==48000 and result['duration']==1
    assert result['clipped_samples']==0 and -13<result['peak_dbfs']<-12
    assert result['quiet_spans'][0]['start']==0 and .5<=result['quiet_spans'][0]['end']<.501


def test_transcript_comparison_does_not_rewrite_source():
    text='据IET资料，Ada在1843年翻译。'
    assert canonical(text)==canonical('据 iet 资料 Ada 在 1843 年翻译')
    assert canonical(text)!=canonical('据IET资料，Ada在1844年翻译。')
    assert '1843' in text


def test_unpassed_review_blocks_before_provider_or_paid_reservation(revision,tmp_path,monkeypatch):
    s,pid,_,_=revision
    monkeypatch.setattr('tools.tts_c11.CollaborationStore',lambda path:s.store)
    monkeypatch.setattr('tools.tts_c11.AgentRegistry',lambda:s.registry)
    def forbidden(*args,**kwargs):raise AssertionError('Provider must not be created')
    monkeypatch.setattr('tools.tts_c11.MiniMaxProvider',forbidden)
    with pytest.raises(ValueError,match='Preproduction review'):
        execute(tmp_path,pid)
    assert not (tmp_path/'reports/collaboration/c11/tts-once.lock').exists()
    assert not list(tmp_path.rglob('usage.jsonl'))
