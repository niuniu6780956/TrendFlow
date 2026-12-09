"""Transparent local intent planning. Never pretends a model was called."""
import re
from ..collaboration.store import digest
from ..gateway.security import nonsecret
from .versions import locate


def plan(text,context,start,end,*,parameters=None,scope='current'):
    if not 1<=len(text.strip())<=2000 or scope not in ('current','project','global'):raise ValueError('Invalid creative request')
    nonsecret(text)
    if not 0<=start<end or context.get('duration') and end>context['duration']+.03:raise ValueError('Selected interval outside video')
    coordinates=locate(context,start,end)
    docs=context.get('documents',{});chapters=(docs.get('src/data.js') or {}).get('chapters',[])
    shot_refs=[(ch,s) for ch in chapters for s in ch.get('scenes',[]) if any(c['chapter']==ch['id'] and s['id'] in c['shots'] for c in coordinates)]
    kind='visual'
    if any(w in text for w in ('文稿','事实','改写','字幕内容','台词')):kind='content'
    elif any(w in text for w in ('旁白','语音','配音','音色','说话')):kind='voice'
    elif any(w in text for w in ('时长','加速','剪短','节奏','太慢')):kind='timing'
    elif any(w in text for w in ('音乐','混音','音量')):kind='audio'
    params=dict(parameters or {})
    if not params and kind=='visual':
        if '字幕' in text and any(w in text for w in ('太小','放大','大一点')):params={'caption_size':56}
        elif any(w in text for w in ('字太小','字体大','大字','文字放大','字号')):params={'size':120}
        elif '配色' in text or '背景' in text or '颜色' in text:
            color=re.search(r'#[0-9a-fA-F]{6}',text)
            if color:params={'colors':[color[0],'#e8f2e9','#70e0bb','#f5be69']}
            elif any(w in text for w in ('舒服','柔和','舒适')):params={'colors':['#162b3d','#edf2f8','#9fc5cb','#dcc49a']}
        elif any(w in text for w in ('转场','缓动','自然','生硬')):params={'entry':'slide','exit':'slide','easing':'sine'}
    patches={}
    if kind=='visual' and params:
        from ..studio.patches import validate_visual_patch
        from ..studio.chapters import ChapterInput
        for ch,s in shot_refs:
            p=patches.setdefault(ch['id'],{'reason':text,'scenes':{}});p['scenes'][s['id']]={'params':params}
            validate_visual_patch(ChapterInput(id=ch['id'],title='actual snapshot',duration=ch['duration'],files={},scenes=ch['scenes']),p)
    needs=kind!='visual' or not patches
    result={'text':text,'kind':kind,'scope':scope,'video_version':context['version'],'interval':{'start':start,'end':end},
        'coordinates':coordinates,'patches':patches,'requires_model':needs,'model_calls':None if needs else 0,'tts_calls':1 if kind=='voice' else 0,
        'uploads':0,'reuses':['原事实','原文稿','原配音与实测时间轴'] if kind=='visual' else [],
        'affected_tasks':['受影响章节动画/渲染','全局合成','原技术QA','受影响专业审片'],
        'state':'needs_authorization' if not needs else 'needs_clarification_or_separate_agent_authorization',
        'explanation':'本地规则提取的可审阅修改计划，尚未执行；不是模型回复。' if not needs else '该要求需要明确参数或新的内容/语音/时间轴任务及独立授权，未修改任何产物。',
        'preference_candidate':scope!='current' or any(w in text for w in ('以后','长期','所有知识')),
        'professional_review':'修改后仍待专业审核；技术QA不代表用户喜欢'}
    result['signature']=digest(result);return result
