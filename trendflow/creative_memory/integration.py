"""Artifact-bound bridge, usable by project/chapter callers without scheduler replacement."""
from ..collaboration.store import dumps


def bind_brief(library,role,brief,*,project_id,chapter_id='',scope='*',query=None):
    actual_scope=brief.get('genre','*') if scope=='*' else scope
    context=library.role_context(role,query or brief['topic'],scope=actual_scope,project_id=project_id,
        chapter_id=chapter_id,current=brief.get('preferences',[]),limit=3)
    library.validate_context(context)
    return {**brief,'preferences':[*brief.get('preferences',[]),'CREATIVE_MEMORY_SNAPSHOT:'+dumps(context)]},context
