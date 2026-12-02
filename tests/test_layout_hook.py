import asyncio,json
from pathlib import Path
import pytest
from trendflow.layout import analyze_layout,area,intersect,review_layout
from trendflow.hook import HookReviewer,completed_speech
from trendflow.creative import CreativeDirector,HookDirector
from trendflow.captions import semantic_captions
from trendflow.service import save
from trendflow.music.engine import sha


def region(identifier,role,x,y,w,h,**other):
    return {'id':identifier,'role':role,'bounds':{'left':x,'top':y,'right':x+w,'bottom':y+h},**other}


def frames(*regions):return [{'time':n/30,'regions':list(regions)} for n in range(90)]


def test_answer_card_on_chart_fails_even_inside_screen():
    chart=region('plot','chart',100,250,900,500)
    card=region('answer','annotation',800,400,500,200,text='黄线',font_size=50,obstacle=True)
    report=analyze_layout(frames(chart,card))
    assert not report['passed'] and any(i['code']=='critical_graphic_overlap' for i in report['issues'])


def test_separate_graphic_and_text_columns_pass():
    report=analyze_layout(frames(region('plot','chart',100,250,900,500),region('body','body-text',1150,300,600,100,text='真实判断',font_size=48)))
    assert report['passed']


def test_design_overlap_needs_exact_pair_and_nonempty_reason():
    chart=region('plot','chart',100,200,700,500)
    text=region('annotation','annotation',200,300,200,50,text='曲线标签',font_size=32,allow_overlap=['plot'])
    assert not analyze_layout(frames(chart,text))['passed']
    text['overlap_reason']='A deliberate label in empty chart margin, independently reviewed'
    report=analyze_layout(frames(chart,text));assert report['passed'] and report['declared_design_overlaps']


def test_real_polygon_intersection_avoids_axis_aligned_false_positive():
    first=[[0,0],[2,0],[2,2],[0,2]];second=[[2,1],[3,1],[3,3],[2,3]]
    assert area(intersect(first,second))==pytest.approx(0)
    assert area(intersect(first,[[1,1],[3,1],[3,3],[1,3]]))==pytest.approx(1)


def test_moving_overlap_and_anisotropic_type_are_detected():
    plot=region('plot','critical-graphic',500,300,200,200)
    rows=[]
    for n in range(90):rows.append({'time':n/30,'regions':[plot,region('moving','body-text',n*10,350,100,60,text='说明',font_size=46,text_transform={'scale_ratio':1.5})]})
    report=analyze_layout(rows)
    assert {'critical_graphic_overlap','distorted_text'}<={i['code'] for i in report['issues']}
    assert any(i['observed_times'] for i in report['issues'])


def test_canvas_without_critical_metadata_is_not_an_automatic_pass():
    report=analyze_layout([{'time':0,'regions':[],'uncovered_surfaces':['webgl']}])
    assert not report['passed'] and any(i['code']=='missing_surface_metadata' for i in report['issues'])


def test_nonfinite_surface_geometry_fails_closed():
    item=region('bad','critical-graphic',0,0,100,100);item['bounds']['right']=float('nan')
    assert not analyze_layout(frames(item))['passed']


def test_extra_transition_samples_do_not_inflate_reading_time():
    text=region('short','headline',100,100,900,100,text='需要充分阅读时间',font_size=60)
    rows=[{'time':n/30,'regions':[text]} for n in range(6)]
    rows += [{'time':.21+i*.001,'counts_for_duration':False,'regions':[text]} for i in range(100)]
    assert any(i['code']=='insufficient_reading_time' for i in analyze_layout(rows)['issues'])


def test_orphan_punctuation_is_reported():
    text=region('line','body-text',100,100,700,150,text='解释，继续',font_size=48,lines=['解释','，继续'])
    assert any(i['code']=='unnatural_line_break' for i in analyze_layout(frames(text))['issues'])


