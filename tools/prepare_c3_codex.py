"""Prepare isolated 6-second technical fixtures and a reviewed call plan, never run Codex."""
import hashlib,json
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.agents.fixtures import fixture
from trendflow.gateway.config import atomic_json


def main():
    registry=AgentRegistry();directory=ROOT/'reports/c3/codex';directory.mkdir(parents=True,exist_ok=True)
    config=json.loads((ROOT/'config/production.json').read_text(encoding='utf-8'))
    scene={'topic':'C3 sandbox acceptance: moving yellow circle and blue square on warm light background',
        'duration_seconds':6,'width':640,'height':360,'fps':15,'narration':'none','music':'none',
        'sound':'local quiet synthetic tone only, no paid TTS','model_generated_assets':'HTML/Canvas source only',
        'timeline':['0-2s yellow circle moves left to center','2-4s blue square enters right','4-6s shapes exchange positions continuously'],
        'quality_scope':'technical test; no original production content or creative final acceptance'}
    plan=[]
    for rid in ('animation_engineer','composition_engineer','qa_engineer'):
        role=registry.get(rid);task,inputs,_=fixture(role)
        inputs['brief'].update(topic=scene['topic'],duration_seconds=6)
        inputs['technical_spec'].update(width=640,height=360,fps=15,duration=6)
        if 'shots' in inputs:inputs['shots'][0].update(end=6,subject='circle and square',screen_text='C3 TEST')
        if 'speech_timeline' in inputs:inputs['speech_timeline']={'duration':6,'segments':[]}
        for item in task.input_artifacts:item.data=inputs[item.artifact_type]
        task.objective=f'C.3独立技术验收，仅{rid}，6秒640x360@15fps，禁止原生产任务和上游。严格按提供的scene.json执行；真实生成/检查工作区文件，不得虚构渲染或检测。返回原岗位JSON。'
        task.max_output_tokens=4096;task.timeout=600
        atomic_json(directory/(rid+'.task.json'),task.model_dump())
        plan.append({'role':rid,'alias':'existing_codex','model':config['model'],'executor':'existing App Server / WSL2',
            'max_turns':1,'requested_output_tokens':4096,'output_limit':'advisory only; SDK has no max_tokens enforcement',
            'task_deadline_seconds':600,'task_sha256':hashlib.sha256((directory/(rid+'.task.json')).read_bytes()).hexdigest()})
    atomic_json(directory/'scene.json',scene)
    proposal={'authorization_granted':False,'plan_only':True,'calls':plan,'max_model_turns':3,'requested_output_tokens_total':12288,
        'fees':'unknown; ChatGPT Codex official login; actual token accounting only, no fixed billing cap',
        'no_retries':True,'fallbacks':False,'media_uploads':0,'production_tasks':0,'extra_network_or_filesystem_permissions':False,
        'execution_order':['animation_engineer','composition_engineer','qa_engineer'],
        'failure_policy':'One attempt each; failed prerequisite skips dependent real tasks. No regeneration/retry. Preserve all receipts.',
        'scene':scene,'success_criteria':['real thread and single completed turn','source files exist, not model claims only',
            'real Chrome/Playwright/FFmpeg render','6s 640x360 15fps media full decode and frames checked','QA files and host verification retained'],
        'note':'Renderer/local technical checks are authorized by user C3. No media upload or other API. This plan is not execution authorization.'}
    atomic_json(directory/'authorization-preview.json',proposal)
    print(json.dumps({'prepared':True,'calls_max':3,'model':config['model'],'requested_output_total':12288,'real_calls':0},ensure_ascii=False))


if __name__=='__main__':main()
