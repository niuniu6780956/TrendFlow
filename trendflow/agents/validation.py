"""Schema plus evidence, timeline, license and actual-file checks."""
import json
import math
from .base import AgentBlocked


def parse_object(text):
    value=text.strip()
    if value.startswith('```'): value=value.split('\n',1)[1].rsplit('```',1)[0]
    result=json.loads(value)
    if not isinstance(result,dict): raise ValueError('Expected JSON object')
    return result


def validate_semantics(role, output, inputs):
    docs=output['deliverables']; evidence={s['id']:s for s in inputs.get('evidence',[])}
    facts={f['id']:f for f in inputs.get('facts',[])}
    def walk(value):
        if isinstance(value,dict):
            for key in ('fact_ids','evidence_ids'):
                if key in value and not set(value[key]) <= set(facts)|set(evidence):
                    raise AgentBlocked('failed','UNKNOWN_FACT_REFERENCE')
            source_ids=value.get('source_ids') or ([value['source_id']] if 'source_id' in value else [])
            if source_ids:
                known_sources=set(evidence)
                if role.role_id=='news_scout':known_sources.update(x['source_id'] for x in inputs['news'])
                if role.role_id=='editing_director' and 'source_in' in value:known_sources.update(x['id'] for x in inputs['assets'])
                if any(s not in known_sources for s in source_ids): raise AgentBlocked('failed','UNKNOWN_EVIDENCE_REFERENCE')
                quote=value.get('quote')
                if quote and not any(quote in evidence[s]['body'] for s in source_ids if s in evidence): raise AgentBlocked('failed','QUOTE_NOT_IN_SOURCE')
            if value.get('verification_status')=='verified':
                matches=[f for f in facts.values() if f['statement']==value.get('statement') and f['verification_status']=='verified']
                if not matches: raise AgentBlocked('failed','UNSUPPORTED_VERIFICATION_UPGRADE')
            if 'start' in value and 'end' in value and (value['end']<=value['start']):
                raise AgentBlocked('failed','INVALID_TIME_INTERVAL')
            for v in value.values(): walk(v)
        elif isinstance(value,list):
            for v in value: walk(v)
        elif isinstance(value,float) and not math.isfinite(value):raise AgentBlocked('failed','NONFINITE_OUTPUT')
    walk(docs)
    if role.role_id=='news_scout':
        for candidate in docs['hotspot-candidates.json']['candidates']:
            event_sources={n['source_id'] for n in inputs['news'] if n['event_id']==candidate['event_id']}
            if not event_sources or not set(candidate['source_ids'])<=event_sources:raise AgentBlocked('failed','NEWS_EVENT_OR_SOURCE_INVENTED')
    if role.role_id=='hook_director':
        choices=docs['hook-options.json']['options'];plan=docs['hook-plan.json']
        if len({v['mechanism'].strip() for v in choices})<3 or len({v['opening'].strip() for v in choices})<3:
            raise AgentBlocked('failed','HOOK_OPTIONS_NOT_DISTINCT')
        if plan['selected_id'] not in {x['id'] for x in choices}:raise AgentBlocked('failed','UNKNOWN_SELECTED_HOOK')
        if inputs['brief']['genre']=='documentary' and any(not 15<=v['duration_seconds']<=20 for v in choices+[plan]):
            raise AgentBlocked('failed','DOCUMENTARY_HOOK_DURATION_INVALID')
    if role.role_id=='head_writer':
        segments=docs['script.json']['segments']
        if '\n'.join(s['text'] for s in segments).strip()!=docs['narration.md'].strip():
            raise AgentBlocked('failed','NARRATION_SCRIPT_MISMATCH')
    if role.role_id=='voice_director':
        if ''.join(s['text'] for s in docs['prosody.json']['segments'])!=inputs['script']['text']:
            raise AgentBlocked('failed','APPROVED_SCRIPT_CHANGED')
        from ..prosody import ProsodyPlanner
        try:ProsodyPlanner().parse(json.dumps(docs['prosody.json'],ensure_ascii=False),inputs['script']['text'])
        except Exception:raise AgentBlocked('failed','EXISTING_PROSODY_CONTRACT_INVALID') from None
    if role.role_id=='storyboard_director':
        cursor=0
        for shot in docs['storyboard.json']['shots']:
            if abs(shot['start']-cursor)>.05: raise AgentBlocked('failed','STORYBOARD_GAP_OR_OVERLAP')
            cursor=shot['end']
        if abs(cursor-inputs['brief']['duration_seconds'])>.1: raise AgentBlocked('failed','STORYBOARD_DURATION_MISMATCH')
    if role.role_id=='editing_director':
        timeline=docs['master-timeline.json']; actual=inputs['speech_timeline']['duration']
        if abs(timeline['duration']-actual)>.1 or any(x['end']>timeline['duration']+.05 for x in timeline['clips']):
            raise AgentBlocked('failed','MASTER_TIMELINE_NOT_MEASURED_DURATION')
    if role.role_id=='asset_researcher':
        actual={x['id']:x for x in inputs['assets']}
        for row in docs['asset-manifest.json']['assets']:
            if row['id'] not in actual or any(row[k]!=actual[row['id']][k] for k in ('url','author','license','sha256')):
                raise AgentBlocked('failed','ASSET_PROVENANCE_INVENTED')
    if role.role_id=='researcher':
        for source in docs['evidence.json']['sources']:
            if source['id'] not in evidence or any(source[k]!=evidence[source['id']][k] for k in ('url','body')):
                raise AgentBlocked('failed','RESEARCH_SOURCE_INVENTED')
    if role.role_id in ('fact_checker','content_reviewer'):
        file='fact-check-report.json' if role.role_id=='fact_checker' else 'content-review.json'
        claims=docs[file]['claims']
        if {x['claim_id'] for x in claims}!=set(facts) or len(claims)!=len(facts):
            raise AgentBlocked('failed','CLAIMS_NOT_REVIEWED_EXACTLY_ONCE')
        for claim in claims:
            if claim['verdict']!='unknown' and (not claim['source_ids'] or not claim['quote']):
                raise AgentBlocked('failed','FACT_VERDICT_REQUIRES_EXACT_EVIDENCE')
            if claim['verdict']=='verified' and facts[claim['claim_id']]['verification_status']!='verified':
                raise AgentBlocked('failed','UNSUPPORTED_VERIFICATION_UPGRADE')
    if role.role_id=='music_director':
        selected=docs['music-selection.json']
        if selected['out_seconds']<=selected['in_seconds'] or selected['track_id'] not in {t['id'] for t in inputs['music_analysis']['tracks']}:
            raise AgentBlocked('failed','MUSIC_SELECTION_NOT_GROUNDED')
    return {'schema_passed':True,'semantic_checks_passed':True,'scope':'contract and evidence consistency; professional quality needs independent acceptance'}
