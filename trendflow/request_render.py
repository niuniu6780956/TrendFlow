"""Sandbox-side bridge client; never executes Windows commands or arbitrary RPC."""
import json
from pathlib import Path
import sys,time,uuid

def main():
    mode=sys.argv[1] if len(sys.argv)>1 else 'stills'
    if mode not in ('stills','final'): raise SystemExit('Only stills or final rendering is supported')
    root=Path.cwd();request_id=uuid.uuid4().hex
    payload={'id':request_id,'mode':mode}
    request=root/'.render-requests'/f'{request_id}.json'
    temporary=request.with_suffix('.tmp');temporary.write_text(json.dumps(payload),encoding='utf8');temporary.rename(request)
    result=root/'.render-results'/f'{request_id}.json'
    start=time.monotonic()
    while time.monotonic()-start<1200:
        if result.is_file():
            data=json.loads(result.read_text(encoding='utf8'))
            print(json.dumps(data,ensure_ascii=False))
            raise SystemExit(0 if data['passed'] else 1)
        time.sleep(.25)
    raise SystemExit('Host renderer timeout; no success result received')

if __name__=='__main__':main()
