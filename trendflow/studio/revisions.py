"""Evidence-bound visual revision plans cannot invalidate content or paid voice."""
from ..collaboration.store import digest

PROTECTED=('facts','evidence','script','narration','speech','tts')


def visual_revision_plan(report,*,video_sha256,report_sha256,duration,round_number,max_rounds):
    if report.get('verdict')!='revise':raise ValueError('Only an actual revision verdict can authorize repair')
    if not 1<=round_number<=max_rounds<=2:raise ValueError('Revision round limit reached')
    items=[]
    for o in report.get('observations',[]):
        at=o['at_seconds']
        if not 0<=at<=duration:raise ValueError('Review timestamp outside actual video')
        issue=o['issue']
        if any(s in issue for s in ('事实错误','来源不足','配音重录','重新配音','证据不足','旁白错误')):
            raise ValueError('Issue requires separately approved content/voice revision')
        if issue.strip().lower() in ('无','无问题','none','no issue'):continue
        items.append({'start':at,'end':min(duration,at+1.),'reported_location':at,
            'interval_basis':'observation timestamp plus bounded diagnostic window; not an invented model end time',
            'severity':'blocking' if 'blocking' in issue else 'major' if 'major' in issue else 'minor' if 'minor' in issue else 'unclassified',
            'issue':issue,'fix':o['fix'],'affected':['animation_source','render','host_qa','film_review']})
    if not items:raise ValueError('Revise verdict contains no actionable issues')
    plan={'round':round_number,'video_sha256':video_sha256,'report_sha256':report_sha256,
        'items':items,'preserve':list(PROTECTED),'max_source_calls':1,'max_review_calls':1,
        'automatic_retries':0,'dependency_invalidation':['render','host_qa','film_review'],
        'retain_history':True}
    return dict(plan,signature=digest(plan))
