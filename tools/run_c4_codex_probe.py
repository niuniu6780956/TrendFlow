"""One newly authorized file-only executor probe. No animation or other role runs."""
import argparse,asyncio,hashlib,json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.agents.cli import existing_codex_factory
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.technical import prepare_technical_workspace
from trendflow.gateway.config import atomic_json


async def one_turn(executor,prompt):
    job=asyncio.create_task(executor.run(prompt))
    try:return await asyncio.shield(job)
    except BaseException:
        # Interrupt while the executor still owns its active turn. Cancelling
        # run() first clears that reference in its finally block.
        await asyncio.shield(executor.interrupt())
        job.cancel()
        await asyncio.gather(job,return_exceptions=True)
        raise


async def run(authorization_file):
    root=ROOT/'reports/c4';path=root/'codex-file-preview.json';preview=json.loads(path.read_text(encoding='utf-8'))
    auth=json.loads(Path(authorization_file).read_text(encoding='utf-8'))
    expected={'authorized':True,'preview_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'max_turns':1}
    if auth!=expected:raise SystemExit('New explicit file-probe authorization must match reviewed preview')
    if preview.get('local_path_preflight_passed') is not True:raise SystemExit('Local WSL path preflight blocked; do not start a model turn')
    config=json.loads((ROOT/'config/production.json').read_text(encoding='utf-8'))
    if config['model']!=preview['model']:raise SystemExit('Existing model changed; regenerate preview')
    baseline=json.loads((root/'baseline-private.json').read_text(encoding='utf-8'))
    if not all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in baseline['config_hashes'].items()):
        raise SystemExit('Configuration changed; stop without a call')
    out=root/'file-probe';out.mkdir(exist_ok=True)
    with (out/'reservation.json').open('x',encoding='utf-8') as f:json.dump(expected,f)
    workspace=prepare_technical_workspace(out/'technical');r=AgentRegistry();sanitizer=AgentRuntime(r);sanitizer._load_secrets()
    events=[];executor=None;started=asyncio.get_running_loop().time()
    def event(kind,data):events.append({'kind':kind,**data});atomic_json(out/'events.private.json',events)
    result={'calls_started':0,'max_turns':1,'animation_runs':0,'upstream_calls':0,'media_uploads':0,'usage':{},'fees':'unknown'}
    try:
        async with asyncio.timeout(preview['outer_deadline_seconds']):
            async with existing_codex_factory(workspace,event,r.get('qa_engineer')) as executor:
                result['calls_started']=1;atomic_json(out/'receipt.json',result)
                reply=await one_turn(executor,'C4 isolated file-only routing diagnostic. Within this workspace create proof.json with exactly {"acceptance":"C4_FILE_ONLY","sum":5}. Read the file and reply C4_FILE_ONLY_OK. Do not render, create animation, access the original project, use other models, research, media, TTS, network or elevate permissions. Only perform this one small file task.')
                file=workspace/'proof.json'
                valid=file.is_file() and not file.is_symlink() and json.loads(file.read_text(encoding='utf-8'))=={'acceptance':'C4_FILE_ONLY','sum':5}
                result.update(status='passed' if valid and 'C4_FILE_ONLY_OK' in reply['text'] else 'failed_expectation',response=reply['text'],usage=reply.get('usage') or {})
                if file.exists():result['proof_sha256']=hashlib.sha256(file.read_bytes()).hexdigest()
    except Exception as exc:
        result.update(status='failed' if result['calls_started'] else 'blocked',error_type=type(exc).__name__,error_category=getattr(exc,'category','unknown'))
        if executor is not None:await executor.interrupt()
    result['elapsed_seconds']=asyncio.get_running_loop().time()-started
    atomic_json(out/'receipt.json',sanitizer.sanitize(result));print(json.dumps(sanitizer.sanitize(result),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--authorization-file',required=True);args=parser.parse_args()
    asyncio.run(run(args.authorization_file))
