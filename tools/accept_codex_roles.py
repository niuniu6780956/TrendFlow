"""One real round per technical role, using independent fixture workspaces."""
import argparse,asyncio,json,shutil,time
import jsonschema
from pathlib import Path
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry,AgentTask
from trendflow.agents.base import ArtifactInput
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.cli import existing_codex_factory
from trendflow.collaboration import CollaborationStore
from trendflow.collaboration.artifacts import ArtifactStore
from trendflow.gateway.config import atomic_json
from tools.render_codex_restoration import seed_workspace
from tools.accept_codex_restoration import sha

ROLES=('animation_engineer','composition_engineer','qa_engineer')


async def run_role(rid):
    index=ROLES.index(rid);out=ROOT/'reports/codex-restoration/l5';out.mkdir(exist_ok=True)
    if json.loads((out.parent/'l4/receipt.local.json').read_text())['status']!='passed':raise ValueError('L4 not passed')
    previous=out/ROLES[index-1] if index else out.parent/'l4'
    if index and json.loads((previous/'receipt.local.json').read_text())['status']!='passed':raise ValueError('Previous role did not pass')
    workspace=out/rid;technical=workspace/'technical'
    if (workspace/'once.lock').exists():
        old=json.loads((workspace/'result.local.json').read_text(encoding='utf8'))
        attempts=list((workspace/'agents').glob('*/attempt.json'))
        if old.get('error',{}).get('code')!='INPUT_SCHEMA_INVALID' or attempts:
            raise ValueError('Role already reserved; no retry')
        for name in ('task.local.json','result.local.json','receipt.local.json'):
            shutil.copyfile(workspace/name,workspace/('preflight-'+name))
        (workspace/'once.lock').rename(workspace/'preflight-only.lock')
        atomic_json(workspace/'preflight-repair.local.json',{'model_turns':0,'calls_started':0,
            'reason':'Host fixture omitted required shot composition fields. Original rejected input and receipt retained; no model request was retried.'})
    previous_technical=previous/'technical'
    for p in previous_technical.rglob('*'):
        if p.is_symlink() or not p.resolve().is_relative_to(previous_technical.resolve()):raise ValueError('Unsafe handoff path')
    shutil.copytree(previous_technical,technical,dirs_exist_ok=True,
        ignore=shutil.ignore_patterns('skill','AGENTS.md','.tmp','.cache','.config','.render-requests'))
    seed_workspace(technical)
    if index:
        last=json.loads((previous/'result.local.json').read_text(encoding='utf8'))
        deliverable=next(a for a in last['artifacts'] if a['kind']=='validated_deliverable')
        source=Path(deliverable['path'])
        if sha(source)!=deliverable['sha256']:raise ValueError('Formal handoff changed')
        shutil.copyfile(source,technical/'reference/upstream-report.json')
    registry=AgentRegistry();role=registry.get(rid)
    brief={'topic':'Isolated Codex restoration: original yellow circle and blue square continuous animation',
        'audience':'technical acceptance reviewers','duration_seconds':6,'genre':'explainer',
        'preferences':['NON-NARRATED technical fixture. Not Ada or any production video.',
            'Only existing App Server/WSL2, no external network, no media/model/TTS services.',
            'The non-speech timeline entry describes measured local test tone, never spoken words.']}
    shots=[{'id':'T1','start':0,'end':2,'subject':'yellow circle moves from left to center','screen_text':'none (geometry only)','evidence_ids':[]},
        {'id':'T2','start':2,'end':4,'subject':'blue square enters from right','screen_text':'none (geometry only)','evidence_ids':[]},
        {'id':'T3','start':4,'end':6,'subject':'circle and square exchange on opposing arcs','screen_text':'none (geometry only)','evidence_ids':[]}]
    for shot in shots:
        shot.update(composition='Warm light background; yellow circle and blue square. '+shot['subject'],
            shot_size='Full-frame geometry',media_kind='original_animation',transition_purpose='Continuous state transition within the fixed 6-second technical fixture')
    inputs={'brief':brief,'shots':shots,'art_direction':{'visual_language':'Warm light background, yellow circle, blue square; original simple geometry',
        'rules':['Preserve the existing design and exact 6-second duration','No private reference images, external assets or fonts']},
        'motion_design':{'movements':['0-2 circle moves','2-4 square enters','4-6 continuous exchange'],
            'timing_basis':'Fixed 6-second technical scene, not inferred speech or musical alignment'},
        'speech_timeline':{'duration':6,'segments':[{'text':'NON-SPEECH: local synthetic 330Hz technical test tone; no narration or subtitles','start':0,'end':6}]},
        'technical_spec':{'width':640,'height':360,'fps':15,'duration':6,
            'approved_commands':['Node/Python source checks','python3 tools/request_render.py final','/usr/bin/ffmpeg full decode','/usr/bin/ffprobe stream metadata']}}
    objectives={
        'animation_engineer':'Inspect and implement a small real source refactor: export deterministic geometryAt(t) from src/geometry.mjs and use it from src/index.html, preserving the exact existing visual scene and 6-second timing. Run real Node assertions at t=0,2,4,6 and repeated/reversed times, save qa/motion-tests.json. Do not render a video in this role. Return the original animation-build-report.json contract with real source files and actual checks.',
        'composition_engineer':'Read reference/upstream-report.json from the real animation engineer. Do not change the handed-off source. Render it exactly ONCE using python3 tools/request_render.py final (trusted existing host bridge). Do not run tools/render.mjs directly or retry a failed render. Then use real /usr/bin/ffprobe and /usr/bin/ffmpeg to validate out/final.mp4, save qa/composition-probe.json with actual stream metadata and full-decode result. Return original render-report.json contract, actual media files, measured dimensions/fps/duration and honest limitations.',
        'qa_engineer':'Read reference/upstream-report.json from the real composition engineer. Do NOT modify source/audio/video or render another video. Independently run /usr/bin/ffprobe and full /usr/bin/ffmpeg decode, inspect actual frames, test audio PCM peak/duration, frame count, black frames and motion. Save actual evidence JSON/log files in qa. Return original technical-review.json schema with actual evidence_path for every check. Scope is ONLY this isolated 6-second non-narrated geometry/test-tone fixture. Speech/captions/production voice loudness and subjective editorial quality are NOT APPLICABLE and must not be fabricated. All applicable technical checks require real evidence; partial is required for any applicable unmeasured item.'}
    required=role.input_schema['required']
    for name in ROLES:
        schema=registry.get(name).input_schema
        jsonschema.validate({k:inputs[k] for k in schema['required']},schema)
    task=AgentTask(role_id=rid,production_id='codex_restoration_acceptance',objective=objectives[rid],
        input_artifacts=[ArtifactInput(artifact_type=k,data=inputs[k]) for k in required],
        max_output_tokens=4096,timeout=600,allowed_tools=list(role.allowed_tools))
    before={p.relative_to(technical).as_posix():sha(p) for p in (technical/'src').rglob('*') if p.is_file()}
    if index:before.update({'reference/upstream-report.json':sha(technical/'reference/upstream-report.json')})
    with (workspace/'once.lock').open('x'):pass
    atomic_json(workspace/'task.local.json',task.model_dump())
    runtime=AgentRuntime(registry,codex_factory=existing_codex_factory,isolated_technical_acceptance=True)
    result=await runtime.run(task,workspace,allow_codex=True)
    value=runtime.sanitize(result.model_dump());atomic_json(workspace/'result.local.json',value)
    changes=[]
    if index:changes=[name for name,digest in before.items() if not (technical/name).is_file() or sha(technical/name)!=digest]
    professional_verdict=None;report_consistent=True
    if result.status=='completed':
        output=json.loads((workspace/'agents'/task.task_id/'validated-output.json').read_text(encoding='utf8'))
        if rid=='qa_engineer':professional_verdict=output['deliverables']['technical-review.json']['overall']
        if rid=='composition_engineer':
            report=output['deliverables']['render-report.json']
            report_consistent=(report['width']==640 and report['height']==360 and report['fps']==15
                and abs(report['duration']-6)<.01 and report['decode_verified'] is True)
    passed=result.status=='completed' and not changes and report_consistent and (rid!='qa_engineer' or professional_verdict=='pass')
    # Register actual validated role reports and attachments in a separate acceptance store.
    store=CollaborationStore(out/'registry');ids=[]
    try:
        info=out/'registry-info.local.json'
        if info.exists():pid=json.loads(info.read_text())['production_id']
        else:
            pid=store.create('Codex restoration isolated 6s technical role acceptance','manual',6);atomic_json(info,{'production_id':pid})
        artifacts=ArtifactStore(store)
        parents=[]
        if index:parents=json.loads((previous/'receipt.local.json').read_text())['artifact_ids']
        if result.status=='completed' and not changes:
            for a in result.artifacts:
                source=Path(a['path'])
                if sha(source)!=a['sha256']:raise ValueError('Validated output changed')
                kind=source.name if a['kind']=='validated_deliverable' else 'technical_file'
                registered=artifacts.register(pid,source,kind,slot=rid+'/'+source.relative_to(workspace).as_posix(),
                    creator_role=rid,creator_task_id=task.task_id,parents=parents,validated=True)
                ids.append(registered['artifact_id'])
    finally:store.close()
    receipt={'role':rid,'status':'passed' if passed else 'failed','runtime_status':result.status,'error':result.error,
        'model_binding':json.loads((ROOT/'config/production.json').read_text())['model'],'executor':'original WSL App Server',
        'max_turns':1,'usage':result.usage,'elapsed_seconds':result.duration,'cost':'unknown',
        'artifact_ids':ids,'artifact_hashes':[{'name':Path(a['path']).name,'sha256':a['sha256'],'kind':a['kind']} for a in result.artifacts],
        'unauthorized_handoff_changes':changes,'verification_profile':'isolated non-narrated 6s; production QA default unchanged'}
    receipt.update(professional_verdict=professional_verdict,report_matches_measured_spec=report_consistent)
    atomic_json(workspace/'receipt.local.json',receipt);print(json.dumps(receipt,ensure_ascii=False))
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('role',choices=ROLES);args=parser.parse_args()
    asyncio.run(run_role(args.role))
