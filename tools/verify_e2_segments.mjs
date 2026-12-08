// Explicit opt-in real local media acceptance, isolated feedback, zero paid calls.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
const root=process.cwd(),run=process.env.TRENDFLOW_E2_RUN || 'reports/studio/e2/runs/'+Date.now().toString(36),base='http://127.0.0.1:8858';
fs.mkdirSync(run,{recursive:true});const checks=[],screenshots=[],errors=[];
const old=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));
const runtime=JSON.parse(fs.readFileSync(path.join(old.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));
const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
const manifest=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/imports.local.json','utf8'));
manifest.fixture=true;manifest.source='E2 isolated three-segment engineering acceptance, reused real narration, not new Agent work or user approval';
const imports=path.resolve(run+'/imports.local.json');fs.writeFileSync(imports,JSON.stringify(manifest));
let server,browser,token,pid,config;
const record=name=>{checks.push({name,passed:true});console.log(JSON.stringify({check:name}))};
const until=async(fn,seconds=600)=>{const deadline=Date.now()+seconds*1000;while(Date.now()<deadline){const v=await fn();if(v)return v;await new Promise(r=>setTimeout(r,1000))}throw Error('Bounded wait exceeded')};
async function get(url){const r=await fetch(base+'/api/'+url,{headers:{Connection:'close'}});assert.ok(r.ok,`${url} ${r.status}`);return r.json()}
async function post(url,body,expected=200){const r=await fetch(base+'/api/'+url,{method:'POST',headers:{Connection:'close','X-Studio-Token':token,'Content-Type':'application/json'},body:JSON.stringify(body)});const value=await r.json();assert.equal(r.status,expected,JSON.stringify(value));return value}
async function startServer(){
 const code=`from trendflow.workbench.api import create_app;import uvicorn;uvicorn.run(create_app(data_root='${run}/web-data',creative_root='${run}/creative'),host='127.0.0.1',port=8858,access_log=False,log_level='warning')`;
 const log=fs.openSync(run+'/server.local.log','a');server=spawn(path.resolve('.venv/Scripts/python.exe'),['-c',code],{cwd:root,windowsHide:true,stdio:['ignore',log,log],env:{...process.env,PYTHONUTF8:'1',TEMP:'D:/TrendFlowTemporary/e2-engineering',TMP:'D:/TrendFlowTemporary/e2-engineering'}});fs.closeSync(log);
 await until(async()=>{try{token=(await get('session')).token;return !!token}catch{return false}},60);
}
async function stopServer(){if(server&&server.exitCode===null){if(process.platform==='win32')spawnSync('taskkill',['/PID',String(server.pid),'/T','/F'],{windowsHide:true,timeout:10000});else server.kill();}server=null}
async function launch(operation,chapter,patch){const detail=await get('projects/'+pid);const body={preview_signature:detail.preview.signature,idempotency_key:crypto.randomUUID(),operation,chapter,patch};const a=await post(`projects/${pid}/execute`,body);const b=await post(`projects/${pid}/execute`,body);assert.equal(a.id,b.id);await until(async()=>{const d=await get('projects/'+pid);if(['failed','blocked','cancelled'].includes(d.job?.status))throw Error(JSON.stringify(d.job));return d.job?.status==='completed'?d:null},900)}
try{
 let occupied=false;try{await fetch(base+'/api/session');occupied=true}catch{}assert.equal(occupied,false,'Test port already occupied; do not stop another service');
 await startServer();await post('resources/workspace',{path:'D:/TrendFlowWorkspace/e2-engineering'});await post('resources/temporary',{path:'D:/TrendFlowTemporary/e2-engineering/worker'});
 if(fs.existsSync(run+'/production.local.json')){config=JSON.parse(fs.readFileSync(run+'/production.local.json','utf8'));pid=path.basename(config.output_dir);record('resumed_existing_completed_renders_no_duplicate_generation')}
 else {const created=await post('projects',{config:{topic:'E2 三段人工审核 · 历史真实旁白工程夹具',duration:36,width:1920,height:1080,fps:30,team:'reduced',entry_stage:'voice',import_manifest:imports},use_memory:false});pid=created.id;}
 assert.equal((await get(`projects/${pid}/segments`)).mode,'manual_segments');record('new_project_defaults_manual_and_three_semantic_imports');
 if(!config)await launch('run');let board=await get(`projects/${pid}/segments`);assert.equal(board.segments.length,3);assert.ok(board.segments.every(s=>s.current?.technical_passed));config=config || JSON.parse(fs.readFileSync(path.join(run,'web-data/jobs', (await get('projects/'+pid)).job.id,'config.local.json'),'utf8'));
 fs.writeFileSync(run+'/production.local.json',JSON.stringify(config));record('three_independent_real_chrome_ffmpeg_segments_original_narrated_qa');
 const before=board.segments.map(s=>{const parent=path.join(config.output_dir,'chapters',s.id),v1=fs.readdirSync(parent).find(x=>x.startsWith('v1-'));return {id:s.id,sha:createHash('sha256').update(fs.readFileSync(path.join(parent,v1,'out/final.mp4'))).digest('hex'),version:1}});
 const review=async(row,action,text='',start=null,end=null)=>post(`projects/${pid}/segments/${row.id}/review`,{revision:row.revision,action,signature:row.signature,request_key:crypto.randomUUID(),text,start,end});
 // These approvals must be visibly isolated, not attributed to the actual user.
 const python=(source)=>{const r=spawnSync(path.resolve('.venv/Scripts/python.exe'),['-c',source],{cwd:root,windowsHide:true,encoding:'utf8',env:{...process.env,PYTHONUTF8:'1'},timeout:300000});assert.equal(r.status,0,r.stderr+'\n'+r.stdout);return r.stdout};
 const init=`from trendflow.studio.config import load_config\nfrom trendflow.studio.chapters import ChapterProductionApp\nfrom trendflow.studio.segments import SegmentStudio\nfrom trendflow.collaboration.store import digest\nfrom uuid import uuid4\na=ChapterProductionApp(load_config('${run}/production.local.json'),resume=True)\ns=SegmentStudio(a)\n`;
 python(init+`r=s.get('ch001')\nif r['state']!='approved_frozen': s.review('ch001',revision=r['revision'],action='approve',signature=digest(s.snapshot('ch001')),request_key=uuid4().hex,isolated_test=True,text='Isolated fixture approval; not user aesthetic approval')\na.close()`);
 if(board.segments[1].current.version===1){const rejected=await review(board.segments[1],'reject','隔离测试意见：1至3秒标题位置稍高；仅下移，保留文稿和旁白。',1,3);assert.equal(rejected.revision_plan.affected_chapters[0],'ch002');}record('isolated_freeze_first_reject_second_bound_to_actual_sha_and_interval');
 await post(`projects/${pid}/segment-compose`,{},409);record('backend_rejects_unapproved_formal_composition');
 const patch={reason:'E2 isolated scoped visual revision, not user global preference',scenes:{S01:{params:{position:{x:0,y:25}}}}};
 if(board.segments[1].current.version===1)await launch('revise','ch002',patch);else record('resumed_verified_v2_without_duplicate_rerender');board=await get(`projects/${pid}/segments`);
 assert.equal(board.segments[0].current.video_sha256,before[0].sha);assert.equal(board.segments[0].state,'approved_frozen');assert.equal(board.segments[2].current.video_sha256,before[2].sha);assert.equal(board.segments[2].current.version,before[2].version);assert.notEqual(board.segments[1].current.video_sha256,before[1].sha);assert.equal(board.segments[1].versions.length,3);record('only_second_segment_rerendered_first_frozen_third_unchanged_versions_retained');
 python(init+`for sid in ['ch002','ch003']:\n if s.get(sid)['state']!='approved_frozen': s.review(sid,revision=s.get(sid)['revision'],action='approve',signature=digest(s.snapshot(sid)),request_key=uuid4().hex,isolated_test=True,text='Isolated fixture approval only')\nassert s.gate(engineering=True)['allowed']\nassert not s.gate()['allowed']\nimport asyncio\nasyncio.run(a.compose(engineering=True))\na.close()`);
 board=await get(`projects/${pid}/segments`);assert.ok(board.gate.blockers.some(x=>x.includes('专业')));await post(`projects/${pid}/segment-compose`,{},409);record('all_isolated_approvals_allow_engineering_candidate_but_no_formal_professional_bypass');
 let detail=await get('projects/'+pid);assert.equal(detail.qa.passed,true);assert.equal(detail.videos.length,1);record('real_36_second_composition_global_captions_and_full_decode_original_qa');
 const delivery=JSON.parse(fs.readFileSync(path.join(config.output_dir,'status.local.json'),'utf8')).delivery;
 await stopServer();await startServer();board=await get(`projects/${pid}/segments`);assert.ok(board.segments.every(s=>s.state==='approved_frozen'));record('service_restart_preserves_exact_approvals_and_versions');
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});const page=await browser.newPage({viewport:{width:1760,height:1100}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base+'/#project/'+pid);await page.getByRole('heading',{name:'分段制作 · 你来定稿',exact:true}).waitFor();
 const snap=async name=>{const p=path.resolve(run+'/'+name+'.png');await page.screenshot({path:p,fullPage:true});screenshots.push(p)};
 await snap('segment-board-frozen');
 for(const i of [0,1,2]){
  await page.locator('.segment-layout aside .chapter-item').nth(i).click();const video=page.locator('.segment-review video');await video.evaluate(v=>new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('media metadata deadline')),15000);const ready=()=>{clearTimeout(timer);resolve()};if(v.readyState>=1)return ready();v.addEventListener('loadedmetadata',ready,{once:true});v.addEventListener('error',()=>{clearTimeout(timer);reject(Error('media load failed'))},{once:true})}));await video.evaluate(async v=>{await v.play();v.currentTime=2;v.pause()});
 }
 record('real_chrome_all_three_segment_playback_range_seek');await snap('segment-second-version');
 await page.getByLabel('片段状态筛选').selectOption('revision_requested');assert.equal(await page.locator('.segment-layout aside .chapter-item').count(),0);await page.getByLabel('片段状态筛选').selectOption('');
 await page.setViewportSize({width:980,height:900});await snap('segment-responsive');assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
 await page.reload();await page.getByRole('heading',{name:'分段制作 · 你来定稿',exact:true}).waitFor();record('browser_refresh_filter_and_responsive_layout');assert.deepEqual(errors,[]);
 fs.writeFileSync(run+'/acceptance.local.json',JSON.stringify({pid,config,checks,screenshots,before,after:board.segments.map(s=>({id:s.id,sha:s.current.video_sha256,version:s.current.version,state:s.state})),delivery,errors,paid_calls:0,tts_calls:0,uploads:0,classification:'local engineering fixture candidate; no new professional review or real user approval'},null,2));
 console.log(JSON.stringify({report:run+'/acceptance.local.json',video:delivery.video_path}));
}finally{if(browser)await browser.close();await stopServer();fs.writeFileSync(run+'/checks.local.json',JSON.stringify({checks,errors,screenshots},null,2))}
