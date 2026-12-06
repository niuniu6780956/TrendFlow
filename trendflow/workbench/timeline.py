"""Version-local tracks from frozen media, measured voice and formal/source shots."""
from .versions import validate,locate


def build(context,roots,*,media_duration=None):
    validate(context,roots);docs=context.get('documents',{});duration=context.get('duration') or media_duration
    data=docs.get('src/data.js') or {};chapter_docs=data.get('chapters',[])
    shots=[];chapters=[];offset=0
    if chapter_docs:
        for ch in chapter_docs:
            end=offset+ch['duration'];chapters.append({'id':ch['id'],'start':offset,'end':end,'label':ch.get('title',ch['id'])})
            for s in ch.get('scenes',[]):shots.append({'id':s['id'],'chapter':ch['id'],'start':offset+s['start'],'end':offset+s['end'],'label':s.get('text') or s.get('subject') or s['id']})
            offset=end
    else:
        board=docs.get('storyboard/shots.json',{}).get('shots',[])
        shots=[{'id':s['id'],'start':s['start'],'end':s['end'],'label':s.get('subject',s['id'])} for s in board]
    captions=[{'id':c.get('id',i),'start':c['start'],'end':c['end'],'label':c['text']} for i,c in enumerate(docs.get('narration/captions.json',{}).get('captions',[]))]
    voice=[]
    for s in docs.get('narration/timeline.json',{}).get('segments',[]):
        for u in s.get('timestamps',[]):voice.append({'start':u['start'],'end':u['end'],'label':u.get('text','实测语音')})
    qa=docs.get('qa/global-qa/technical-review.json') or docs.get('qa/chapter-qa/technical-review.json') or {}
    issues=[]
    for item in qa.get('issues',[]):
        if isinstance(item,dict) and type(item.get('start')) in (int,float) and type(item.get('end')) in (int,float):issues.append({'start':item['start'],'end':item['end'],'label':item.get('description',item.get('message','实测审核问题'))})
    music=[{'start':0,'end':duration,'label':'实际背景音乐'}] if duration and 'audio/music.wav' in context.get('files',{}) else []
    if not music:music=[{'start':s['start'],'end':s['end'],'label':'实际章节音乐 '+s['chapter'],'sha256':s['sha256']} for s in docs.get('audio/music-timeline.json',{}).get('segments',[])]
    return {'duration':duration,'version':context['version'],'tracks':[
        {'id':'chapters','name':'视频章节','items':chapters},{'id':'shots','name':'镜头','items':shots},
        {'id':'captions','name':'字幕','items':captions},{'id':'voice','name':'旁白','items':voice},
        {'id':'music','name':'背景音乐','items':music},{'id':'review','name':'审核问题','items':issues},
        {'id':'markers','name':'修改标记','items':[]}],
        'source_hashes':{k:v['sha256'] for k,v in context.get('files',{}).items()},
        'timing_source':'冻结分镜、真实媒体与原供应商实测语音；不生成伪波形'}
