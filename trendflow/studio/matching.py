"""Shot-level candidate explanations and gaps, backed by existing Creative Memory."""
from ..collaboration.store import digest


def match_shots(library,chapter,*,project_id,fixture=False,mode='hybrid',used=None):
    used=used if used is not None else {};matches=[];gaps=[]
    for shot in chapter['scenes']:
        requested=shot.get('asset_kind','visual')
        query=' '.join([chapter.get('title',''),shot.get('query',shot.get('text','')), *shot.get('tags',[])])
        candidates=library.search(query,kind=requested,production=not fixture,rights='allowed',mode=mode,limit=5,project_id=project_id)
        candidates=[c for c in candidates if c['metadata']['rights']=='allowed' and c['metadata']['lifecycle']!='archived']
        if shot.get('component')=='image_motion':
            candidates=[c for c in candidates if library.file(c['id'],c['version'])[1].suffix.lower() in ('.png','.jpg','.jpeg','.webp','.svg')]
        for c in candidates:
            c['style_consistency']=.05*len(set(chapter.get('style_tags',[]))&set(c['metadata']['tags']))
            c['selection_score']=c['score']+c['style_consistency']-.12*used.get(c['id'],0)
        candidates.sort(key=lambda c:c['selection_score'],reverse=True)
        chosen=candidates[0] if candidates else None
        if chosen:used[chosen['id']]=used.get(chosen['id'],0)+1
        else:
            gaps.append({'id':digest([project_id,chapter['id'],shot['id'],requested]),'chapter':chapter['id'],'shot':shot['id'],
                'kind':requested,'query':query,'status':'procedural_candidate' if shot.get('component') else 'awaiting_input',
                'alternatives':['original procedural component','authorized public-source search','separately authorized generated media'],
                'external_budget':0,'external_requests':0,'cost':'unknown; no service invoked','source':'actual empty licensed retrieval'})
        matches.append({'chapter':chapter['id'],'shot':shot['id'],'query':query,'kind':requested,
            'selected':None if not chosen else {k:chosen[k] for k in ('id','version','sha256','selection_score')},
            'reason':'licensed + relevance + explicit preferences/feedback, minus within-project repetition; no use-count quality bonus' if chosen else 'No eligible material; procedural alternative is explicit',
            'candidate_grade':'fixture_preview_only' if fixture else 'eligible_local_use',
            'candidates':[{k:c[k] for k in ('id','version','sha256','score','user_quality','preference_score','selection_score')} for c in candidates]})
    return {'matches':matches,'gaps':gaps}
