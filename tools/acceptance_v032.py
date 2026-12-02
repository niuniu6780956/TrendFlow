"""Staged acceptance: prepare actual script before requesting paid synthesis consent."""
import asyncio,json,re
from dataclasses import asdict
from trendflow.config import Settings,ROOT
from trendflow.service import VideoService,save
from trendflow.app_server import CodexAppServerExecutor
from trendflow.voice import VoiceDirector,ElevenLabsProvider

FACTS='''Verified primary-source facts:
1. Neural-network training repeatedly performs many matrix multiply / multiply-accumulate operations, including forward/backward work.
2. CPU also supports parallelism and vector operations; relatively sophisticated cores excel at general-purpose control flow and branching. Never say CPU can only do one thing or is single-core.
3. GPUs emphasize throughput across many parallel operations; sufficiently large matrix work has exploitable parallelism. Modern training GPUs can also have specialized matrix hardware; avoid implying every GPU has the same unit.
4. Memory bandwidth and data movement matter. GPU is not always faster, especially for small or transfer-bound work.
5. CPU and GPU cooperate, rather than CPU becoming obsolete. No invented hardware counts, timing multipliers, benchmark claims or reduced-precision accuracy guarantees.
Sources: https://docs.nvidia.com/deeplearning/performance/dl-performance-getting-started/index.html
https://docs.pytorch.org/tutorials/recipes/recipes/tuning_guide
https://docs.pytorch.org/tutorials/beginner/basics/tensorqs_tutorial.html
'''

async def prepare():
    settings=Settings(model='gpt-6.1-sol',voice_provider='elevenlabs',allow_paid_voice=False,timeout=240)
    service=VideoService(settings)
    tid=service.create_video('为什么 GPU 比 CPU 更适合训练 AI？',duration=45,prepare_only=True)
    p=service.workspace(tid)
    for name in ('.tmp','.cache','.config','.render-results'): (p/name).mkdir(exist_ok=True)
    (p/'requirements/facts.md').write_text(FACTS,encoding='utf8')
    def event(value):
        with (p/'logs/events.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps({'phase':'script','event':value},ensure_ascii=False)+'\n')
    async with CodexAppServerExecutor(settings,p,event).connect() as exe:
        director=VoiceDirector()
        prompt=director.prompt('为什么 GPU 比 CPU 更适合训练 AI？',40)+'\n'+FACTS+'''
Produce ONE continuous natural Chinese narration segment (single TTS request for cohesive delivery), about 145–175 Chinese characters and total <=210 characters including ASCII/punctuation. Aim 34–42 seconds with relaxed conversational delivery. No list-reading, no exaggerated questions, no pronunciation spelling in Chinese instead of CPU/GPU/AI. Introduce CPU and GPU once clearly, use short sentences. Hook with a concrete workload and lead the viewer through why parallel throughput fits training, then CPU cooperation. Do not overstuff all facts. Say English initialisms as separate letters naturally. emotion calm, pace 0.95–1.0, pause_after_ms=0. Return only JSON. Do not create scenes, tools or audio yet.'''
        result=await exe.run(prompt)
        segments=director.parse(result['text'])
        text=''.join(s.text for s in segments)
        if len(segments)!=1 or len(text)>230:raise RuntimeError('Narration exceeded bounded script plan; no synthesis requested')
        save(p/'narration/direction.json',[asdict(s) for s in segments])
        (p/'narration/script.md').write_text(text,encoding='utf8')
        quota_provider=ElevenLabsProvider(ROOT/'.voice-cache')
        try:quota=quota_provider.quota();voice_id=quota_provider.voice_id
        finally:quota_provider.client.close()
        plan={'task_id':tid,'characters':len(text),'chinese_characters':len(re.findall('[\u4e00-\u9fff]',text)),
              'request_count':1,'voice_id':voice_id,'model':'eleven_multilingual_v2','quota_snapshot':quota,
              'maximum_authorization_characters':250,'estimated_seconds':'30–45, verify after actual synthesis',
              'script':text,'automatic_retry':False,'automatic_regeneration':False,'model_usage':result['usage']}
        save(p/'requirements/voice-plan.json',plan)
        state=service.get_task_status(tid);state.update(session_id=result['session_id'],stage='awaiting_voice_authorization');save(p/'task.json',state)
        save(ROOT/'logs/v032-current.json',{'task_id':tid})
        print(json.dumps(plan,ensure_ascii=False,indent=2))

if __name__=='__main__':asyncio.run(prepare())
