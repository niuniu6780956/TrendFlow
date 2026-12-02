"""Snapshot verified local Skill tools; never modify the installed Skill."""
import hashlib,json,os,shutil
from pathlib import Path
from trendflow.config import ROOT,Settings
from trendflow.render_bridge import host_runtime
from trendflow.service import save

def main():
    skill=Settings().skill_path();target=ROOT/'vendor/motion-showreel-audio';runtime=host_runtime()
    if not target.exists():shutil.copytree(skill,target,ignore=shutil.ignore_patterns('node_modules','.git','__pycache__','samples'))
    patches=[]
    browser=target/'scripts/lib/browser.mjs';text=browser.read_text(encoding='utf-8')
    if 'TRENDFLOW_AUDIO_MODULES' not in text:
        text=text.replace('const bases = [SCRIPTS_DIR, projectDir, process.cwd()].filter(Boolean);','const bases = [process.env.TRENDFLOW_AUDIO_MODULES, SCRIPTS_DIR, projectDir, process.cwd()].filter(Boolean);')
        text=text.replace('headless: true, args: ARGS, ...opt','headless: true, chromiumSandbox: true, args: ARGS, ...opt')
        browser.write_text(text,encoding='utf-8');patches+=['Resolve installed host Playwright by explicit env; require Chrome process sandbox']
    tone=target/'scripts/lib/tone-render.mjs';text=tone.read_text(encoding='utf-8')
    if 'TRENDFLOW_TONE_ROOT' not in text:
        text=text.replace('[SCRIPTS_DIR, projectDir, process.cwd()]','[process.env.TRENDFLOW_TONE_ROOT, SCRIPTS_DIR, projectDir, process.cwd()].filter(Boolean)')
        text=text.replace("const page = await browser.newPage();","const page = await browser.newPage();\n    await page.route('**/*', r => { const u=new URL(r.request().url()); return u.hostname==='127.0.0.1' ? r.continue() : r.abort(); });")
        tone.write_text(text,encoding='utf-8');patches+=['Resolve separately installed Tone.js; block non-loopback Tone renderer requests']
    binary=ROOT/'.tools/music-runtime/bin';binary.mkdir(exist_ok=True)
    for source,name in [(Path(runtime['ffmpeg']),'ffmpeg.exe'),(ROOT/'.tools/music-runtime/node_modules/ffprobe-static/bin/win32/x64/ffprobe.exe','ffprobe.exe')]:
        if not source.exists():raise FileNotFoundError(source)
        dest=binary/name
        if not dest.exists():
            try:os.link(source,dest)
            except OSError:shutil.copy2(source,dest)
    files=['references/sound.md','references/narration.md','references/craft.md','scripts/audio.mjs','scripts/narration.mjs','scripts/lib/synth.mjs','assets/starter/score.mjs','assets/starter/score.tone.js','assets/starter/timeline.js']
    save(target/'trendflow-adapter.json',{'installed_skill':str(skill),'upstream':'https://github.com/ConardLi/garden-skills/tree/main/skills/motion-showreel','retained_native_files':[{ 'path':p,'sha256':hashlib.sha256((target/p).read_bytes()).hexdigest(),'same_as_installed':(target/p).read_bytes()==(skill/p).read_bytes()} for p in files],
        'compatibility_changes':patches or ['Previously snapshotted adapter; see compatibility diff'],'paid_calls':0,'no_installed_skill_overwrite':True})
    print(json.dumps({'vendor':str(target),'bin':str(binary),'patches':patches},ensure_ascii=False))
if __name__=='__main__':main()
