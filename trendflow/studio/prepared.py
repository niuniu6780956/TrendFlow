"""Route A: explicit user confirmation of real external research and double manuscripts.

This adapter never creates research/writer Agent receipts, changes bindings, or calls models.
"""
import json
from pathlib import Path
import jsonschema
from ..collaboration.store import digest,now
from ..gateway.config import atomic_json
from ..agents.validation import validate_semantics
from ..agents.base import AgentBlocked
from .imports import ImportedFile

SKIPPED_ROLES=('researcher','hook_director','head_writer')


def load(path,registry,*,root,require_confirmed=False):
    try:return _load(path,registry,root=root,require_confirmed=require_confirmed)
    except (jsonschema.ValidationError,AgentBlocked) as exc:raise ValueError('Prepared package did not pass original Schema/semantic validators') from exc


def _load(path,registry,*,root,require_confirmed=False):
    from ..workbench.security import bounded_path,verified_stream
    roots=[Path(root)/'examples',Path(root)/'reports',Path(root)/'data/studio']
    p=bounded_path(path,roots)
    with verified_stream(p,roots) as (stream,manifest_sha,_):
        if p.stat().st_size>128000:raise ValueError('Prepared manifest exceeds128KB')
        raw=json.loads(stream.read().decode('utf8'))
    if set(raw)!={'version','origin','inputs','opening_source'} or raw['version']!=1 or not raw['origin'] or not raw['opening_source']:raise ValueError('Explicit prepared-content provenance required')
    if set(raw['inputs'])!={'evidence','facts','script','narration'}:raise ValueError('Prepared evidence/facts and double manuscripts required')
    refs={};values={}
    for name,kind in [('evidence','evidence'),('facts','facts'),('script','script.json'),('narration','narration.md')]:
        ref=ImportedFile.model_validate(raw['inputs'][name]);bounded_path(ref.path,roots)
        if ref.kind!=kind:raise ValueError('Prepared input kind mismatch')
        if ref.registry:bounded_path(Path(ref.registry)/'collaboration.sqlite3',roots)
        ref.verify()
        with verified_stream(ref.path,roots,ref.sha256) as (stream,_,_):
            text=stream.read(2_000_001).decode('utf8')
            if len(text.encode('utf8'))>2_000_000:raise ValueError('Prepared input exceeds2MB')
        value=json.loads(text) if Path(ref.path).suffix.lower()=='.json' else text.replace('\r\n','\n').replace('\r','\n')
        if name in ('script','narration'):jsonschema.validate(value,registry.get('head_writer').output_schema['properties']['deliverables']['properties'][kind])
        refs[name]=ref;values[name]=value
    jsonschema.validate(values['evidence'],registry.get('researcher').input_schema['properties']['evidence'])
    fact_schema=registry.get('researcher').output_schema['properties']['deliverables']['properties']['research-report.json']['properties']['findings']
    jsonschema.validate(values['facts'],fact_schema)
    facts=values['facts'];evidence={r['id']:r for r in values['evidence']}
    if len({f['id'] for f in facts})!=len(facts):raise ValueError('Duplicate original fact ID')
    for fact in facts:
        if fact['verification_status']=='verified':raise ValueError('External draft cannot self-upgrade evidence to independently verified')
        if fact['source_id'] not in evidence or not fact['quote'] or fact['quote'] not in evidence[fact['source_id']]['body']:raise ValueError('Original fact evidence/quote mismatch')
    validate_semantics(registry.get('head_writer'),{'deliverables':{'script.json':values['script'],'narration.md':values['narration']}},{'facts':facts,'evidence':values['evidence']})
    payload={'manifest_sha256':manifest_sha,'inputs':{k:{'sha256':v.sha256,'version':v.version,'kind':v.kind,'source':v.source} for k,v in refs.items()},'origin':raw['origin'],'opening_source':raw['opening_source']}
    signature=digest(payload);receipt=p.parent/'confirmations'/(signature+'.json');confirmed=False
    if receipt.is_file():
        with verified_stream(receipt,roots) as (stream,_,_):approval=json.loads(stream.read().decode('utf8'))
        confirmed=approval.get('confirmed') is True and approval.get('signature')==signature and bool(approval.get('source'))
    if require_confirmed and not confirmed:raise ValueError('External research and double manuscripts require explicit user confirmation')
    return {'signature':signature,'confirmed':confirmed,'payload':payload,'values':values,'refs':refs,'confirmation_file':receipt if confirmed else None,
        'skipped_roles':list(SKIPPED_ROLES),'origin':'external_draft_not_Agent_deliverables'}


def confirm(path,registry,*,root,signature,source):
    current=load(path,registry,root=root)
    if signature!=current['signature'] or not isinstance(source,str) or not source.strip():raise ValueError('Prepared content changed before user confirmation')
    receipt=Path(path).parent/'confirmations'/(signature+'.json')
    if not receipt.exists():atomic_json(receipt,{'signature':signature,'confirmed':True,'source':source,'created_at':now(),'billable_authorization':False})
    return load(path,registry,root=root,require_confirmed=True)
