// Opt-in real engineering render through Studio. All writes use an isolated library.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';import {spawn} from 'node:child_process';import {createRequire} from 'node:module';
const root=process.cwd(),base='http://127.0.0.1:8858',out=path.resolve('reports/studio/f3/browser');fs.mkdirSync(out,{recursive:true});
const old=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));
const runtime=JSON.parse(fs.readFileSync(path.join(old.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));
const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
const manifest=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/imports.local.json','utf8'));manifest.chapters=manifest.chapters.slice(0,2);manifest.source='F3 isolated engineering fixture: two original D4 chapters, existing real voice; not a new AI production';
const imports=path.resolve('reports/studio/f3/imports.local.json');fs.writeFileSync(imports,JSON.stringify(manifest,null,2));
let server,browser,token,pid;const checks=[],errors=[],screenshots=[];
const code="from trendflow.workbench.api import create_app;import uvicorn;uvicorn.run(create_app(data_root='reports/studio/f3/web-data',creative_root='reports/studio/f3/creative'),host='127.0.0.1',port=8858,access_log=False,log_level='warning')";
async function start(){server=spawn(path.resolve('.venv/Scripts/python.exe'),['-c',code],{cwd:root,windowsHide:true,stdio:['ignore','ignore','ignore'],env:{...process.env,PYTHONUTF8:'1',TEMP:'D:/TrendFlowTemporary/f3-engineering',TMP:'D:/TrendFlowTemporary/f3-engineering'}});for(let i=0;i<80;i++){try{const r=await fetch(base+'/api/session');if(r.ok){token=(await r.json()).token;return}}catch{}await new Promise(r=>setTimeout(r,250))}throw Error('F3 isolated server unavailable')}
async function stop(){if(server&&server.exitCode===null)await new Promise(r=>{server.once('exit',r);server.kill()});server=null}
async function post(url,body){const r=await fetch(base+'/api/'+url,{method:'POST',headers:{'X-Studio-Token':token,'Content-Type':'application/json'},body:JSON.stringify(body)});const text=await r.text();assert.equal(r.ok,true,`${url}: ${r.status} ${text}`);return JSON.parse(text)}
const get=async url=>{const r=await fetch(base+'/api/'+url);assert.ok(r.ok);return r.json()};
const until=async(fn,seconds=180)=>{const end=Date.now()+seconds*1000;while(Date.now()<end){const r=await fn();if(r)return r;await new Promise(r=>setTimeout(r,1000))}throw Error('bounded wait expired')};
const record=name=>{checks.push({name,passed:true});console.log(JSON.stringify({check:name}))};
try{
 let busy=false;try{await fetch(base+'/api/session');busy=true}catch{}assert.equal(busy,false);
 await start();await post('resources/workspace',{path:'D:/TrendFlowWorkspace/f3-engineering'});await post('resources/temporary',{path:'D:/TrendFlowTemporary/f3-engineering'});
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});const page=await browser.newPage({viewport:{width:1800,height:1100}});page.on('pageerror',e=>errors.push(e.message));
 const snap=async name=>{const file=path.join(out,name+'.png');await page.screenshot({path:file,fullPage:true});screenshots.push({name,path:file})};
 await page.goto(base+'/#produce');await page.getByRole('heading',{name:'视频制作',exact:true}).waitFor();await page.getByRole('button',{name:'创建视频项目',exact:true}).click();
 await page.getByLabel('视频主题',{exact:true}).fill('F.3双章节真实交互工程测试（既有旁白复用）');await page.getByLabel('从哪里开始').selectOption('voice');await page.getByPlaceholder('本机现有导入清单绝对路径').fill(imports);await page.getByLabel('目标时长（秒）').fill('24');await page.getByLabel('宽度').fill('1920');await page.getByLabel('高度').fill('1080');
 await page.getByRole('button',{name:'预览生产计划',exact:true}).click();await page.getByRole('heading',{name:'确认生产计划',exact:true}).waitFor();await snap('local-plan');await page.getByRole('button',{name:'确认并保存项目',exact:true}).click();await page.waitForURL(/#project\/[a-f0-9]{32}$/);pid=page.url().split('project/')[1];record('project_from_browser');
 const unpaid=await fetch(base+'/api/projects/'+pid+'/execute',{method:'POST',headers:{'X-Studio-Token':token,'Content-Type':'application/json'},body:JSON.stringify({operation:'produce',preview_signature:'no-authority',idempotency_key:'unpaid-block-test'})});assert.equal(unpaid.status,409);record('unpaid_production_refused');
 await page.getByRole('button',{name:'确认启动本地工程',exact:true}).click();await until(async()=>!!(await get('projects/'+pid)).job,20);
 await page.getByRole('button',{name:'暂停后续调度',exact:true}).click();await until(async()=>{const p=await get('projects/'+pid);if(['failed','blocked'].includes(p.job?.status))throw Error('initial worker '+JSON.stringify(p.job));return p.job?.status==='paused'},180);await snap('paused-real-worker');
 await page.reload();await page.getByRole('button',{name:'恢复调度',exact:true}).waitFor();await page.getByRole('button',{name:'恢复调度',exact:true}).click();record('actual_pause_refresh_resume');
 let detail=await until(async()=>{const p=await get('projects/'+pid);if(['failed','blocked','interrupted'].includes(p.job?.status))throw Error('render blocked '+JSON.stringify(p.job));return p.job?.status==='completed'?p:null},900);
 assert.equal(detail.chapters.length,2);assert.ok(detail.videos.length);const before=detail;await page.reload();await page.locator('video[aria-label="项目实际视频播放器"]').waitFor();await snap('v1-two-chapter-timeline');record('actual_two_chapter_render_and_qa');
 const video=page.locator('video[aria-label="项目实际视频播放器"]');await video.evaluate(async v=>{if(v.readyState<1)await new Promise(r=>v.onloadedmetadata=r);await v.play()});await page.waitForTimeout(500);assert.ok(await video.evaluate(v=>v.currentTime>0));await video.evaluate(v=>v.pause());
 await page.getByLabel('修改区间起点').fill('1');await page.getByLabel('修改区间终点').fill('3');await page.getByLabel('AI创作要求').fill('这里的转场太生硬，换成自然一点的运动转场。');await page.getByRole('button',{name:'生成修改计划',exact:true}).click();await page.getByRole('button',{name:'确认此计划并局部渲染',exact:true}).waitFor();await snap('actual-local-creative-plan');
 await page.getByRole('button',{name:'确认此计划并局部渲染',exact:true}).click();
 detail=await until(async()=>{const p=await get('projects/'+pid);if(['failed','blocked','interrupted'].includes(p.job?.status))throw Error('revision blocked '+JSON.stringify(p.job));return p.job?.status==='completed'&&p.videos.length>=2?p:null},900);
 assert.equal(before.chapters[1].video.sha256,detail.chapters[1].video.sha256);assert.equal(before.chapters[1].version,detail.chapters[1].version);assert.notEqual(before.videos.at(-1).sha256,detail.videos.at(-1).sha256);record('real_local_revision_other_chapter_cache');
 await page.reload();await page.getByRole('button',{name:'新旧版本并排对比',exact:true}).click();assert.equal(await page.locator('.compare-pair video').count(),2);await snap('v1-v2-comparison');record('actual_version_comparison');
 const dialogue=await get('projects/'+pid+'/dialogue');assert.equal(dialogue.length,1);assert.equal(dialogue[0].status,'execution_registered');
 await post('feedback',{project:pid,video_url:detail.videos.at(-1).url,text:'F3 isolated engineering feedback: 这里的转场太生硬，不是真实用户意见',start:1,end:3,rating:2});record('isolated_real_video_feedback');
 const assets=await get('assets');assert.ok(assets.some(a=>a.metadata.kind==='experience'&&a.metadata.lifecycle==='candidate'));record('actual_revision_experience_candidate');
 await stop();await start();await page.reload();await until(async()=>!!(await get('projects/'+pid)).job);record('restart_preserves_completed_job');
 const cancellable=await post('projects',{config:{topic:'F3独立安全取消工程夹具',duration:24,width:1920,height:1080,fps:30,entry_stage:'voice',import_manifest:imports,team:'reduced'},use_memory:false});
 await page.goto(base+'/#project/'+cancellable.id);await page.getByRole('button',{name:'确认启动本地工程',exact:true}).click();
 const working=await until(async()=>{const p=await get('projects/'+cancellable.id);return p.job?.local_process?p:null},90);
 await page.getByRole('button',{name:'请求安全取消',exact:true}).click();
 const stopped=await until(async()=>{const p=await get('projects/'+cancellable.id);if(p.job?.status==='failed')throw Error('Cancellation unconfirmed '+JSON.stringify(p.job));return p.job?.status==='cancelled'?p:null},60);
 assert.equal(stopped.videos.length,0);assert.ok(stopped.job.finished_at);await snap('actual-cancelled-worker');record('actual_local_process_cancel_no_publication');
 fs.writeFileSync(path.join(out,'cancelled.local.json'),JSON.stringify({project:cancellable.id,before:working.job,after:stopped.job},null,2));
 assert.equal(errors.length,0,errors.join(';'));
 fs.writeFileSync(path.join(out,'project.local.json'),JSON.stringify({project:pid,before,after:detail,checks,errors,screenshots,model_calls:0,tts_calls:0,remote_uploads:0,engineering_fixture:true},null,2));
}catch(e){checks.push({name:'failure',passed:false,reason:String(e)});throw e}
finally{fs.writeFileSync(path.join(out,'results.local.json'),JSON.stringify({project:pid,checks,errors,screenshots,model_calls:0,tts_calls:0,remote_uploads:0},null,2));await browser?.close();await stop()}
