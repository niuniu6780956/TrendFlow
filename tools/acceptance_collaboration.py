"""Explicit offline 24-role teamwork acceptance; zero real model/network/voice requests."""
import asyncio
import json
from pathlib import Path
import subprocess
import wave
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.agents.fixtures import fixture
from trendflow.gateway.config import atomic_json
from trendflow.collaboration import CollaborationStore,Scheduler
from trendflow.collaboration.artifacts import ArtifactStore
from trendflow.collaboration.mock import MockRuntime
from trendflow.collaboration.models import Concurrency
from trendflow.collaboration.planning import install_plan
from trendflow.collaboration.templates import standard_plan


def mock_seeds(store,registry,pid,*,media=True):
    artifacts=ArtifactStore(store);folder=store.root/'mock-fixtures'/pid;folder.mkdir(parents=True)
    values={};schemas={}
    for role in registry.roles.values():
        _,inputs,_=fixture(role)
        for kind,value in inputs.items():
            if kind in ('image','audio','video'):continue
            values.setdefault(kind,value);schemas[kind]=role.input_schema['properties'][kind]
    seeds={}
    for kind,value in values.items():
        path=folder/(kind+'.json');atomic_json(path,value)
        seeds[kind]=artifacts.register(pid,path,kind,slot='fixture/'+kind,schema=schemas[kind],evidence_source='mock')['artifact_id']
    if media:
        from PIL import Image
        import imageio_ffmpeg
        image=folder/'test.png';Image.new('RGB',(64,64),'red').save(image)
        audio=folder/'test.wav'
        with wave.open(str(audio),'wb') as wav:
            wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(8000);wav.writeframes(b'\0\0'*4000)
        video=folder/'test.mp4'
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-f','lavfi','-i',
            'color=c=red:s=64x64:r=10:d=0.5','-i',str(audio),'-shortest','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(video)],
            check=True,capture_output=True,timeout=20)
        for kind,path in [('image',image),('audio',audio),('video',video)]:
            seeds[kind]=artifacts.register(pid,path,kind,slot='fixture/'+kind,evidence_source='mock')['artifact_id']
    return seeds


def authorize_mock(scheduler,pid):
    assert scheduler.runtime.source=='mock'
    all_media=[a['artifact_id'] for a in scheduler.store.artifacts(pid) if a['artifact_type'] in ('image','audio','video')]
    from trendflow.creative_style import reference_images
    from trendflow.collaboration.artifacts import file_hash
    refs=[file_hash(p) for p in reference_images(scheduler.registry.root)]
    for row in scheduler.store.tasks(pid):
        if row['status'] in ('completed','failed','cancelled','interrupted','running'):continue
        tid=row['spec']['task_id']
        scheduler.authorize(pid,tid,scheduler.preview(pid,tid),paid=True,codex=True,media_ids=all_media,reference_hashes=refs)


async def complete_mock(scheduler,pid):
    assert scheduler.runtime.source=='mock'
    for _ in range(15):
        state=await scheduler.run(pid)
        changes=0
        for row in scheduler.store.tasks(pid):
            if row['status']=='awaiting_authorization' and str(row.get('reason','')).startswith('APPROVAL_REQUIRED:'):
                gate=row['reason'].split(':',1)[1];tid=row['spec']['task_id']
                scheduler.approve(pid,gate,tid,scheduler.inputs_signature(pid,tid)[0]);changes+=1
        if state['status']=='awaiting_final_approval':
            scheduler.approve(pid,'final','*',scheduler.inputs_signature(pid,'*')[0]);changes+=1
        if state['status']=='completed':return state
        if not changes:return state
    raise RuntimeError('Mock acceptance did not converge within bounded manual gates')


def main():
    out=ROOT/'reports/collaboration';out.mkdir(parents=True,exist_ok=True)
    store=CollaborationStore(out/'mock-state');registry=AgentRegistry()
    try:
        pid=store.create('MOCK：24岗位离线结构化交接，不代表真实协作专业能力','mock')
        seeds=mock_seeds(store,registry,pid)
        plan=standard_plan(registry,pid,seeds,mock=True)
        install_plan(store,registry,ArtifactStore(store),pid,plan)
        runtime=MockRuntime(registry);scheduler=Scheduler(store,runtime,limits=Concurrency(min_available_memory_mib=0))
        authorize_mock(scheduler,pid)
        state=asyncio.run(complete_mock(scheduler,pid))
        report={'evidence_source':'mock','real_model_requests':0,'real_media_uploads':0,'real_codex_turns':0,
            'production':state,'tasks':store.tasks(pid),'events':store.events(pid,limit=10000),
            'attempts':store.attempts(pid),'peak_mock_tasks':runtime.peak,'distinct_roles':len(set(t.role_id for t in runtime.calls)),
            'note':'25 logical tasks cover 24 roles; chief director is reused for final decision. All role outputs, Codex execution and host media measurements in role outputs are synthetic.'}
        atomic_json(out/'mock-report.json',report)
        print(json.dumps({'status':state['status'],'tasks':len(report['tasks']),'distinct_roles':report['distinct_roles'],
            'attempts':len(report['attempts']),'real_model_requests':0,'report':str(out/'mock-report.json')},ensure_ascii=False))
        if state['status']!='completed':
            print(json.dumps([{'task':t['spec']['task_id'],'status':t['status'],'reason':t.get('reason')} for t in report['tasks'] if t['status']!='completed'],ensure_ascii=False))
            raise SystemExit(1)
    finally:store.close()


if __name__=='__main__':main()
