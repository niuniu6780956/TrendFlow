"""One-click lifecycle for a loopback-only Studio, never the model executor."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import webbrowser
from ..config import ROOT
from ..gateway.config import atomic_json


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['start','serve','stop','status']);parser.add_argument('--port',type=int,default=8855);parser.add_argument('--no-browser',action='store_true');parser.add_argument('--creative-root');args=parser.parse_args()
    data=ROOT/'data/studio';data.mkdir(parents=True,exist_ok=True);marker=data/'server.local.json'
    import psutil
    def running():
        if not marker.is_file():return None
        try:
            value=json.loads(marker.read_text(encoding='utf8'))
            p=psutil.Process(value['pid']);cmd=p.cmdline()
            if 'trendflow.workbench.server' in cmd and 'serve' in cmd and abs(p.create_time()-value['created'])<.01:return value
        except (psutil.Error,KeyError,ValueError,OSError):pass
        return None
    if args.action=='serve':
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(creative_root=args.creative_root),host='127.0.0.1',port=args.port,access_log=False,log_level='warning',timeout_graceful_shutdown=5)
        return
    current=running()
    if args.action=='status':print(json.dumps(current or {'status':'stopped'}));return
    if args.action=='stop':
        if current:
            process=psutil.Process(current['pid'])
            try:process.terminate();process.wait(timeout=15)
            except psutil.NoSuchProcess:pass
        marker.unlink(missing_ok=True);print('Studio Web stopped; independent production workers were not cancelled.');return
    if not 1024<=args.port<=65535:raise ValueError('Choose an unprivileged local port')
    if not (ROOT/'frontend/dist/index.html').is_file():raise ValueError('Run scripts/setup-studio.ps1 to build the frontend first')
    url='http://127.0.0.1:'+str(args.port)
    if current:
        url=current['url'];print(url)
        if not args.no_browser:webbrowser.open(url)
        return
    import socket
    with socket.socket() as sock:sock.bind(('127.0.0.1',args.port))
    command=[sys.executable,'-m','trendflow.workbench.server','serve','--port',str(args.port)]
    if args.creative_root:command+=['--creative-root',args.creative_root]
    with (data/'web.local.log').open('ab') as log:
        process=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env={**os.environ,'PYTHONUTF8':'1'})
    atomic_json(marker,{'pid':process.pid,'created':psutil.Process(process.pid).create_time(),'url':url})
    import urllib.request
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(40):
        if process.poll() is not None:raise RuntimeError('Local web process exited; inspect private data/studio/web.local.log')
        try:
            with opener.open(url+'/api/session',timeout=2) as response:
                if response.status==200:break
        except OSError:time.sleep(.5)
    else:raise RuntimeError('Local web startup not confirmed')
    print(url)
    if not args.no_browser:webbrowser.open(url)


if __name__=='__main__':main()
