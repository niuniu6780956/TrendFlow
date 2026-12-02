import json
import math
import wave
from dataclasses import asdict

import httpx
import imageio_ffmpeg
import pytest

from trendflow.prosody import ProsodyPlanner,compile_controls,clean_subtitle_units,estimate_billable_characters
from trendflow.voice import VoiceDirection,VoiceError,VoiceBudgetError,assemble_narration
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.captions import build_captions


def fixture_plan():
    texts=['GPU 为什么适合训练？想象一张大表格，许多计算可以一起展开。','但如果数据搬运太慢，再多单元也只能等待。']
    segments=[]
    for index,text in enumerate(texts):
        segments.append({'text':text,'roles':['question','example'] if index==0 else ['contrast'],'intent':'平稳解释，转折后稍收束，导演说明不能朗读',
            'emphasis':['大表格'] if index==0 else ['数据搬运'],'emphasis_strategy':'全段适度减速，在语义转折处短停顿，不使用逐字重音',
            'pronunciation':['GPU/G P U'] if index==0 else [],
            'animation_events':[{'anchor':'大表格' if index==0 else '数据搬运','kind':'expand' if index==0 else 'contrast','intent':'跟随解释'}],'sfx_events':[],
            'B':{'speed':1,'pitch':0,'volume':1,'emotion':'calm','pauses':[{'offset':20,'seconds':.1}] if index==0 else [],'pause_after_ms':120},
            'C':{'speed':1.04 if index==0 else .96,'pitch':1 if index==0 else -1,'volume':1.02 if index==0 else .98,'emotion':None,'pauses':[{'offset':20,'seconds':.2}] if index==0 else [],'pause_after_ms':250}})
    return {'segments':segments},''.join(texts)


def test_plan_preserves_original_and_supports_three_profiles_without_spoken_directions(tmp_path):
    data,script=fixture_plan();planner=ProsodyPlanner();plan=planner.parse(json.dumps(data,ensure_ascii=False),script)
    provider=MiniMaxProvider(tmp_path,'male-qn-jingying','speech-2.8-hd')
    try:
        baseline=provider.payload_for(planner.directions(plan,'A')[0]);controlled=provider.payload_for(planner.directions(plan,'B')[0])
        narrative=provider.payload_for(planner.directions(plan,'C')[0])
        assert baseline['text']==data['segments'][0]['text'] and 'emotion' not in baseline['voice_setting']
        assert '<#0.10#>' in controlled['text'] and '<#0.20#>' in narrative['text']
        assert controlled['voice_setting']['emotion']=='calm'
        assert narrative['voice_setting']['pitch']==1
        assert controlled['pronunciation_dict']['tone']==['GPU/G P U']
        assert '导演' not in json.dumps(controlled,ensure_ascii=False) and 'emphasis' not in controlled
    finally:provider.client.close()


@pytest.mark.parametrize('change', ['script','unsupported','term_split','edge','jump','bool'])
def test_invalid_plan_or_control_is_rejected(change):
    data,script=fixture_plan()
    if change=='script':data['segments'][0]['text']='篡改稿件'
    elif change=='unsupported':data['segments'][0]['B']['stress_strength']=2
    elif change=='term_split':data['segments'][0]['B']['pauses']=[{'offset':1,'seconds':.1}]
    elif change=='edge':data['segments'][0]['B']['pauses']=[{'offset':0,'seconds':.1}]
    elif change=='jump':data['segments'][0]['B']['speed']=1.1;data['segments'][1]['B']['speed']=.9
    else:data['segments'][0]['B']['speed']=True
    with pytest.raises(VoiceError):ProsodyPlanner().parse(json.dumps(data,ensure_ascii=False),script)


def test_no_invented_stress_and_model_specific_emotion():
    with pytest.raises(VoiceError,match='Unsupported'):compile_controls(VoiceDirection('正常文本',prosody={'word_stress':1}),'speech-2.8-hd')
    with pytest.raises(VoiceError,match='supported'):compile_controls(VoiceDirection('正常文本',prosody={'emotion':'whisper'}),'speech-2.8-hd')
    assert compile_controls(VoiceDirection('正常文本',prosody={'emotion':'whisper'}),'speech-2.6-hd')[1]['emotion']=='whisper'


def test_pause_tokens_are_removed_even_when_split_across_provider_units():
    units=[{'text':c,'start':i/10,'end':(i+1)/10} for i,c in enumerate('你<#0.12#>好。')]
    clean=clean_subtitle_units(units)
    assert ''.join(u['text'] for u in clean)=='你好。'
    assert clean[0]['start']==0 and clean[1]['start']==.9
    assert estimate_billable_characters('中文 AI。')==8

