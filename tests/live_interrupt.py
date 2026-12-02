import asyncio
import json
from pathlib import Path
from trendflow.app_server import CodexAppServerExecutor
from trendflow.config import Settings
from trendflow.service import save

class TextSettings(Settings):
    def policy(self,p):
        values=super().policy(p);values['project_doc_max_bytes']=0
        return values

async def main():
    p=Settings().root/'logs/v031/interrupt-probe';p.mkdir(parents=True,exist_ok=True)
    started=asyncio.Event();events=[]
    def event(value):
        events.append(value)
        if value.get('method')=='turn/started': started.set()
    async with CodexAppServerExecutor(TextSettings(timeout=30),p,event).connect() as exe:
        task=asyncio.create_task(exe.run('Do not use tools or files. Write a detailed 1500-word explanation of quantum dots, continuously, with no outline.'))
        await asyncio.wait_for(started.wait(),20)
        await asyncio.sleep(.2)
        await exe.interrupt()
        try: await task
        except Exception: pass
    turns=[e['params']['turn'] for e in events if e.get('method')=='turn/completed']
    report={'passed':any(t.get('status')=='interrupted' for t in turns),'turns':turns,'events':events}
    save(p/'report.json',report)
    print(json.dumps({'passed':report['passed'],'statuses':[t['status'] for t in turns]},ensure_ascii=False))

if __name__=='__main__': asyncio.run(main())
