// Opt-in real localhost integration. Writes feedback only to an isolated test library.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
const root=process.cwd();
const chapterState=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));
const runtime=JSON.parse(fs.readFileSync(path.join(chapterState.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));
const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
const out=path.resolve('reports/studio/f1/browser');fs.mkdirSync(out,{recursive:true});
let browser;const errors=[],checks=[],screenshots=[];
try{
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});
 const context=await browser.newContext({viewport:{width:1600,height:1000}});const page=await context.newPage();
 page.on('pageerror',e=>errors.push(e.message));
 const wait=async title=>{await page.getByRole('heading',{name:title,exact:true}).waitFor({timeout:30000});await page.waitForTimeout(700);};
 const snap=async name=>{const file=path.join(out,name+'.png');await page.screenshot({path:file,fullPage:true});screenshots.push({page:name,path:file});};
 await page.goto('http://127.0.0.1:8855');await wait('让好想法，成为下一部作品。');
 for(const [slug,title] of [['home','让好想法，成为下一部作品。'],['produce','视频制作'],['agents','Agent团队'],['assets','创作素材库'],['memory','个人审美记忆'],['history','历史作品'],['settings','模型及系统设置']]){
  await page.goto('http://127.0.0.1:8855/#'+slug);await wait(title);await snap(slug);
  const over=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);assert.equal(over,false,'No horizontal page overflow: '+slug);
  checks.push({name:'page_'+slug,passed:true});
 }
 const records=await(await context.request.get('http://127.0.0.1:8855/api/projects')).json();
 const long=records.find(p=>p.duration===36),short=records.find(p=>p.title.includes('V3'));assert.ok(long&&short);
 for(const item of [short,long]){
  await page.goto('http://127.0.0.1:8855/#project/'+item.id);await page.getByRole('heading',{name:item.title,exact:true}).waitFor();
  const player=page.getByLabel('项目实际视频播放器');await player.waitFor();
  const media=await player.evaluate(async v=>{await new Promise((resolve,reject)=>{if(v.readyState>=1)resolve();else{v.addEventListener('loadedmetadata',resolve,{once:true});v.addEventListener('error',reject,{once:true});}});v.currentTime=3;await new Promise(resolve=>v.addEventListener('seeked',resolve,{once:true}));await v.play();await new Promise(resolve=>setTimeout(resolve,500));v.pause();return {duration:v.duration,currentTime:v.currentTime,width:v.videoWidth,height:v.videoHeight};});
  assert.ok(media.currentTime>3&&media.width===1920);checks.push({name:'play_seek_'+Math.round(media.duration),passed:true,...media});
 }
 await snap('production-detail');
 const details=await(await context.request.get('http://127.0.0.1:8855/api/projects/'+long.id)).json();
 const range=await context.request.get('http://127.0.0.1:8855'+details.videos[0].url,{headers:{Range:'bytes=1024-2047'}});assert.equal(range.status(),206);assert.equal((await range.body()).length,1024);checks.push({name:'range_request',passed:true});
 await page.setViewportSize({width:1024,height:768});await page.goto('http://127.0.0.1:8855/#assets');await wait('创作素材库');await snap('assets-1024');assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2),false);
 await page.setViewportSize({width:760,height:900});await page.goto('http://127.0.0.1:8855/#memory');await wait('个人审美记忆');await snap('memory-760');assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2),false);
 checks.push({name:'responsive_1024_760',passed:true});
 if(process.argv.includes('--screenshots-only')){
  fs.writeFileSync(path.join(out,'pages-final.local.json'),JSON.stringify({checks,errors,screenshots,scope:'read-only actual local pages'},null,2));
  assert.equal(errors.length,0,errors.join(';'));await browser.close();browser=null;console.log(JSON.stringify({screenshots:screenshots.length,checks:checks.length,errors:0}));process.exit(0);
 }
 // An isolated server, never the personal database, receives all mutation checks.
 await page.setViewportSize({width:1600,height:1000});await page.goto('http://127.0.0.1:8856/#memory');await wait('个人审美记忆');
 const session=await(await context.request.get('http://127.0.0.1:8856/api/session')).json();
 const post=async(url,body)=>{const response=await context.request.post('http://127.0.0.1:8856/api/'+url,{headers:{'X-Studio-Token':session.token},data:body});return {status:response.status(),body:await response.json()};};
 await page.getByLabel('自然语言偏好').fill('F.1隔离测试：不要将这条偏好写入真实个人库');await page.getByRole('button',{name:'保存为候选',exact:true}).click();await page.getByRole('status').waitFor();
 let prefs=await(await context.request.get('http://127.0.0.1:8856/api/preferences')).json();let memory=prefs.find(p=>p.text.startsWith('F.1隔离测试'));assert.equal(memory.status,'candidate');assert.equal(memory.origin,'ai_inferred');
 await post('preferences/'+memory.id,{action:'confirm'});await post('preferences/'+memory.id,{action:'edit',patch:{text:'F.1隔离测试修改'}});await post('preferences/'+memory.id,{action:'rollback',version:1});prefs=await(await context.request.get('http://127.0.0.1:8856/api/preferences')).json();assert.equal(prefs.find(p=>p.id===memory.id).status,'candidate');await post('preferences/'+memory.id,{action:'delete'});checks.push({name:'preference_create_confirm_edit_rollback_delete',passed:true});
 await page.goto('http://127.0.0.1:8856/#produce');await wait('视频制作');await page.getByRole('button',{name:'创建视频项目',exact:true}).click();
 await page.getByLabel('视频主题',{exact:true}).fill('F.1网页本地真实渲染验收（隔离工程）');await page.getByLabel('从哪里开始').selectOption('voice');await page.getByPlaceholder('本机现有导入清单绝对路径').fill(path.join(root,'reports/studio/f1/input.imports.local.json'));await page.getByLabel('目标时长（秒）').fill('12');
 await page.getByRole('button',{name:'预览生产计划',exact:true}).click();await page.getByRole('heading',{name:'确认生产计划',exact:true}).waitFor();await snap('plan-confirmation');
 await page.getByRole('button',{name:'确认并保存项目',exact:true}).click();await page.waitForURL(/#project\/[a-f0-9]{32}$/);await page.getByRole('heading',{name:'F.1网页本地真实渲染验收（隔离工程）',exact:true}).waitFor();
 const pid=page.url().split('project/')[1];const detail=await(await context.request.get('http://127.0.0.1:8856/api/projects/'+pid)).json();assert.ok(detail.preview.executable);
 const key=crypto.randomUUID();const input={preview_signature:detail.preview.signature,idempotency_key:key,operation:'run'};
 const launching=page.waitForRequest(r=>r.url().endsWith('/execute')&&r.method()==='POST');await page.getByRole('button',{name:'确认启动本地工程',exact:true}).click();const exact=(await launching).postDataJSON();
 await page.waitForTimeout(1500);let started=await(await context.request.get('http://127.0.0.1:8856/api/projects/'+pid)).json();assert.ok(started.job);
 // Replay the exact registered key, not a new run. Database holds one job.
 const replay=await post('projects/'+pid+'/execute',exact);assert.equal(replay.status,200);assert.equal(replay.body.deduplicated,true);checks.push({name:'exact_request_idempotency',passed:true});
 const dupe=await post('projects/'+pid+'/execute',input);assert.equal(dupe.status,409);checks.push({name:'active_duplicate_blocked',passed:true});
 await page.reload();await page.getByRole('heading',{name:'F.1网页本地真实渲染验收（隔离工程）',exact:true}).waitFor();assert.ok((await(await context.request.get('http://127.0.0.1:8856/api/projects/'+pid)).json()).job);checks.push({name:'refresh_recovers_running_job',passed:true});
 fs.writeFileSync(path.join(out,'browser.local.json'),JSON.stringify({checks,errors,screenshots,project_id:pid,production_status:'running; completion checked separately',model_calls:0,tts_calls:0,remote_uploads:0},null,2));
 assert.equal(errors.length,0,errors.join(';'));console.log(JSON.stringify({checks:checks.length,errors:errors.length,project_id:pid,screenshots:screenshots.length}));
}finally{await browser?.close();}
