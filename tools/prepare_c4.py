"""C4 offline diagnosis, retained-response replay and non-authorizing previews."""
import asyncio,base64,hashlib,json,subprocess,wave
from pathlib import Path
from types import SimpleNamespace
import httpx,jsonschema
from trendflow.config import ROOT,Settings
from trendflow.app_server import sdk_env
from trendflow.agents import AgentRegistry
from trendflow.gateway.config import Registry,atomic_json
from trendflow.gateway.types import Request
from trendflow.gateway.provider import HTTPModelProvider
from trendflow.gateway.adapters import payload
from trendflow.gateway.structured import gemini_json
from trendflow.wsl_runtime import linux_path,sdk_args,command
from tools.prepare_c3_media import contract,validate_answer


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_wsl_paths(settings,mapped):
    script='import os,json; p='+repr(mapped)+'; print(json.dumps({"cwd_exists":os.path.isdir(p),"narration_exists":os.path.isdir(p+"/narration"),"skill_exists":os.path.isfile(p+"/skill/motion-showreel/SKILL.md")}))'
    try:
        result=command(settings,['/usr/bin/python3','-c',script],timeout=20)
        if result.returncode:return {'status':'failed','returncode':result.returncode}
        return {'status':'checked',**json.loads(result.stdout)}
    except subprocess.TimeoutExpired:return {'status':'timeout','timeout_seconds':20,'path_validity':'unknown; local read-only WSL command did not finish'}


async def replay(root):
    results=[];r=Registry(ROOT/'config');isolated=root/'isolated-gateway';isolated.mkdir(exist_ok=True)
    for kind,rows in [('models',r.models),('providers',r.providers)]:atomic_json(isolated/(kind+'.yaml'),{kind:[v.model_dump() for v in rows.values()]})
    r=Registry(isolated)
    for kind in ('images','video'):
        file=ROOT/f'reports/c3/media/{kind}.response.private.json';retained=json.loads(file.read_text(encoding='utf-8'));body=json.loads(retained['body'])
        text=''.join(p.get('text','') for p in body['candidates'][0]['content']['parts'] if not p.get('thought'))
        request=Request.model_validate(json.loads((ROOT/f'reports/c3/media/{kind}.request.private.json').read_text(encoding='utf-8')))
        request.allow_paid=True;request.allow_media=True
        def fake(req):return httpx.Response(retained['http_status'],content=retained['body'].encode())
        provider=HTTPModelProvider(r,'gemini_media',transport=httpx.MockTransport(fake),vault=SimpleNamespace(get=lambda _: 'offline-replay-placeholder'))
        answer=await provider.generate(request)
        assert answer.text==text and validate_answer(kind,answer.structured)
        original=json.loads((ROOT/f'reports/c3/media/{kind}.acceptance.json').read_text(encoding='utf-8'))
        results.append({'kind':kind,'original_gateway_status':original['status'],'original_error':original['error'],
            'original_receipt_sha256':digest(ROOT/f'reports/c3/media/{kind}.acceptance.json'),
            'retained_response_sha256':digest(file),'raw_body_sha256':retained['sha256'],
            'raw_text_unchanged':answer.text==text,'new_offline_parse':'passed','original_schema_passed':True,
            'known_answer_passed':True,'answer':answer.structured,'replayed_usage_historical_only':{k:v for k,v in answer.usage.items() if k!='elapsed_seconds'},
            'offline_replay_elapsed_seconds':answer.usage.get('elapsed_seconds'),
            'new_model_requests':0,'production_capability_state_written':False})
    atomic_json(root/'gemini-replay.json',{'evidence_source':'historical real response replay via MockTransport; not new inference','rows':results})


