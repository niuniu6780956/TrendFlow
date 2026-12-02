"""Real staged App Server acceptance probe, never a fake backend."""
import asyncio
import json
import shutil
from pathlib import Path
from trendflow.app_server import CodexAppServerExecutor
from trendflow.config import Settings
from trendflow.diagnostics import classify
from trendflow.service import save

class TextSettings(Settings):
    def policy(self,p):
        result=super().policy(p)
        result['project_doc_max_bytes']=0
        return result

async def main():
    p=Settings().root/'logs/v031/app-probe'
    (p/'logs').mkdir(parents=True,exist_ok=True)
    report={}
    def event(e):
        with (p/'logs/events.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(e,ensure_ascii=False)+'\n')
    def record(name,value):
        report[name]=value;save(p/'report.json',report);print(name,json.dumps(value,ensure_ascii=False),flush=True)
    session=None
    try:
        async with CodexAppServerExecutor(TextSettings(timeout=75),p,event).connect() as exe:
            record('handshake',{'passed':True})
            first=await exe.run('Do not access tools or files. Remember QUANTUM_DOT. Reply with QUANTUM_DOT only.')
            session=first['session_id']
            record('text',{'passed':'QUANTUM_DOT' in first['text'],**first})
            second=await exe.run('Do not use tools. Repeat the word I asked you to remember.')
            record('multi_turn',{'passed':'QUANTUM_DOT' in second['text'],**second})
        async with CodexAppServerExecutor(TextSettings(timeout=75),p,event).connect() as exe:
            resumed=await exe.run('Do not use tools. Repeat the word I originally asked you to remember.',session)
            record('resume',{'passed':'QUANTUM_DOT' in resumed['text'] and resumed['session_id']==session,**resumed})
    except Exception as exc:
        record('text_error',{'passed':False,'category':classify(exc),'error':str(exc)})
    skill=Settings().skill_path()
    if not (p/'skill').exists(): shutil.copytree(skill,p/'skill',ignore=shutil.ignore_patterns('node_modules','.git'))
    try:
        async with CodexAppServerExecutor(Settings(timeout=90),p,event).connect() as exe:
            result=await exe.run('Within this workspace only, create proof.txt with exactly APP_SERVER_FILE_OK. Do not access other directories. Use the sandbox; do not request elevated permissions.')
            valid=(p/'proof.txt').is_file() and (p/'proof.txt').read_text().strip()=='APP_SERVER_FILE_OK'
            record('file_creation',{'passed':valid,**result})
            if valid:
                result=await exe.run('Read skill/SKILL.md and skill/references/stack.md in this workspace. Write skill-proof.txt identifying the deterministic render(t) contract and READY flag. Do not access any external skill or project.')
                record('skill',{'passed':(p/'skill-proof.txt').is_file(),**result})
            else: record('skill',{'passed':False,'blocked_by':'file creation failed'})
    except Exception as exc:
        record('file_creation',{'passed':False,'category':classify(exc),'error':str(exc)})
        record('skill',{'passed':False,'blocked_by':'restricted filesystem initialization'})
    # Environmental evaluation only, no automatic OS installation or ACL edits.
    import subprocess
    wsl=subprocess.run(['wsl','--status'],capture_output=True,timeout=20)
    record('wsl',{'returncode':wsl.returncode,'available':wsl.returncode==0,'note':'No distribution installed or configured by TrendFlow'})

if __name__=='__main__': asyncio.run(main())
