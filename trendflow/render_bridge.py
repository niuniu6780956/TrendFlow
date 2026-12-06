"""Allowlisted host rendering. The unchanged engine stays under supervisor control."""
from .controlled_process import run as controlled_run
import asyncio,json,os,re,shutil,subprocess,hashlib
from pathlib import Path
from .service import save
from .mcp_client import clean_env

def host_runtime():
    import sys,imageio_ffmpeg
    node=Path(shutil.which('node')).resolve()
    modules=next((p for p in (node.parent/'node_modules',node.parent.parent/'node_modules') if (p/'playwright').is_dir()),None)
    if modules is None: raise RuntimeError('Host Playwright runtime missing')
    return {'python':sys.executable,'node':str(node),'ffmpeg':imageio_ffmpeg.get_ffmpeg_exe(),'node_modules':str(modules)}

class RenderBridge:
    def __init__(self,workspace,event=None):
        self.root=Path(workspace).resolve();self.event=event or (lambda value:None)
        self.runtime=host_runtime()
        for folder in ('.render-requests','.render-results'): (self.root/folder).mkdir(exist_ok=True)
        # A restarted/revision worker must not replay historical render requests.
        self.seen={path.name for path in (self.root/'.render-requests').glob('*.json')}

    def render(self,request):
        from .resource_gate import HeavyWorkGate
        with HeavyWorkGate('render'):
            return self._render_locked(request)

    def _render_locked(self,request):
        rid=request.get('id','');mode=request.get('mode')
        if not re.fullmatch('[a-f0-9]{32}',rid) or mode not in ('stills','final') or set(request)!={'id','mode'}:
            raise ValueError('Invalid render request')
        # Model-written symlinks/junctions must never redirect host output writes.
        for folder in ('out','qa','logs','tools','requirements','src','.render-results'):
            directory=self.root/folder
            if not directory.resolve().is_relative_to(self.root) or directory.is_symlink():
                raise ValueError('Render directory escapes task root')
            for path in directory.rglob('*'):
                if path.is_symlink() or not path.resolve().is_relative_to(self.root):
                    raise ValueError('Render path escapes task root')
        specpath=self.root/'requirements/runtime.json'
        original=json.loads(specpath.read_text(encoding='utf8'))
        try:
            save(specpath,self.runtime)
            with (self.root/'logs/render-host.log').open('ab') as log:
                # Fixed supervisor-owned engine, fixed operation enum, no shell.
                result=controlled_run([self.runtime['node'],str(self.root/'tools/render.mjs'),mode],
                    cwd=self.root,env=clean_env(),stdout=log,stderr=log,timeout=1100,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                if result.returncode:
                    environment=clean_env();environment['TRENDFLOW_DIAGNOSTIC_MODULES']=self.runtime['node_modules']
                    controlled_run([self.runtime['node'],str(Path(__file__).with_name('diagnose_page.mjs'))],cwd=self.root,
                        env=environment,stdout=log,stderr=log,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            output={'id':rid,'mode':mode,'passed':result.returncode==0,'returncode':result.returncode,
                    'artifacts':['out/final.mp4','out/poster.png','qa/determinism.json'] if mode=='final' else ['out/poster.png','qa/determinism.json'],
                    'log':'logs/render-host.log'}
            if result.returncode==0 and mode=='final' and (self.root/'out/final.mp4').is_file():
                with (self.root/'out/final.mp4').open('rb') as stream:video_hash=hashlib.file_digest(stream,'sha256').hexdigest()
                history=self.root/'out/render-history'/video_hash
                if not history.exists():
                    history.mkdir(parents=True);shutil.copy2(self.root/'out/final.mp4',history/'final.mp4')
                    if (self.root/'src').is_dir():shutil.copytree(self.root/'src',history/'src')
                    save(history/'render.json',{'request_id':rid,'sha256':video_hash,'mode':mode,'spec':json.loads((self.root/'requirements/request.json').read_text(encoding='utf-8'))})
                output['render_history']=str(history.relative_to(self.root))
        except Exception as exc:
            output={'id':rid,'mode':mode,'passed':False,'error':type(exc).__name__,'log':'logs/render-host.log'}
        except BaseException as exc:
            from .workbench.control import Cancelled
            if isinstance(exc,Cancelled):
                save(self.root/'.render-results'/f'{rid}.json',{'id':rid,'mode':mode,'passed':False,'cancelled':True,'publication':False,'reason':'用户取消；受控进程已停止，未发布半成品'})
            raise
        finally:
            save(specpath,original)
        save(self.root/'.render-results'/f'{rid}.json',output)
        self.event({'host_render_result':output})
        return output

    async def watch(self):
        while True:
            for path in sorted((self.root/'.render-requests').glob('*.json')):
                if path.name in self.seen: continue
                self.seen.add(path.name)
                if not path.resolve().is_relative_to(self.root): continue
                try:
                    data=json.loads(path.read_text(encoding='utf8'))
                    await asyncio.to_thread(self.render,data)
                except (ValueError,OSError):
                    self.event({'host_render_rejected':path.name})
            await asyncio.sleep(.2)
