"""Run the unchanged vendor suite using existing local runtimes, bounded cleanup."""
import argparse,json,os,shutil,subprocess,time
from pathlib import Path
from trendflow.config import ROOT
from trendflow.render_bridge import host_runtime


def environment():
    runtime=host_runtime();env=dict(os.environ)
    ffbin=ROOT/'.tools/music-runtime/bin'
    if not all((ffbin/name).is_file() for name in ('ffmpeg.exe','ffprobe.exe')):
        raise RuntimeError('Existing local ffmpeg and ffprobe installation required; no automatic system install')
    shell=shutil.which('sh') or next((str(p) for p in (Path('C:/Program Files/Git/bin/sh.exe'),Path('C:/Program Files/Git/usr/bin/sh.exe')) if p.is_file()),None)
    if not shell:raise RuntimeError('Existing Git sh required')
    env['PATH']=os.pathsep.join([str(ffbin),str(Path(shell).parent),str(Path(runtime['node']).parent),env.get('PATH','')])
    env['TRENDFLOW_AUDIO_MODULES']=runtime['node_modules']
    tone=ROOT/'.tools/music-runtime'
    if (tone/'node_modules/tone/build/Tone.js').is_file():env['TRENDFLOW_TONE_ROOT']=str(tone)
    return runtime,env


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',default=str(ROOT/'reports/c3/node'))
    args=parser.parse_args();runtime,env=environment();out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
    from trendflow.collaboration.artifacts import file_hash
    for name in ('suite.log','process.json'):
        old=out/name
        if old.is_file():
            history=out/'history'/file_hash(old);history.mkdir(parents=True,exist_ok=True);shutil.copyfile(old,history/name)
    cwd=ROOT/'vendor/motion-showreel-audio/scripts'
    files=sorted(p.relative_to(cwd).as_posix() for p in (cwd/'test').glob('*.test.mjs'))
    started=time.monotonic()
    with (out/'suite.log').open('w',encoding='utf-8') as log:
        process=subprocess.Popen([runtime['node'],'--test','--test-concurrency=1','--test-timeout=90000',*files],cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT)
        timed_out=False
        try:code=process.wait(timeout=600)
        except subprocess.TimeoutExpired:
            timed_out=True
            if os.name=='nt':subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True,timeout=20)
            else:process.kill()
            code=process.wait(timeout=20)
    row={'files':len(files),'returncode':code,'timeout':timed_out,'seconds':round(time.monotonic()-started,3),'test_timeout_seconds':90,'suite_timeout_seconds':600,'runtime':'existing node/Playwright, Git sh, local ffmpeg+ffprobe; process env only'}
    (out/'process.json').write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row))
    if code:raise SystemExit(code)


if __name__=='__main__':main()
