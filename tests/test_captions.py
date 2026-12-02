import pytest
from trendflow.service import save
from trendflow.captions import build_captions,srt_time
from trendflow.voice import VoiceError

def test_captions_use_actual_provider_boundaries(tmp_path):
    (tmp_path/'narration').mkdir()
    text='GPU 能并行，也要搬数据。'
    stamps=[{'text':c,'start':i*.17+.2,'end':i*.17+.31} for i,c in enumerate(text)]
    save(tmp_path/'narration/timeline.json',{'segments':[{'text':text,'timestamps':stamps,'alignment_basis':'original'}]})
    captions=build_captions(tmp_path)
    assert [c['text'] for c in captions]==['GPU 能并行，','也要搬数据。']
    assert captions[1]['start']==stamps[8]['start']
    assert captions[1]['end']==stamps[-1]['end']
    assert srt_time(61.234)=='00:01:01,234'

def test_phonetic_alignment_is_not_faked_as_hanzi(tmp_path):
    (tmp_path/'narration').mkdir()
    save(tmp_path/'narration/timeline.json',{'segments':[{'text':'光','timestamps':[{'text':'guang','start':0,'end':1}],'alignment_basis':'normalized'}]})
    with pytest.raises(VoiceError):build_captions(tmp_path)
