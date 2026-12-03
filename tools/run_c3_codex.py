"""Execute the explicitly authorized C3 plan once; no production scheduler or retries."""
import asyncio,hashlib,json,math,shutil,struct,wave
from pathlib import Path
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry,AgentTask
from trendflow.agents.cli import existing_codex_factory
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.technical import prepare_technical_workspace
from trendflow.gateway.config import atomic_json


def seed(root):
    prepare_technical_workspace(root)
    for name,text in {'requirements/brief.md':'C3 technical acceptance:6 seconds, 640x360,15fps; no production content.',
        'narration/script.md':'No narration; local synthetic test tone only.',
        'storyboard/shots.md':'0-2 circle moves;2-4 square enters;4-6 exchange; continuous deterministic motion.',
        'qa/review_log.md':'Technical test pending. No subjective final-film acceptance asserted.'}.items():
        p=root/name
        if not p.exists():p.write_text(text,encoding='utf-8')
    if not (root/'audio/final.wav').exists():
        with wave.open(str(root/'audio/final.wav'),'wb') as audio:
            audio.setparams((1,2,48000,0,'NONE','not compressed'))
            audio.writeframes(b''.join(struct.pack('<h',int(1400*math.sin(i*2*math.pi*330/48000))) for i in range(6*48000)))
    shutil.copyfile(ROOT/'reports/c3/codex/scene.json',root/'reference/scene.json')


async def execute():
    out=ROOT/'reports/c3/codex';plan=json.loads((out/'authorization-preview.json').read_text(encoding='utf-8'))
    with (out/'execution-reservation.json').open('x',encoding='utf-8') as f:
        json.dump({'user_authorized':True,'max_turns':3,'one_per_role':True,'automatic_retries':0},f)
    registry=AgentRegistry();runtime=AgentRuntime(registry,codex_factory=existing_codex_factory);results=[];previous=None;blocked=False
    for entry in plan['calls']:
        rid=entry['role'];path=out/(rid+'.task.json');assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['task_sha256']
        if blocked:
            results.append({'role':rid,'status':'skipped_prerequisite','model_turns':0});continue
        workspace=out/rid;workspace.mkdir(exist_ok=True);technical=workspace/'technical'
        if previous:
            for p in previous.rglob('*'):
                if p.is_symlink() or not p.resolve().is_relative_to(previous.resolve()):raise ValueError('Untrusted prior workspace path')
            shutil.copytree(previous,technical,ignore=shutil.ignore_patterns('skill','AGENTS.md','.tmp','.cache','.config','.render-requests','.render-results'),dirs_exist_ok=True)
        seed(technical)
        task=AgentTask.model_validate(json.loads(path.read_text(encoding='utf-8')))
        result=await runtime.run(task,workspace,allow_codex=True)
        value=runtime.sanitize(result.model_dump());atomic_json(out/(rid+'.result.json'),value)
        folder=workspace/'agents'/task.task_id;receipt=folder/'attempt.json'
        calls=json.loads(receipt.read_text(encoding='utf-8')).get('calls_started',0) if receipt.exists() else 0
        row={'role':rid,'status':result.status,'duration':result.duration,'usage':result.usage,'error':result.error,
            'calls_started':calls,'model':entry['model'],'executor':'existing App Server/WSL2',
            'validation':result.validation_result,'artifact_hashes':[{'name':Path(a['path']).name,'sha256':a['sha256']} for a in result.artifacts]}
        results.append(row);atomic_json(out/'results.json',results);print(json.dumps(row,ensure_ascii=False),flush=True)
        if result.status!='completed':blocked=True
        previous=technical
    atomic_json(out/'results.json',results)


if __name__=='__main__':asyncio.run(execute())
