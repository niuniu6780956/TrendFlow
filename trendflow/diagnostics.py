"""Ordered live diagnostics; no credentials or paid voice requests."""
import asyncio
import json
from pathlib import Path
import subprocess
import time
from .config import Settings
from .mcp_client import clean_env
from .service import save

def classify(error):
    text = str(error).lower()
    for category,terms in (
        ('workspace_routing',('workspace routing discovery timed out',)),
        ('runtime',('runtime incomplete','code-mode-host','executable is missing')),
        ('sandbox',('sandbox','access is denied','权限','setnamedsecurity')),
        ('authentication',('unauthorized','401','login','authentication')),
        ('quota',('quota','429','rate limit')),
        ('model',('model not found','unsupported model','model_not_found')),
        ('network',('timed out','timeout','connection','dns','stream disconnected')),
        ('render',('ffmpeg','chromium','decode','render'))):
        if any(term in text for term in terms):
            return category
    return 'execution'

def cli_probe(settings,p):
    args=[]
    for value in settings.config_overrides(p):
        args.extend(['-c',value])
    # Only skip implicit document scanning for this text-only diagnostic;
    # keep filesystem/network and command sandbox restrictions intact.
    args+=['-c','project_doc_max_bytes=0','exec','--json','--skip-git-repo-check','Do not call tools or read files. Reply exactly TREND_FLOW_OK.']
    started=time.monotonic()
    proc=subprocess.Popen([settings.binary(),*args],cwd=p,env=clean_env(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    try:
        out,err=proc.communicate(timeout=60)
        (p/'cli.stdout.jsonl').write_bytes(out)
        (p/'cli.stderr.log').write_bytes(err)
        events=[]
        for line in out.splitlines():
            try: events.append(json.loads(line))
            except ValueError: pass
        passed=proc.returncode==0 and b'TREND_FLOW_OK' in out
        return {'passed':passed,'returncode':proc.returncode,'seconds':time.monotonic()-started,'category':None if passed else classify(err.decode(errors='replace')+out.decode(errors='replace')),'usage':[e for e in events if e.get('type')=='turn.completed']}
    except subprocess.TimeoutExpired:
        if __import__('os').name=='nt':
            subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True)
        else: proc.kill()
        out,err=proc.communicate()
        (p/'cli.stdout.jsonl').write_bytes(out)
        (p/'cli.stderr.log').write_bytes(err)
        return {'passed':False,'category':'network','error':'CLI request exceeded 60 seconds; inspect raw events for authentication/model details','seconds':time.monotonic()-started,'usage':None}

if __name__=='__main__':
    s=Settings()
    p=s.root/'logs/v031'
    p.mkdir(parents=True,exist_ok=True)
    report={'version':subprocess.check_output([s.binary(),'--version'],text=True).strip(),'auth':s.verify_auth(),'binary':s.binary()}
    save(p/'diagnostics.json',report)
    report['cli']=cli_probe(s,p)
    save(p/'diagnostics.json',report)
    print(json.dumps(report,ensure_ascii=False,indent=2))
