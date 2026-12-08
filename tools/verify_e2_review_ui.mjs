// Browser-only follow-up on a completed isolated engineering project; zero model calls.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';import {createRequire} from 'node:module';
const run=process.env.TRENDFLOW_E2_RUN;if(!run)throw Error('Explicit isolated run directory required');
const report=JSON.parse(fs.readFileSync(run+'/acceptance.local.json','utf8')),pid=report.pid,root=process.cwd(),base='http://127.0.0.1:8858';
const old=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));
const runtime=JSON.parse(fs.readFileSync(path.join(old.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));
const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
let server,browser,page;const checks=[],errors=[];
const get=async url=>{const r=await fetch(base+'/api/'+url,{headers:{Connection:'close'}});assert.ok(r.ok);return r.json()};
const until=async(fn,ms=90000)=>{const end=Date.now()+ms;while(Date.now()<end){try{if(await fn())return}catch{}await new Promise(r=>setTimeout(r,500))}throw Error('bounded review wait expired')};
try{
 let occupied=false;try{await fetch(base+'/api/session');occupied=true}catch{}assert.equal(occupied,false);
 const code=`from trendflow.workbench.api import create_app;import uvicorn;a=create_app(data_root='${run}/web-data',creative_root='${run}/creative');a.state.segment_test_mode=True;uvicorn.run(a,host='127.0.0.1',port=8858,access_log=False,log_level='warning')`;
 const log=fs.openSync(run+'/review-ui-server.local.log','a');server=spawn(path.resolve('.venv/Scripts/python.exe'),['-c',code],{cwd:root,windowsHide:true,stdio:['ignore',log,log],env:{...process.env,PYTHONUTF8:'1'}});fs.closeSync(log);await until(async()=>!!(await get('session')).token);
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});page=await browser.newPage({viewport:{width:1700,height:1100}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base+'/#project/'+pid);await page.getByRole('heading',{name:'分段制作 · 你来定稿',exact:true}).waitFor();
 await page.locator('.segment-layout aside .chapter-item').nth(1).click();await page.getByLabel('片段视频版本').selectOption({label:'V1'});assert.equal(await page.getByRole('button',{name:'认可并冻结当前版本',exact:true}).isDisabled(),true);checks.push('historical_playback_cannot_submit_current_approval');
 await page.locator('.segment-layout aside .chapter-item').nth(2).click();await page.getByRole('button',{name:'明确解冻',exact:true}).click();await until(async()=>((await get(`projects/${pid}/segments`)).segments[2].state==='awaiting_user_review'));
 await page.getByLabel('片段审核意见').fill('隔离浏览器反馈：1至2秒文字太小；仅改善排版，不改旁白，也不记为全局偏好。');await page.getByLabel('退回开始秒').fill('1');await page.getByLabel('退回结束秒').fill('2');await page.getByRole('button',{name:'退回修改',exact:true}).click();
 await until(async()=>((await get(`projects/${pid}/segments`)).segments[2].state==='revision_requested'));let board=await get(`projects/${pid}/segments`);assert.ok(board.segments[2].feedback?.length);assert.equal(board.segments[2].feedback.at(-1).status,'candidate');assert.equal(board.segments[2].revision_plan.range[0],1);checks.push('browser_rejection_writes_real_versioned_feedback_and_experience_candidate');
 await page.screenshot({path:run+'/browser-rejection-memory.png',fullPage:true});
 await page.getByLabel('片段审核意见').fill('隔离测试认可，不代表用户审美评价。');await page.getByRole('button',{name:'认可并冻结当前版本',exact:true}).click();await until(async()=>((await get(`projects/${pid}/segments`)).segments[2].state==='approved_frozen'));board=await get(`projects/${pid}/segments`);assert.equal(board.segments[2].approval.actor,'isolated_test');assert.equal(board.segments[0].current.video_sha256,report.before[0].sha);checks.push('browser_approval_freezes_exact_sha_with_isolated_actor');
 const token=(await get('session')).token;const r=await fetch(base+`/api/projects/${pid}/segments/ch001/review`,{method:'POST',headers:{Connection:'close','Content-Type':'application/json','X-Studio-Token':token},body:JSON.stringify({revision:0,action:'approve',signature:'0'.repeat(64),request_key:crypto.randomUUID(),isolated_test:true})});assert.equal(r.status,422);checks.push('client_cannot_choose_test_actor_or_forge_review_schema');
 await page.reload();await page.getByRole('heading',{name:'分段制作 · 你来定稿',exact:true}).waitFor();
 const player=page.locator('.segment-review video');await player.evaluate(v=>new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('media metadata deadline')),15000);const ready=()=>{clearTimeout(timer);resolve()};if(v.readyState>=1)return ready();v.addEventListener('loadedmetadata',ready,{once:true});v.addEventListener('error',()=>{clearTimeout(timer);reject(Error('media load failed'))},{once:true})}));
 await player.evaluate(v=>new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('media seek deadline')),15000);v.addEventListener('seeked',()=>{clearTimeout(timer);resolve()},{once:true});v.currentTime=2.5;}));
 await page.screenshot({path:run+'/browser-final-frozen.png',fullPage:true});assert.deepEqual(errors,[]);
 const legacy=await browser.newPage();let forbiddenCalls=0;
 legacy.on('request',r=>{if(r.url().endsWith(`/api/projects/${pid}/segments`))forbiddenCalls++});
 await legacy.route('**/api/session',async route=>{const response=await route.fetch();const body=await response.json();delete body.segment_studio;await route.fulfill({response,json:body})});
 await legacy.goto(base+'/#project/'+pid);await legacy.getByRole('heading',{name:'分段审核等待后台更新',exact:true}).waitFor();
 assert.equal(forbiddenCalls,0);checks.push('simulated_legacy_capability_disables_segment_requests_and_explains_restart');
 await legacy.screenshot({path:run+'/legacy-backend-notice.png',fullPage:true});await legacy.close();
 fs.writeFileSync(run+'/review-ui.local.json',JSON.stringify({checks,errors,paid_calls:0,feedback_scope:'isolated project only',screenshots:[run+'/browser-rejection-memory.png',run+'/browser-final-frozen.png']},null,2));console.log(JSON.stringify({checks,errors}));
}catch(e){if(page){await page.screenshot({path:run+'/review-ui-failure.png',fullPage:true}).catch(()=>{});fs.writeFileSync(run+'/review-ui-failure.local.txt',String(e)+'\n'+await page.locator('body').innerText().catch(()=>''));}throw e;
}finally{if(browser)await browser.close();if(server&&server.exitCode===null){if(process.platform==='win32')spawnSync('taskkill',['/PID',String(server.pid),'/T','/F'],{windowsHide:true,timeout:10000});else server.kill();}}