def test_pronunciation_pieces_use_source_span_to_preserve_real_word_timing():
    from trendflow.minimax_voice import subtitle_timing
    words,basis=subtitle_timing([{'text':'GPU快','timestamped_words':[
        {'word':'GPU','word_begin':0,'word_end':3,'pronounce_word':'G','time_begin':0,'time_end':100},
        {'word':'GPU','word_begin':0,'word_end':3,'pronounce_word':'P','time_begin':100,'time_end':200},
        {'word':'GPU','word_begin':0,'word_end':3,'pronounce_word':'U','time_begin':200,'time_end':300},
        {'word':'快','word_begin':3,'word_end':4,'time_begin':300,'time_end':500}], 'time_begin':0,'time_end':500}])
    assert basis=='minimax-word' and words==[{'text':'GPU','start':0,'end':.3},{'text':'快','start':.3,'end':.5}]


def test_measured_prosody_timeline_and_subtitles_do_not_leak_markup(tmp_path):
    data,script=fixture_plan();planner=ProsodyPlanner();plan=planner.parse(json.dumps(data,ensure_ascii=False),script)
    directions=planner.directions(plan,'B');results=[]
    (tmp_path/'audio').mkdir();(tmp_path/'narration').mkdir()
    for index,direction in enumerate(directions):
        file=tmp_path/f'voice-{index}.wav'
        with wave.open(str(file),'wb') as stream:
            stream.setparams((1,2,48000,0,'NONE','not compressed'))
            stream.writeframes((1000*(index+1)).to_bytes(2,'little',signed=True)*9600)
        results.append({'provider':'minimax','voice_id':'same-voice','model':'speech-2.8-hd','audio':str(file),
            'alignment_basis':'minimax-sentence','words':[{'text':direction.text,'start':0,'end':.2}]})
    timing=assemble_narration(directions,results,tmp_path,imageio_ffmpeg.get_ffmpeg_exe())
    caps=build_captions(tmp_path);prosody=json.loads((tmp_path/'narration/prosody.json').read_text(encoding='utf-8'))
    assert timing['segments'][1]['start']==pytest.approx(.32)
    assert prosody['segments'][1]['audio_start']==pytest.approx(.32)
    assert prosody['segments'][0]['subtitles']==[caps[0]]
    assert prosody['segments'][1]['suggested_animation_events'][0]['start']==pytest.approx(.32)
    assert '<#' in prosody['segments'][0]['synthesis_text']
    assert '<#' not in (tmp_path/'narration/captions.srt').read_text(encoding='utf-8')
    continuity=json.loads((tmp_path/'narration/segment-continuity.json').read_text(encoding='utf-8'))
    assert continuity['segments'][1]['gain_db']==pytest.approx(-6,abs=.03)


def test_explicit_budget_authorization_is_bound_to_exact_plan(tmp_path):
    from tools.prosody_audition import approved_budget,sha
    from trendflow.service import save
    (tmp_path/'requirements').mkdir();budget=tmp_path/'requirements/audition-budget.json';save(budget,{'max':6})
    with pytest.raises(VoiceBudgetError,match='explicitly'):approved_budget(tmp_path)
    save(tmp_path/'requirements/budget-authorization.json',{'approved':True,'budget_sha256':sha(budget)})
    assert approved_budget(tmp_path)=={'max':6}
    save(budget,{'max':9})
    with pytest.raises(VoiceBudgetError,match='match'):approved_budget(tmp_path)


def test_provider_stops_unresolved_billable_retries_and_enforces_cost_budget(tmp_path,monkeypatch):
    monkeypatch.setattr('trendflow.minimax_voice.minimax_key',lambda:'test-key');calls=[]
    def respond(request):calls.append(request);return httpx.Response(429,json={})
    provider=MiniMaxProvider(tmp_path,'voice','speech-2.8-hd',allow_paid=True,character_budget=100,billed_character_budget=2,request_budget=1,
        client=httpx.Client(transport=httpx.MockTransport(respond)))
    with pytest.raises(VoiceBudgetError,match='billable'):provider.preview('两个')
    assert not calls
    with pytest.raises(VoiceError,match='HTTP 429'):provider.preview('字')
    with pytest.raises(VoiceBudgetError):provider.preview('字')
    assert len(calls)==1


def test_provider_pending_payload_never_resubmits_even_with_remaining_budget(tmp_path,monkeypatch):
    monkeypatch.setattr('trendflow.minimax_voice.minimax_key',lambda:'test-key');calls=[]
    def respond(request):calls.append(request);raise httpx.ReadTimeout('fixture')
    provider=MiniMaxProvider(tmp_path,'voice','speech-2.8-hd',allow_paid=True,character_budget=100,client=httpx.Client(transport=httpx.MockTransport(respond)))
    with pytest.raises(VoiceError):provider.preview('字')
    with pytest.raises(VoiceBudgetError,match='unresolved'):provider.preview('字')
    assert len(calls)==1
