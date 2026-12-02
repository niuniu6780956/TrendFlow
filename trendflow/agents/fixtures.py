"""Explicit synthetic contract fixtures, never real supplier acceptance evidence."""
import copy
import json
from .base import AgentTask, ArtifactInput


def sample(schema):
    if 'const' in schema:return copy.deepcopy(schema['const'])
    if 'enum' in schema:return copy.deepcopy(schema['enum'][0])
    kind=schema.get('type')
    if isinstance(kind,list):kind=next((k for k in kind if k!='null'),kind[0])
    if kind=='object':return {k:sample(schema['properties'][k]) for k in schema.get('required',[])}
    if kind=='array':return [sample(schema['items']) for _ in range(schema.get('minItems',0))]
    if kind=='number':return schema.get('minimum',schema.get('exclusiveMinimum',0)+1)
    if kind=='integer':return schema.get('minimum',1)
    if kind=='boolean':return True
    if kind=='null':return None
    return '明确标注的离线契约测试值'


def fixture(role):
    inputs=sample(role.input_schema)
    brief={'topic':'测试机构 Alpha 的资料核验（虚构契约夹具）','audience':'普通中文观众','duration_seconds':20,'genre':'documentary'}
    evidence=[{'id':'E1','url':'https://example.invalid/offline-fixture','body':'Alpha was founded in 2001. It released a library in 2010.','retrieved_at':'2026-12-02T00:00:00Z'}]
    facts=[{'id':'F1','statement':'Alpha founded in 2001.','source_id':'E1','quote':'Alpha was founded in 2001.','verification_status':'source_claim'},
           {'id':'F2','statement':'Alpha founded in 2004.','source_id':'E1','quote':'Alpha was founded in 2001.','verification_status':'unknown'}]
    text='这是明确标注的离线测试解说，不能作为真实人物或商业模型验收。'
    shot={'id':'S1','start':0,'end':20,'subject':'主要图形','composition':'大字主体','shot_size':'全景','screen_text':'测试','media_kind':'original_animation','transition_purpose':'推进主题','evidence_ids':['F1']}
    asset={'id':'A1','url':'https://example.invalid/asset','author':'fixture author','license':'test-only','event':'synthetic fixture','sha256':'a'*64,'permission_status':'test-only'}
    overrides={'brief':brief,'evidence':evidence,'facts':facts,'script':{'text':text,'fact_ids':['F1']},
               'story':{'main_question':'这个测试解释什么','beats':[{'start':0,'end':20,'purpose':'说明测试边界','evidence_ids':['F1']}]},
               'hook':{'opening':'这是一段明确的测试开场。','duration_seconds':20},'shots':[shot],
               'art_direction':{'visual_language':'Bold Editorial Motion','rules':['大字、少文字、清晰主体']},
               'motion_design':{'movements':['图形连续移动'],'timing_basis':'test-only'},
               'assets':[asset],'speech_timeline':{'duration':20,'segments':[{'text':text,'start':0,'end':20}]},
               'music_analysis':{'tracks':[{'id':'M1','bpm':100,'beats':[0,0.6,1.2],'energy':[0.3,0.5],'sections':['test section'],'license':'test-only'}]},
               'technical_spec':{'width':320,'height':240,'fps':10,'duration':2,'approved_commands':[]},
               'news':[{'id':'N1','title':'明确的离线测试新闻','source_id':'NS1','url':'https://example.invalid/news','event_id':'EV1','observed_at':'2026-12-02T00:00:00Z','body':'Synthetic news fixture only.'}]}
    for k in inputs:
        if k in overrides:inputs[k]=copy.deepcopy(overrides[k])
    output=sample(role.output_schema);output['summary']='MOCK：仅验证岗位输入输出契约';output['warnings']=['非真实供应商结果，不证明专业任务质量']
    docs=output['deliverables'];rid=role.role_id
    if rid=='news_scout':docs['hotspot-candidates.json']={'observed_at':'2026-12-02T00:00:00Z','candidates':[{'event_id':'EV1','title':'测试事件','source_ids':['NS1'],'observed_signals':['一条本地测试记录'],'editorial_reason':'验证来源关联','uncertainties':['无真实热度数据']}],'abstention_reason':None}
    if rid=='researcher':
        docs['research-report.json']['findings']=[facts[0]];docs['evidence.json']['sources']=evidence
    if rid=='topic_planner':docs['topic-proposal.json']['fact_ids']=['F1']
    if rid in ('fact_checker','content_reviewer'):
        file='fact-check-report.json' if rid=='fact_checker' else 'content-review.json'
        docs[file]['claims']=[{'claim_id':f['id'],'verdict':'source_claim' if f['id']=='F1' else 'contradicted','source_ids':['E1'],'quote':f['quote'],'reason':'逐字对照测试原文','corrected_statement':'Alpha founded in 2001.'} for f in facts]
        docs[file]['overall' if rid=='fact_checker' else 'verdict']='revise'
    if rid=='story_planner':docs['story-structure.json']['beats']=overrides['story']['beats']
    if rid=='hook_director':
        docs['hook-options.json']['options']=[{'id':f'H{i}','mechanism':m,'opening':f'第{i}种测试开场，围绕同一主题。','theme_by_seconds':3,'duration_seconds':20,'evaluation':'契约夹具','fact_ids':['F1']} for i,m in enumerate(('反差','行动','核心问题'),1)]
        docs['hook-plan.json'].update(selected_id='H1',opening=docs['hook-options.json']['options'][0]['opening'],duration_seconds=20)
    if rid=='head_writer':
        docs['script.json'].update(duration_seconds_estimate=20,segments=[{'id':'P1','text':text,'fact_ids':['F1'],'purpose':'测试'}]);docs['narration.md']=text
    if rid=='copy_editor':docs['edited-script.json'].update(text=text,fact_ids=['F1'])
    if rid=='storyboard_director':docs['storyboard.json']['shots']=[shot]
    if rid=='motion_designer':docs['motion-design.json']['movements'][0]['shot_id']='S1'
    if rid=='asset_researcher':
        docs['asset-manifest.json']['assets']=[asset];docs['asset-license-report.json']['decisions'][0].update(asset_id='A1',status='unknown')
    if rid=='music_director':docs['music-selection.json'].update(track_id='M1',in_seconds=0,out_seconds=10)
    if rid=='voice_director':
        control={'speed':1,'pitch':0,'volume':1,'emotion':'calm','pauses':[],'pause_after_ms':150}
        docs['prosody.json']['segments']=[{'text':text,'roles':['progression'],'intent':'解释','emphasis':[],'emphasis_strategy':'语义重音','pronunciation':[],'B':control,'C':copy.deepcopy(control)}]
    if rid=='editing_director':docs['master-timeline.json']={'duration':20,'clips':[{'id':'C1','start':0,'end':20,'source_id':'A1','source_in':0,'purpose':'测试片段'}]}
    if rid=='sound_designer':docs['sound-design.json']['events']=[{'at':1,'duration':0.2,'kind':'impact','purpose':'mock transition','source_requirement':'test-only','mix_constraint':'protect narration'}]
    if rid=='animation_engineer':docs['animation-build-report.json']['source_files']=['src/index.html']
    if rid=='composition_engineer':docs['render-report.json'].update(media_files=['out/final.mp4'],width=320,height=240,fps=10,duration=2)
    if rid=='qa_engineer':docs['technical-review.json']['checks']=[{'name':'mock decode','passed':True,'evidence_path':'qa/check.json','measurement':'MOCK fixture'}]
    if rid in ('audiovisual_reviewer','visual_reviewer'):docs['audiovisual-review.json' if rid=='audiovisual_reviewer' else 'visual-review.json']['verdict']='partial'
    task=AgentTask(role_id=rid,objective='离线契约测试；输入输出与所有结果均为Mock，不调用真实供应商。',
                   input_artifacts=[ArtifactInput(artifact_type=k,data=v) for k,v in inputs.items() if k not in ('image','audio','video')])
    return task,inputs,output