def test_semantic_caption_join_preserves_original_units_and_complete_terms():
    caps=[{'id':i+1,'text':s,'start':i,'end':i+1,'timing_source':'actual provider'} for i,s in enumerate(['AI看对了图，','为何还答错？','AutoFA，','追查这类失败。'])]
    result=semantic_captions(caps)
    assert [r['text'] for r in result]==['AI看对了图，为何还答错？','AutoFA，追查这类失败。']
    assert result[0]['start']==0 and result[0]['end']==2 and result[1]['original_caption_ids']==[3,4]


def test_case_answer_is_not_shown_in_early_attribution_caption():
    caps=[{'id':i+1,'text':s,'start':i,'end':i+1,'timing_source':'actual provider'} for i,s in enumerate(['英伟达报告：','模型指出蓝线超过黄线，','最后却选黄线。'])]
    result=semantic_captions(caps)
    assert result[0]['text']=='英伟达报告：模型指出蓝线超过黄线，'
    assert result[1]['text']=='最后却选黄线。' and result[1]['start']==2


def test_hook_transcript_excludes_future_part_of_crossing_sentence():
    timing={'segments':[{'timestamps':[{'text':'主题','start':0,'end':1},{'text':'稍后才说','start':2,'end':4}]}]}
    assert completed_speech(timing,3)=='主题'


def test_blind_prompt_does_not_contain_expected_topic():
    bundle={'windows':[{'seconds':3,'completed_spoken_words':'真实已说原文'}],'scope':'Actual frames only'}
    assert 'SECRET_EXPECTED_TITLE' not in HookReviewer().blind_prompt(bundle)
    assert 'SECRET_EXPECTED_TITLE' in HookReviewer().compare_prompt({},'SECRET_EXPECTED_TITLE')


def test_hook_comparison_fails_on_unclear_theme_without_retention_claim(tmp_path):
    (tmp_path/'out').mkdir();(tmp_path/'qa').mkdir();video=tmp_path/'out/final.mp4';video.write_bytes(b'Unit fixture, not actual video')
    bundle={'expected_title_supplied':False,'video_sha256':sha(video)};blind={'expected_title_seen':False,'windows':[{'seconds':n,'retold_subject':'主题不清楚','retold_problem':'未知问题','reason_to_continue':'不明确'} for n in (3,5)]}
    rows=[dict(seconds=n,topic_clear=False,problem_clear=True,continuation_reason_clear=False,text_readable=True,audio_visual_supported=True,low_irrelevant_information=True) for n in (3,5)]
    result=HookReviewer().finalize(tmp_path,bundle,blind,{'verdict':'pass','windows':rows},provenance={'test_fixture':True})
    assert not result['passed'] and result['route']=='return_to_creative_director' and result['retention_rate'] is None
    with pytest.raises(ValueError):HookReviewer().finalize(tmp_path,{**bundle,'expected_title_supplied':True},blind,{'verdict':'pass','windows':rows},provenance={})


def test_director_policy_is_theme_first_and_full_pipeline_rollout_is_opt_in():
    assert 'Within the first3 seconds' in CreativeDirector().prompt('fixture')
    assert HookDirector().brief('fixture')['blind_first']


def test_real_browser_catches_svg_text_occlusion_after_transform(tmp_path):
    for d in ('src','assets','audio','qa','logs','requirements'):(tmp_path/d).mkdir()
    save(tmp_path/'requirements/request.json',{'width':1920,'height':1080,'fps':4,'duration':3})
    (tmp_path/'src/index.html').write_text('''<html><body style="margin:0"><svg width="1000" height="800"><rect id="chart" data-role="critical-graphic" x="100" y="200" width="700" height="400" fill="blue"/></svg><div id="answer" data-role="annotation" data-layout-obstacle="true" style="position:absolute;left:100px;top:100px;width:300px;height:80px;font:40px sans-serif;background:yellow;transform:translate(300px,200px)">答案卡</div><script>window.DUR=3;window.render=t=>{};window.READY=true;</script></body></html>''',encoding='utf-8')
    report=review_layout(tmp_path)
    assert not report['passed'] and any(i['code']=='critical_graphic_overlap' for i in report['issues'])
    assert report['coverage']['sampled_frames']==12


