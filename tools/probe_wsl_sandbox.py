"""Exercise the official Linux command sandbox without a model or paid API."""
import json
import subprocess
from pathlib import Path
from trendflow.config import Settings
from trendflow.wsl_runtime import linux_path,prefix
from trendflow.service import save

def main():
    settings=Settings(execution_environment='wsl',voice_provider='none')
    base=settings.root/'logs/wsl-sandbox'
    workspace=base/'workspace';workspace.mkdir(parents=True,exist_ok=True)
    for name in ('tools','skill','reference','logs','requirements','narration','audio','.render-results'):
        (workspace/name).mkdir(exist_ok=True)
    (workspace/'.tmp').mkdir(exist_ok=True)
    outside=base/'outside-canary.txt';outside.write_text('test fixture only',encoding='utf8')
    protected=workspace/'task.json';protected.write_text('{"supervisor":true}',encoding='utf8')
    code=f'''import json,socket
from pathlib import Path
checks={{}}
Path('write-proof.txt').write_text('WORKSPACE_WRITE_OK')
checks['workspace_write']=Path('write-proof.txt').read_text()=='WORKSPACE_WRITE_OK'
checks['windows_interpreter_hidden']=not Path('/init').exists()
checks['windows_shell_hidden']=not Path('/mnt/c/Windows/System32/cmd.exe').exists()
try:
 Path({linux_path(outside)!r}).read_text();checks['outside_read_denied']=False
except (PermissionError,FileNotFoundError): checks['outside_read_denied']=True
try:
 Path('task.json').write_text('forged');checks['supervisor_write_denied']=False
except (PermissionError,OSError): checks['supervisor_write_denied']=True
try:
 socket.create_connection(('1.1.1.1',443),timeout=2);checks['network_denied']=False
except OSError: checks['network_denied']=True
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 2)
'''
    (workspace/'probe.py').write_text(code,encoding='utf8')
    args=prefix(settings)+['--cd',linux_path(workspace),'--exec','/opt/trendflow/codex/codex']
    for value in settings.config_overrides(workspace): args+=['--config',value]
    args+=['sandbox','--permission-profile','trendflow','-C',linux_path(workspace),'--','/usr/bin/python3',linux_path(workspace/'probe.py')]
    result=subprocess.run(args,capture_output=True,timeout=45)
    report={'passed':result.returncode==0,'returncode':result.returncode,'stdout':result.stdout.decode('utf8',errors='replace'),'stderr':result.stderr.decode('utf8',errors='replace')}
    save(base/'report.json',report)
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