def codex_diagnosis(root):
    config=json.loads((ROOT/'config/production.json').read_text(encoding='utf-8'))
    settings=Settings(model=config['model'],voice_provider='none')
    workspace=ROOT/'reports/c3/codex/animation_engineer/technical'
    existing=list((workspace.parent/'agents').glob('*/events.jsonl'));assert len(existing)==1
    events=[json.loads(l) for l in existing[0].read_text(encoding='utf-8').splitlines()]
    sessions=sorted({e['session_id'] for e in events if e.get('session_id')});turns=sorted({e['active_turn_id'] for e in events if e.get('active_turn_id')})
    assert len(sessions)==len(turns)==1
    mapped=linux_path(workspace)
    paths=check_wsl_paths(settings,mapped)
    policy=settings.policy(workspace);fs=policy['permissions']['trendflow']['filesystem']
    assert fs[':root']=='deny' and fs[mapped]=='write' and fs[mapped+'/skill']=='read' and not policy['permissions']['trendflow']['network']['enabled']
    args=sdk_args(settings,workspace);assert args[:5]==('wsl.exe','--distribution','Ubuntu-24.04','--user','trendflow') and mapped in args
    report={'session_ids':sessions,'turn_ids':turns,'event_file_sha256':digest(existing[0]),'events':len(events),
        'error_event_count':sum(e.get('method')=='error' for e in events),'session_terminal_error':'workspace routing discovery timed out',
        'source':'reports/c3/codex/session-diagnostics-private.txt, filtered own session task_complete event',
        'old_missing_mount_parent':'fixed in C3; real thread and turn were created','current_wsl_path_checks':paths,
        'launch':'wsl.exe --distribution Ubuntu-24.04 --user trendflow --cd <mapped technical workspace> --exec existing official Codex app-server --listen stdio://',
        'requested_model':settings.model,'sdk':'openai-codex==0.169.1','sdk_thread_cwd_matches_wsl_launch_cwd':True,
        'sdk_client_metadata_version':'0.5.0 (existing literal metadata; not proof of routing cause)',
        'policy_sha256':hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest(),
        'credential_environment_values_cleared':all(not value for name,value in sdk_env().items() if any(part in name.upper() for part in ('KEY','TOKEN','SECRET','PASSWORD'))),
        'credential_values_in_report':False,
        'local_workspace_root_cause':'not established; directory and mapping checks pass, but not a full routing reproduction',
        'sdk_root_cause':'unknown; offline serialization checks pass; server session also records timeout',
        'remote_routing_root_cause':'unknown; no remote trace or new request authorized',
        'minimal_change':'Preserve workspace_routing error category in new host receipts, no auth/model/path/network policy change',
        'model_requests_this_round':0,'app_server_threads_started_this_round':0}
    atomic_json(root/'codex-diagnosis.json',report)
    preview={'authorization_granted':False,'model':settings.model,'executor':'existing App Server / official ChatGPT auth / WSL2',
        'local_path_preflight_passed':paths.get('status')=='checked' and all(paths.get(k) is True for k in ('cwd_exists','narration_exists','skill_exists')),
        'max_new_threads':1,'max_model_turns':1,'task':'Create proof.json exactly {"acceptance":"C4_FILE_ONLY","sum":5}; read it and return C4_FILE_ONLY_OK',
        'workspace':'fresh isolated workspace, safe mount parents and existing read-only skill staged; outside original production',
        'suggested_output_tokens':1024,'output_tokens_enforceable':False,'outer_deadline_seconds':90,'handshake_timeout_seconds':45,
        'timeout_behavior':'interrupt and stop; no retry/fallback or automatic animation',
        'fees':'unknown; request/advisory output limit is not billing cap',
        'success':['real completed turn','actual proof.json read by host','exact JSON object and returned marker','receipt and usage retained'],
        'later_steps_blocked_until_file_success':['separate 6-second animation preview/authorization','composition_engineer','qa_engineer'],
        'real_requests_this_round':0,'media_uploads':0,
        'executable_command':'.venv\\Scripts\\python.exe -m tools.run_c4_codex_probe --authorization-file reports/c4/codex-file-authorization.NEW.json',
        'authorization_file_status':'not generated; requires new explicit user authorization and exact preview SHA256; C3 permission not reused'}
    preview['execution_ready_after_new_authorization']=preview['local_path_preflight_passed']
    atomic_json(root/'codex-file-preview.json',preview)


