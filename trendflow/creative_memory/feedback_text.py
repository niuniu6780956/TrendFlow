"""Local conservative feedback parsing; inferred preferences stay candidates."""
from uuid import uuid4


def submit_text(library,video_asset,text,*,source,scope='current',confirmed=False,project_id='',references=(),intervals=(),coordinates=()):
    if scope not in ('current','project','global') or not text.strip():raise ValueError('Feedback text and explicit scope required')
    if scope=='project' and not project_id:raise ValueError('Project feedback must name its actual project')
    asset,_=library.file(video_asset)
    negative=any(k in text for k in ('不喜欢','不要','太小','太吵','拖沓','遮挡','不够','机器人','生硬'))
    positive=not negative and any(k in text for k in ('喜欢','很好看','多用','满意'))
    dimension=next((d for k,d in [('配色','color'),('字体','typography'),('音乐','music'),('旁白','voice'),('转场','motion'),('动画','motion'),('开头','pacing'),('层次','layout')] if k in text),'general')
    tags=[k for k in ('配色','字体','音乐','旁白','转场','动画','开头','层次') if k in text]
    f=library.feedback({'video_asset':video_asset,'video_version':asset['version'],'likes':[text] if positive else [],
        'dislikes':[text] if negative else [],'comments':text,'source':source,'origin':'user_explicit','project_id':project_id,
        'references':list(references),'intervals':list(intervals),'aspects':{'dimension_candidate':dimension,'scope':scope,'chapter_coordinates':list(coordinates)}})
    memory=None
    if scope!='current':
        active=confirmed
        memory=library.profile.add({'key':'feedback.'+f['id'],'text':text,'dimension':dimension,'tags':tags,
            'polarity':'dislike' if negative else 'like' if positive else 'requirement','scope':project_id if scope=='project' else '*',
            'origin':'user_project' if active and scope=='project' else 'user_explicit' if active else 'ai_inferred',
            'source':'feedback:'+f['id']+'; '+source,'confidence':1 if active else .4,'status':'active' if active else 'candidate'})
    lesson=library.feedback_experience(f['id'])
    return {'feedback':f,'memory':memory,'experience_candidate':lesson['id'],'interpretation':'local keyword candidates, not an independent aesthetic judgment',
        'current_video_request':text if scope=='current' else None,'external_calls':0}
