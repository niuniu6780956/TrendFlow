"""Real restricted Linux App Server + copied Skill + multi-turn resume probe."""
import asyncio,json,shutil
from pathlib import Path
from trendflow.config import Settings
from trendflow.app_server import CodexAppServerExecutor
from trendflow.service import save
from trendflow.diagnostics import classify

async def main():
    settings=Settings(execution_environment='wsl',voice_provider='none',model='gpt-6.1-sol',timeout=180)
    p=settings.root/'logs/wsl-app-probe';(p/'logs').mkdir(parents=True,exist_ok=True)
    for folder in ('.tmp','.cache','.config','tools','reference','requirements','narration','audio','.render-results'):
        (p/folder).mkdir(exist_ok=True)
    if not (p/'skill').exists(): shutil.copytree(settings.skill_path(),p/'skill',ignore=shutil.ignore_patterns('node_modules','.git'))
    report={}
    def event(value):
        with (p/'logs/events.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(value,ensure_ascii=False)+'\n')
    try:
        settings.verify_auth()
        async with CodexAppServerExecutor(settings,p,event).connect() as exe:
            result=await exe.run('Read only the copied skill/SKILL.md and skill/references/stack.md in this workspace. Create proof.txt containing LINUX_SKILL_OK and a short explanation of deterministic render(t) and READY. Do not access any other project or change sandbox permissions.')
            report['create']={'passed':(p/'proof.txt').is_file() and 'LINUX_SKILL_OK' in (p/'proof.txt').read_text(encoding='utf8'),**result}
            if not report['create']['passed']: raise RuntimeError('Codex returned without generating proof.txt; see actual tool events')
            result=await exe.run('Update proof.txt by appending REVISION_OK on a new line. Preserve the previous explanation.')
            report['revise']={'passed':'REVISION_OK' in (p/'proof.txt').read_text(encoding='utf8'),**result}
            sid=result['session_id']
        async with CodexAppServerExecutor(settings,p,event).connect() as exe:
            result=await exe.run('Append RESUME_OK to proof.txt. Preserve its existing content.',sid)
            report['resume']={'passed':'RESUME_OK' in (p/'proof.txt').read_text(encoding='utf8'),**result}
    except Exception as exc:
        report['error']={'category':classify(exc),'message':str(exc)}
    save(p/'report.json',report)
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':asyncio.run(main())