def media_preview(root):
    r=Registry(ROOT/'config');m=r.models['gemini_media'];p=r.providers[m.provider];protocol=m.protocol or p.protocol
    old=ROOT/'reports/c3/media';manifest=json.loads((old/'authorization-preview.json').read_text(encoding='utf-8'))
    requests=[]
    for kind,budget in [('audio',256),('audio_video_joint',512)]:
        row=next(v for v in manifest['fixtures'] if v['kind']==kind);path=old/row['file'];assert digest(path)==row['sha256']
        if kind=='audio':
            expected,schema=contract(kind)
            prompt='Listen to the whole 6s recording. Return all JSON fields: spoken_number (integer), high_beep_seconds, low_beeps_seconds (array), silence_start_seconds. Report the true beginning of final continuous silence, not just the final second. No markdown, no extra prose.'
        else:
            expected={'spoken_number':7,'speech':{'color':'red','shape':'circle','position':'left'},'single_beep':{'color':'blue','shape':'square','position':'right'},'double_beep':{'color':'green','shape':'triangle','position':'center'}}
            item={'type':'object','additionalProperties':False,'properties':{key:{'type':'string'} for key in ('color','shape','position')},'required':['color','shape','position']}
            schema={'type':'object','additionalProperties':False,'properties':{'spoken_number':{'type':'integer'},'speech':item,'single_beep':item,'double_beep':item},'required':list(expected)}
            prompt='Watch AND listen to this complete video. Return spoken_number and speech/single_beep/double_beep objects. Every object MUST separately contain color, shape, position (left/right/center). Use English lower-case color and shape names; do not omit color, do not return shape-only strings. No markdown or explanation.'
        jsonschema.validate(expected,schema)
        data=path.read_bytes();request=Request(messages=[{'role':'user','content':[{'text':prompt},{'inlineData':{'mimeType':row['mime'],'data':base64.b64encode(data).decode()}}]}],schema=schema,max_tokens=budget,read_timeout=60)
        copied=request.model_copy(deep=True)
        if m.prompt_json:
            copied.schema_=None;copied.messages.append({'role':'user','content':'Return only JSON matching this schema: '+json.dumps(schema)})
        wire=payload(protocol,m.model_id,copied,m.parameters,p.custom)
        inline=wire['contents'][0]['parts'][1]['inlineData'];assert base64.b64decode(inline['data'])==data and inline['mimeType']==row['mime']
        requests.append({'kind':kind,'max_calls':1,'output_parameter':budget,'mime':row['mime'],'file':row['file'],'sha256':row['sha256'],'bytes':len(data),'prompt':prompt,'schema':schema,'expected':expected,'timestamp_tolerance_seconds':.5,'upload_mode':'inlineData base64, complete original file','serialized_payload_sha256':hashlib.sha256(json.dumps(wire,sort_keys=True).encode()).hexdigest()})
        atomic_json(root/(kind+'.request.private.json'),request.model_dump(by_alias=True))
    audio=old/'events.wav'
    with wave.open(str(audio),'rb') as stream:
        frames=stream.getnframes();rate=stream.getframerate();channels=stream.getnchannels();bits=stream.getsampwidth()*8;pcm=stream.readframes(frames)
    assert frames/rate==6 and channels==1 and bits==16
    last=__import__('array').array('h');last.frombytes(pcm);last_nonzero=max(i for i,x in enumerate(last) if x)
    assert abs((last_nonzero+1)/rate-4.3)<.01
    err=json.loads((old/'audio.response.private.json').read_text(encoding='utf-8'));body=json.loads(err['body'])
    audio_report={'previous_http_status':err['http_status'],'previous_error':body,'response_sha256':err['sha256'],
        'WAV':{'seconds':6,'sample_rate':rate,'channels':channels,'sample_bits':bits,'mime':'audio/wav','sha256':digest(audio)},
        'last_nonzero_seconds':(last_nonzero+1)/rate,'final_silence_expected_start':4.3,
        'request_format':'Gemini native inlineData mimeType/data; base64 decodes to complete WAV, request validation passes locally',
        '502_root_cause':'unknown; upstream temporarily unavailable error, not evidence of invalid MIME or permanent audio non-support',
        'previous_joint_result':'shape association correct, color omitted; prior prompt did not explicitly name color/position subfields',
        'new_joint_mapping':'required nested color, shape, position fields; existing known-answer constraints retained and made explicit',
        'real_requests_this_round':0}
    atomic_json(root/'audio-diagnosis.json',audio_report)
    atomic_json(root/'media-retest-preview.json',{'authorization_granted':False,'alias':'gemini_media','model_id':m.model_id,'provider':m.provider,'protocol':protocol,
        'binding_fingerprint':r.fingerprint(m.alias,protocol),'max_calls':2,'output_parameter_total':768,'requests':requests,'read_timeout_seconds':request.read_timeout,
        'total_per_request_deadline_candidate_seconds':90,'fees':'unknown; media/input billed separately; failures may be charged',
        'automatic_retries':0,'fallbacks':0,'production_capability_gate_update':False,
        'optional_image_video_retest':'not included in these two calls; historical replay first. Separate authorization needed for any fresh strict end-to-end image/video request.',
        'command':'prepare only; no execution command or grant until user authorizes exact two-request preview','uploads_this_round':0})


def main():
    out=ROOT/'reports/c4';out.mkdir(exist_ok=True)
    codex_diagnosis(out);media_preview(out);asyncio.run(replay(out))
    print(json.dumps({'offline_diagnosis':True,'historical_replays':2,'new_model_calls':0,'new_uploads':0,'codex_turns':0,'previews':'one file-only Codex turn; two Gemini media requests, neither authorized'},ensure_ascii=False))


if __name__=='__main__':main()
