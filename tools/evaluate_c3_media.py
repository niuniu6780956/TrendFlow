"""Reconcile retained media responses offline; preserve original gateway results."""
import json
from trendflow.config import ROOT
from trendflow.gateway.config import atomic_json
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from tools.prepare_c3_media import validate_answer


def main():
    root=ROOT/'reports/c3/media';original=json.loads((root/'results.json').read_text(encoding='utf-8'));rows=[]
    for row in original:
        value=dict(row);retained=json.loads((root/(row['kind']+'.response.private.json')).read_text(encoding='utf-8'))
        body=json.loads(retained['body']);candidate=(body.get('candidates') or [{}])[0]
        text=''.join(p.get('text','') for p in candidate.get('content',{}).get('parts',[]) if not p.get('thought'))
        # Evaluation only: strict production JSON parsing and original receipts remain unchanged.
        decoded=text.strip();fenced=decoded.startswith('```json\n') and decoded.endswith('```')
        if fenced:decoded=decoded[8:-3].strip()
        try:answer=json.loads(decoded)
        except ValueError:answer=None
        content_ok=answer is not None and candidate.get('finishReason')=='STOP' and validate_answer(row['kind'],answer)
        value.update({'original_gateway_status':row['status'],'model_visible_text':text,'offline_decoded_answer':answer,
            'json_fence_present':fenced,'content_matches_known_answer_offline':content_ok,
            'gateway_mapping_passed':row['status'] not in ('failed','blocked'),
            'raw_usage_metadata':body.get('usageMetadata'),
            'note':'Offline reconciliation only. No repaired response, no retry, no publication or production capability-cache write.'})
        if row['kind']=='audio':
            value['fixture_defect']='Original authorization expected silence_start=5s, but final low beep ends4.3s. True silence includes5-6s. Correct future expectation4.3; original502 remains failure and is not rescored as pass.'
        rows.append(value)
    registry=AgentRegistry();runtime=AgentRuntime(registry)
    report={'rows':rows,'calls':5,'media_upload_requests':5,'retries':0,'media_substitution':'none; full MP4 bytes supplied in all three video requests',
        'production_gate_states':{rid:runtime.availability(registry.get(rid)) for rid in ('music_director','editing_director','audiovisual_reviewer')},
        'cache_update':'none; production model/provider/observation files preserved; verified sample evidence is separate from general capability gates'}
    atomic_json(root/'reconciled.json',report)
    print(json.dumps({'gateway_passed':sum(r['status']=='passed' for r in rows),'content_matches_offline':sum(r['content_matches_known_answer_offline'] for r in rows),'calls':5,'gates':report['production_gate_states']},ensure_ascii=False))


if __name__=='__main__':main()