def test_real_canvas_region_metadata_is_checked_against_dom_text(tmp_path):
    for d in ('src','assets','audio','qa','logs','requirements'):(tmp_path/d).mkdir()
    save(tmp_path/'requirements/request.json',{'width':1920,'height':1080,'fps':2,'duration':3})
    (tmp_path/'src/index.html').write_text('''<html><body style="margin:0"><canvas id="scene" width="1000" height="800"></canvas><div id="text" data-role="body-text" style="position:absolute;left:200px;top:300px;font:50px sans-serif">遮挡曲线</div><script>window.DUR=3;window.render=t=>{let c=document.querySelector('canvas').getContext('2d');c.fillStyle='blue';c.fillRect(100,200,600,400)};window.layoutRegions=t=>[{id:'curve',role:'critical-graphic',surface_id:'scene',coordinate_space:'viewport',bounds:{left:100,top:200,right:700,bottom:600}}];window.READY=true;</script></body></html>''',encoding='utf-8')
    report=review_layout(tmp_path)
    assert not report['passed'] and any(i['code']=='critical_graphic_overlap' for i in report['issues'])
    assert report['coverage']['canvas_metadata_frames']==6


def test_blind_windows_are_sequential_and_expected_title_arrives_only_afterwards(tmp_path,monkeypatch):
    for name in ('out','qa','neutral'):(tmp_path/name).mkdir()
    video=tmp_path/'out/final.mp4';video.write_bytes(b'Synthetic unit cache fixture, not an actual video')
    bundle={'review_workspace':str(tmp_path/'neutral'),'expected_title_supplied':False,'video_sha256':sha(video),'frames':[{'path':str(tmp_path/f'frame-{i}.jpg')} for i in range(5)],
        'windows':[{'seconds':3,'completed_spoken_words':'EARLY_WORDS','frame_indices':[0,1,2]},{'seconds':5,'completed_spoken_words':'LATE_WINDOW_ONLY','frame_indices':[0,1,2,3,4]}],'scope':'Unit evidence fixture'}
    reviewer=HookReviewer();monkeypatch.setattr(reviewer,'prepare',lambda p:bundle);calls=[]
    async def model(purpose,prompt,images,workspace):
        calls.append(purpose)
        if purpose=='hook-blind-3':assert 'LATE_WINDOW_ONLY' not in prompt and 'SECRET_TOPIC' not in prompt and len(images)==3
        if purpose=='hook-blind-5':assert 'SECRET_TOPIC' not in prompt and len(images)==5 and (workspace/'blind-3-response.json').exists()
        if purpose.startswith('hook-blind-'):
            return json.dumps({'expected_title_seen':False,'windows':[{'seconds':int(purpose[-1]),'retold_subject':'Fixture subject','retold_problem':'Fixture question','reason_to_continue':'Fixture contrast'}]})
        assert (workspace/'blind-response.json').exists() and 'SECRET_TOPIC' in prompt
        return json.dumps({'verdict':'pass','windows':[dict(seconds=n,topic_clear=True,problem_clear=True,continuation_reason_clear=True,text_readable=True,audio_visual_supported=True,low_irrelevant_information=True) for n in (3,5)]})
    report=asyncio.run(reviewer.review(tmp_path,'SECRET_TOPIC',model))
    assert report['passed'] and calls==['hook-blind-3','hook-blind-5','hook-compare']


def test_layout_checks_paths_before_reading_request_metadata(tmp_path,monkeypatch):
    for name in ('src','assets','audio','qa','logs','requirements'):(tmp_path/name).mkdir()
    original_link=Path.is_symlink;original_read=Path.read_text
    def link(path):return path==tmp_path/'requirements' or original_link(path)
    def read_text(path,*args,**kwargs):
        if path==tmp_path/'requirements/request.json':pytest.fail('Unvalidated request metadata was read')
        return original_read(path,*args,**kwargs)
    monkeypatch.setattr(Path,'is_symlink',link);monkeypatch.setattr(Path,'read_text',read_text)
    with pytest.raises(ValueError,match='escapes workspace'):review_layout(tmp_path)
