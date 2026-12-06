"""Supervisor-owned child processes. No executable-name-wide termination."""
import json
import os
from pathlib import Path
import subprocess
import time
from uuid import uuid4


def run(args,**kwargs):
    from .workbench.control import CURRENT,Cancelled
    control=CURRENT.get()
    if control is None:return subprocess.run(args,**kwargs)
    control.checkpoint()
    import psutil
    timeout=kwargs.pop('timeout',None);check=kwargs.pop('check',False);capture=kwargs.pop('capture_output',False)
    if capture:kwargs.update(stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    input_data=kwargs.pop('input',None)
    if input_data is not None:kwargs['stdin']=subprocess.PIPE
    cancel=control.db_path.parent/'jobs'/control.jid/('render-cancel-'+uuid4().hex+'.local.json')
    env=dict(kwargs.get('env') or os.environ);env['TRENDFLOW_RENDER_CANCEL_FILE']=str(cancel);kwargs['env']=env
    process=subprocess.Popen(args,**kwargs)
    try:owner=psutil.Process(process.pid);created=owner.create_time();cmd=owner.cmdline()
    except psutil.NoSuchProcess:
        output,error=process.communicate(input=input_data,timeout=timeout)
        result=subprocess.CompletedProcess(args,process.returncode,output,error)
        if check:result.check_returncode()
        return result
    control.mark('running',local_process={'pid':process.pid,'created':created,'command_hash':__import__('hashlib').sha256(json.dumps(cmd).encode()).hexdigest(),'kind':'render' if any(Path(str(a)).name=='render.mjs' for a in args) else 'local_tool'},local_operation=True)
    started=time.monotonic();output=error=None;sent=False;known={}
    def stop_owned():
        try:
            current=psutil.Process(owner.pid)
            if abs(current.create_time()-created)>.01 or current.cmdline()!=cmd:return
            for p in owner.children(recursive=True):known[p.pid]=(p,p.create_time())
        except psutil.NoSuchProcess:pass
        identities=[*known.values(),(owner,created)]
        try:
            for p,stamp in identities:
                try:
                    if abs(psutil.Process(p.pid).create_time()-stamp)<.01:p.terminate()
                except psutil.NoSuchProcess:pass
            _,alive=psutil.wait_procs([p for p,_ in identities],timeout=4)
            for p in alive:
                try:
                    stamp=next(t for old,t in identities if old.pid==p.pid)
                    if abs(psutil.Process(p.pid).create_time()-stamp)<.01:p.kill()
                except psutil.NoSuchProcess:pass
            _,alive=psutil.wait_procs(alive,timeout=4)
            if alive:raise RuntimeError('Owned process tree did not stop; cancellation unconfirmed')
        except psutil.NoSuchProcess:pass
    try:
        while True:
            try:
                for child in owner.children(recursive=True):known[child.pid]=(child,child.create_time())
            except psutil.NoSuchProcess:pass
            if control.desired()=='cancel':
                cancel.parent.mkdir(parents=True,exist_ok=True);cancel.write_text('cancel',encoding='utf8')
                # Let the trusted renderer close its browser/encoder and partial output.
                deadline=time.monotonic()+3
                while process.poll() is None and time.monotonic()<deadline:time.sleep(.1)
                stop_owned();process.wait(timeout=5)
                raise Cancelled('已停止本轮登记的本地进程；未终止无关程序。')
            if timeout and time.monotonic()-started>timeout:
                stop_owned();raise subprocess.TimeoutExpired(args,timeout)
            try:
                output,error=process.communicate(input=None if sent else input_data,timeout=.2);break
            except subprocess.TimeoutExpired:sent=True
        result=subprocess.CompletedProcess(args,process.returncode,output,error)
        if check:result.check_returncode()
        return result
    except BaseException:
        if process.poll() is None:stop_owned()
        raise
    finally:cancel.unlink(missing_ok=True)
