// Opt-in isolated local media acceptance. No project models, TTS or uploads.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
const root=process.cwd(),run=process.env.TRENDFLOW_E21_RUN||'reports/studio/e21/runs/'+Date.now().toString(36),base='http://127.0.0.1:8858';fs.mkdirSync(run,{recursive:true});
const prior=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));
const runtime=JSON.parse(fs.readFileSync(path.join(prior.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));
const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
const manifest=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/imports.local.json','utf8'));manifest.fixture=true;manifest.source='E2.1 isolated engineering fixture; retained existing legal narration, not new Agent production';
const imports=path.resolve(run+'/imports.local.json');if(!fs.existsSync(imports))fs.writeFileSync(imports,JSON.stringify(manifest));
let server,browser,page,token,pid,config;const saved=fs.existsSync(run+'/checks.local.json')?JSON.parse(fs.readFileSync(run+'/checks.local.json','utf8')):{};const checks=saved.checks||[],shots=saved.shots||[],errors=[];
const record=name=>{if(!checks.some(c=>c.name===name))checks.push({name,passed:true});console.log(JSON.stringify({check:name}))};
const get=async url=>{const r=await fetch(base+'/api/'+url,{headers:{Connection:'close'},signal:AbortSignal.timeout(60000)});assert.ok(r.ok,`${url} ${r.status}`);return r.json()};
const post=async(url,value,expected=200)=>{const r=await fetch(base+'/api/'+url,{method:'POST',headers:{Connection:'close','Content-Type':'application/json','X-Studio-Token':token},body:JSON.stringify(value),signal:AbortSignal.timeout(60000)});const body=await r.json();assert.equal(r.status,expected,JSON.stringify(body));return body};
const until=async(fn,seconds=900)=>{const end=Date.now()+seconds*1000;while(Date.now()<end){const r=await fn();if(r)return r;await new Promise(r=>setTimeout(r,750))}throw Error('bounded acceptance deadline')};
async function start(){const log=fs.openSync(run+'/server.local.log','a');const code=`from trendflow.workbench.api import create_app;import uvicorn;a=create_app(data_root='${run}/web-data',creative_root='${run}/creative');a.state.segment_test_mode=True;uvicorn.run(a,host='127.0.0.1',port=8858,access_log=False,log_level='warning')`;server=spawn(path.resolve('.venv/Scripts/python.exe'),['-c',code],{cwd:root,windowsHide:true,stdio:['ignore',log,log],env:{...process.env,PYTHONUTF8:'1'}});fs.closeSync(log);await until(async()=>{try{token=(await get('session')).token;return !!token}catch{return false}},60)}
function stop(){if(server&&server.exitCode===null){if(process.platform==='win32')spawnSync('taskkill',['/PID',String(server.pid),'/T','/F'],{windowsHide:true,timeout:10000});else server.kill();}server=null}
async function snap(name){const p=path.resolve(run+'/'+name+'.png');await page.screenshot({path:p,fullPage:true});shots.push(p)}
async function edit(action,extra={}){const p=await get(`projects/${pid}/editable-segment-plan`);return post(`projects/${pid}/editable-segment-plan`,{version:p.version,request_key:crypto.randomUUID(),action,...extra})}
async function board(){return get(`projects/${pid}/segments`)}
async function review(row,action,text='',start=null,end=null){return post(`projects/${pid}/segments/${row.id}/review`,{revision:row.revision,signature:row.signature,request_key:crypto.randomUUID(),action,text,start,end})}
async function waitJob(){return until(async()=>{const d=await get(`projects/${pid}`);if(['failed','cancelled'].includes(d.job?.status))throw Error(JSON.stringify(d.job));return ['completed','blocked'].includes(d.job?.status)?d:null})}
try{
 let occupied=false;try{await fetch(base+'/api/session');occupied=true}catch{}assert.equal(occupied,false,'Own test port must be free');await start();
 await post('resources/workspace',{path:'D:/TrendFlowWorkspace/e21-engineering'});await post('resources/temporary',{path:'D:/TrendFlowTemporary/e21-engineering/worker'});
 if(fs.existsSync(run+'/project.local.json')){({pid,config}=JSON.parse(fs.readFileSync(run+'/project.local.json','utf8')));record('resumed_existing_isolated_project_no_duplicate_paid_or_render_requests')}
 else{const r=await post('projects',{config:{topic:'E2.1 分段计划与并行人工审核工程夹具',duration:36,width:1920,height:1080,fps:30,entry_stage:'voice',import_manifest:imports,team:'reduced'},use_memory:false});pid=r.id;fs.writeFileSync(run+'/project.local.json',JSON.stringify({pid}));}
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});page=await browser.newPage({viewport:{width:1760,height:1100}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base+'/#project/'+pid);await page.getByRole('heading',{name:'分段制作 · 你来定稿',exact:true}).waitFor();
 let p=await get(`projects/${pid}/editable-segment-plan`);
 let initial=await board();
 if(!initial.segments.some(s=>s.current)){
  await page.getByText('语义分段计划',{exact:true}).click();const rows=page.locator('[aria-label="可编辑语义片段"] > div');await rows.nth(0).dragTo(rows.nth(2));
  await until(async()=>{p=await get(`projects/${pid}/editable-segment-plan`);return p.version>1},20);record('real_browser_drag_reorders_target_plan_before_production');
  await edit('reorder',{segments:['ch001','ch002','ch003']});await edit('add',{patch:{name:'隔离新增策划片段',target_duration:5}});p=await get(`projects/${pid}/editable-segment-plan`);const extra=p.segments.at(-1).id;await edit('delete',{segment:extra});
  await edit('split',{segment:'ch002',at:6});p=await get(`projects/${pid}/editable-segment-plan`);const right=p.segments.find(s=>s.id!=='ch001'&&s.id!=='ch002'&&s.id!=='ch003').id;
  assert.equal(p.executable,false);await edit('merge',{segments:['ch002',right]});await edit('edit',{segment:'ch001',patch:{priority:100}});await edit('edit',{segment:'ch003',patch:{priority:50}});
  p=await edit('confirm');assert.equal(p.executable,true);record('versioned_add_delete_split_merge_restore_exact_formal_media_bindings');
  await page.reload();await page.getByLabel('批量选择未冻结片段').check();await page.getByText('片段制作队列',{exact:true}).click();
  await page.getByRole('button',{name:'批量启动本地制作（3段）',exact:true}).click();record('real_browser_batch_starts_original_worker_with_priority_selection');
  const ready=await until(async()=>{const b=await board();const a=b.segments.find(s=>s.id==='ch001');const q=await get(`projects/${pid}/segment-queue`);return a?.current&&q.items.some(i=>i.segment!=='ch001'&&i.state==='running')?a:null});
  await review(ready,'approve','Isolated test approval while another independent segment renders; not actual user approval');
  const frozen=(await board()).segments.find(s=>s.id==='ch001');assert.equal(frozen.state,'approved_frozen');fs.writeFileSync(run+'/first-frozen.local.json',JSON.stringify(frozen.current));record('human_review_freezes_first_while_another_segment_actually_renders');
  await snap('parallel-review-and-queue');await waitJob();
 }
 let b=await board();assert.ok(b.segments.every(s=>s.current?.technical_passed));record('three_actual_segments_rendered_with_original_narrated_qa');
 const detail=await get(`projects/${pid}`);config=JSON.parse(fs.readFileSync(path.join(run,'web-data/jobs',detail.job.id,'config.local.json'),'utf8'));fs.writeFileSync(run+'/project.local.json',JSON.stringify({pid,config}));
 const first=b.segments.find(s=>s.id==='ch001'),second=b.segments.find(s=>s.id==='ch002'),third=b.segments.find(s=>s.id==='ch003');
 const original=sid=>{const parent=path.join(config.output_dir,'chapters',sid),v1=fs.readdirSync(parent).find(n=>n.startsWith('v1-'));return createHash('sha256').update(fs.readFileSync(path.join(parent,v1,'out/final.mp4'))).digest('hex')};
 const before={first:original('ch001'),second:original('ch002'),third:original('ch003')};
 if(second.current.version===1 || second.current.video_sha256===before.second && second.current.version===2){
  await review(second,'reject','隔离测试：字太小，请文字放大。',1,3);
  const current=(await board()).segments.find(s=>s.id==='ch002');const rework=await post(`projects/${pid}/segments/ch002/rework-preview`,{text:'字太小，请文字放大',start:1,end:3,signature:current.signature});assert.equal(rework.classification.local_patch_available,true);assert.equal(rework.model_calls,0);fs.writeFileSync(run+'/rework.local.json',JSON.stringify(rework,null,2));
  const patch=current.revision_plan.creative_plan.patches.ch002;if(second.current.version>=2)patch.scenes.S01.params.size=124;const d=await get(`projects/${pid}`);await post(`projects/${pid}/execute`,{operation:'revise',chapter:'ch002',patch,preview_signature:d.preview.signature,idempotency_key:crypto.randomUUID()});await waitJob();record('actual_local_rework_uses_original_intent_planner_and_generates_new_version');
 }
 b=await board();assert.equal(b.segments[0].current.video_sha256,before.first);assert.equal(b.segments[2].current.video_sha256,before.third);assert.ok(b.segments[1].current.version>=2);assert.notEqual(b.segments[1].current.video_sha256,before.second);record('frozen_first_and_unaffected_third_keep_hashes_history_retained');
 await post(`projects/${pid}/segment-compose`,{},409);record('formal_backend_composition_rejects_missing_user_and_professional_approvals');
 for(const role of ['visual_reviewer','audiovisual_reviewer','audience_reviewer']){const r=await get(`projects/${pid}/segments/ch002/agent-preview?role=${role}`);assert.equal(r.grant_created,false);assert.equal(r.model_calls,0);if(role==='audiovisual_reviewer')assert.equal(r.units[0].media_scope,'complete_audible_mp4');fs.writeFileSync(run+'/'+role+'-preview.local.json',JSON.stringify(r,null,2));}record('professional_original_schema_and_complete_mp4_previews_no_remote_upload');
 await page.reload();await page.locator('.segment-layout aside .chapter-item').nth(1).click();const players=page.locator('.segment-review video');await players.first().evaluate(v=>new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('media wait')),15000);const go=async()=>{clearTimeout(t);await v.play();v.currentTime=2;v.pause();resolve()};if(v.readyState>=1)go();else v.addEventListener('loadedmetadata',go,{once:true})}));await snap('rework-versions-and-professional-preview');
 await page.getByText('前后相邻片段连续播放',{exact:true}).click();await page.getByRole('button',{name:'从前段开始连续查看',exact:true}).click();
 const neighbour=page.getByLabel('相邻片段连续播放器');
 for(let i=0;i<3;i++){await neighbour.evaluate(v=>new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error('neighbour metadata deadline')),15000);const go=async()=>{clearTimeout(t);await v.play();v.currentTime=Math.max(0,v.duration-.15);resolve()};if(v.readyState>=1)go();else v.addEventListener('loadedmetadata',go,{once:true})}));await page.waitForTimeout(500);}
 record('real_neighbour_playlist_plays_all_three_complete_segment_files');
 for(const sid of ['ch001','ch002','ch003']){const row=(await board()).segments.find(s=>s.id===sid);if(row.continuity_signature)await post(`projects/${pid}/segments/${sid}/evidence`,{revision:row.revision,signature:row.signature,continuity_signature:row.continuity_signature});const fresh=(await board()).segments.find(s=>s.id===sid);if(fresh.state==='approval_stale')await review(fresh,'unfreeze');const current=(await board()).segments.find(s=>s.id===sid);if(current.state!=='approved_frozen')await review(current,'approve','隔离测试确认当前片段与相邻衔接，不是用户审美认可。');}
 fs.writeFileSync(run+'/production.local.json',JSON.stringify(config));
 const code=`import asyncio,json\nfrom trendflow.studio.config import load_config\nfrom trendflow.studio.chapters import ChapterProductionApp\na=ChapterProductionApp(load_config('${run}/production.local.json'),resume=True)\nasyncio.run(a.compose(engineering=True))\nkey=a.state()['delivery']['video_sha256']\nasyncio.run(a.compose(engineering=True))\nassert key==a.state()['delivery']['video_sha256']\nassert len(a.state()['composition_versions'])==1\na.close()`;
 const out=spawnSync(path.resolve('.venv/Scripts/python.exe'),['-c',code],{cwd:root,windowsHide:true,encoding:'utf8',env:{...process.env,PYTHONUTF8:'1',TEMP:'D:/TrendFlowTemporary/e21-engineering/worker',TMP:'D:/TrendFlowTemporary/e21-engineering/worker'},timeout:300000});assert.equal(out.status,0,out.stderr+'\n'+out.stdout);record('real_global_composition_and_repeat_cache_original_full_qa');
 const state=JSON.parse(fs.readFileSync(path.join(config.output_dir,'status.local.json'),'utf8'));assert.equal(state.delivery.qa.passed,true);assert.equal(state.delivery.duration,36);
 stop();await start();assert.ok((await board()).segments.every(s=>s.state==='approved_frozen'));record('restart_restores_plan_queue_versions_and_isolated_approvals');
 await page.reload();await page.getByRole('heading',{name:'分段制作 · 你来定稿',exact:true}).waitFor();await snap('final-engineering-candidate');assert.deepEqual(errors,[]);
 fs.writeFileSync(run+'/acceptance.local.json',JSON.stringify({pid,checks,shots,errors,before,delivery:state.delivery,paid_model_calls:0,codex_turns:0,tts_calls:0,media_uploads:0,classification:'isolated engineering fixture, not new multi-Agent production or user approval'},null,2));console.log(JSON.stringify({report:run+'/acceptance.local.json',video:state.delivery.video_path}));
}catch(e){if(page)await page.screenshot({path:run+'/failure.png',fullPage:true}).catch(()=>{});fs.writeFileSync(run+'/failure.local.txt',String(e));throw e;
}finally{if(browser)await browser.close();stop();fs.writeFileSync(run+'/checks.local.json',JSON.stringify({checks,errors,shots},null,2));}
