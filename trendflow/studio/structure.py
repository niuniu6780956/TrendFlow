"""Explicit hierarchy for real host layout intervals, not invented Agent plans."""
def hierarchy(app):
    chapters=[]
    for ch in app.manifest.chapters:
        plan=app.chapter_plan(ch);groups={}
        for shot in plan['scenes']:
            scene=groups.setdefault(shot.get('scene_id',shot['id']),{'id':shot.get('scene_id',shot['id']),'shots':[]})
            scene['shots'].append({'id':shot['id'],'start':shot['start'],'end':shot['end'],
                'visual_elements':[{'id':shot['id']+'/main','component':shot['component'],'parameters':shot.get('params',{}),'text':shot['text']}],
                'source':'actual host component layout; original formal storyboard retained separately'})
        state=app.state()['chapters'].get(ch.id,{})
        chapters.append({'id':ch.id,'title':ch.title,'duration':ch.duration,'scenes':list(groups.values()),'version':state.get('version'),
            'input_hashes':{n:r.sha256 for n,r in ch.files.items()},'status':state.get('status','pending'),'professional_review':state.get('professional_review','pending')})
    return {'project_id':app.pid,'creative_brief':app.manifest.creative_brief.model_dump(),'chapters':chapters,'fixture':app.manifest.fixture}
