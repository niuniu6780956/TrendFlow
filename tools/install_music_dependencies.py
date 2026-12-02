"""Install only pinned offline bundle assets; no npm scripts/system changes."""
import base64,hashlib,io,json,tarfile,time
from pathlib import Path
import httpx
from trendflow.config import ROOT
from trendflow.service import save

def main():
    root=ROOT/'.tools/music-runtime/node_modules';root.mkdir(parents=True,exist_ok=True);report=[]
    def get(url):
        for attempt in range(3):
            try:
                response=httpx.get(url,timeout=120,follow_redirects=True);response.raise_for_status();return response
            except httpx.HTTPError:
                if attempt==2:raise
                time.sleep(1)
    for name,version,required in [('tone','15.1.22',{'build/Tone.js','package.json'}),('ffprobe-static','3.1.0',{'bin/win32/x64/ffprobe.exe','package.json'})]:
        meta=get(f'https://registry.npmjs.org/{name}/{version}').json()
        archive_path=root.parent/f'{name}-{version}.tgz'
        if archive_path.exists():data=archive_path.read_bytes()
        else:data=get(meta['dist']['tarball']).content;archive_path.write_bytes(data)
        expected=meta['dist']['integrity'];algorithm,expected=expected.split('-',1)
        if algorithm!='sha512' or base64.b64encode(hashlib.sha512(data).digest()).decode()!=expected:raise ValueError('Dependency tarball integrity mismatch')
        found=[]
        with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
            for member in archive.getmembers():
                relative=member.name.removeprefix('package/')
                if (relative not in required and not relative.lower().startswith(('license','licence','copying'))) or not member.isfile():continue
                target=root/name/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.extractfile(member).read());found.append(relative)
        if not required<=set(found):raise ValueError('Pinned package assets missing: '+str(required-set(found)))
        report.append({'package':name,'version':version,'registry':meta['dist']['tarball'],'sha512_verified':True,'files':found,'lifecycle_scripts_run':False})
    save(ROOT/'.tools/music-runtime/dependencies.json',report);print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
