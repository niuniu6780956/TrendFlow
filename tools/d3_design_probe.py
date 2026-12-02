"""One bounded App Server design check; preserve network errors, no fallback model."""
import asyncio,json
from pathlib import Path
from trendflow.config import ROOT,Settings
from trendflow.service import save,now
from trendflow.music.engine import read
from trendflow.app_server import CodexAppServerExecutor
from trendflow.creative import CreativeDirector


async def main():
    p=Path(read(ROOT/'output/TrendFlow-Opening-V0.5.3/current.json')['workspace'])
    def event(payload):
        with (p/'logs/design-events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'time':now(),'event':payload},ensure_ascii=False)+'\n')
    try:
        async with CodexAppServerExecutor(Settings(model='gpt-6.1-sol',timeout=45),p,event).connect() as exe:
            answer=await exe.run(CreativeDirector().prompt('AI看对图，为何仍答错？AutoFA失败分析')+'\nNo tools. Return concise JSON with three structure concepts, selected one, a hook sentence and a spatial layout recommendation. Existing D2 suspense music remains fixed. No audio request or research required. Only author a creative plan, no full video yet.')
        save(p/'requirements/creative-model.json',answer);print('App Server design succeeded')
    except Exception as exc:save(p/'qa/app-server-design-error.json',{'category':getattr(exc,'category','runtime'),'error_type':type(exc).__name__,'message':str(exc),'sandbox_relaxed':False,'paid_api_fallback':False});print('App Server design unavailable; recorded actual error')


if __name__=='__main__':asyncio.run(main())
