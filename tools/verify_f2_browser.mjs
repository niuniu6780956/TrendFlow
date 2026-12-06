// Opt-in real Chrome failure testing. Owns/restarts only its isolated localhost server.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createRequire} from 'node:module';
const root=process.cwd(),base='http://127.0.0.1:8857';
const out=path.resolve('reports/studio/f2/browser');fs.mkdirSync(out,{recursive:true});
const state=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));
const runtime=JSON.parse(fs.readFileSync(path.join(state.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));
const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
let server,browser;const checks=[],errors=[],screenshots=[];
const code="from trendflow.workbench.api import create_app;import uvicorn;uvicorn.run(create_app(data_root='reports/studio/f2/web-data',creative_root='reports/studio/f2/creative'),host='127.0.0.1',port=8857,access_log=False,log_level='warning')";
async function start(){
 server=spawn(path.resolve('.venv/Scripts/python.exe'),['-c',code],{cwd:root,windowsHide:true,stdio:['ignore','ignore','ignore'],env:{...process.env,PYTHONUTF8:'1'}});
 for(let i=0;i<60;i++){try{if((await fetch(base+'/api/session')).ok)return;}catch{}await new Promise(r=>setTimeout(r,250));}
 throw new Error('Isolated server startup failed');
}
async function stop(){if(server&&server.exitCode===null){const p=server;await new Promise(r=>{p.once('exit',r);p.kill();});}server=null;}
const record=name=>checks.push({name,passed:true});
try{
 // Refuse an existing listener so restart cannot target an unrelated service.
 let busy=false;try{await fetch(base+'/api/session');busy=true;}catch{}assert.equal(busy,false,'Port 8857 must be free');
 await start();browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});
 const context=await browser.newContext({viewport:{width:1600,height:1000}}),page=await context.newPage();
 page.on('pageerror',e=>errors.push(e.message));
 const wait=async title=>{await page.getByRole('heading',{name:title,exact:true}).waitFor({timeout:30000});await page.waitForTimeout(500);};
 const snap=async name=>{const file=path.join(out,name+'.png');await page.screenshot({path:file,fullPage:true});screenshots.push({page:name,path:file});};
 for(const [slug,title] of [['home','让好想法，成为下一部作品。'],['produce','视频制作'],['agents','Agent团队'],['assets','创作素材库'],['memory','个人审美记忆'],['history','历史作品'],['settings','模型及系统设置']]){
  await page.goto(base+'/#'+slug);await wait(title);await snap(slug);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2),false,'Page overflow '+slug);record('page_'+slug);
 }
 const records=await(await context.request.get(base+'/api/projects?limit=200')).json();
 const long=records.find(p=>p.duration===36),short=records.find(p=>p.title.includes('V3'));assert.ok(long&&short);
 for(const p of [short,long]){
  await page.goto(base+'/#project/'+p.id);await wait(p.title);const video=page.locator('video').first();
  await video.evaluate(async v=>{if(v.readyState<1)await new Promise((r,j)=>{v.onloadedmetadata=r;v.onerror=j;});v.currentTime=2;await v.play();});
  await page.waitForTimeout(500);assert.equal(await video.evaluate(v=>v.currentTime>2),true);await video.evaluate(v=>v.pause());await snap('player-'+(p===long?'36s':'10s'));
  const d=await(await context.request.get(base+'/api/projects/'+p.id)).json();
  const media=await context.request.get(base+d.videos[0].url,{headers:{Range:'bytes=0-1023'}});assert.equal(media.status(),206);assert.equal((await media.body()).length,1024);
 }record('actual_video_play_seek_range');
 const versions=records.find(p=>p.videos.length>=2&&p.kind!=='historical');assert.ok(versions);
 await page.goto(base+'/#project/'+versions.id);await wait(versions.title);
 const select=page.getByLabel('视频版本');await select.selectOption('0');await page.waitForTimeout(800);const first=await page.locator('video').first().getAttribute('src');
 await select.selectOption('1');await page.waitForTimeout(800);const second=await page.locator('video').first().getAttribute('src');assert.notEqual(first,second);
 await page.reload();await wait(versions.title);record('actual_version_switch_and_refresh');
 for(const [w,h,slug,title] of [[1024,768,'assets','创作素材库'],[760,900,'memory','个人审美记忆']]){
  await page.setViewportSize({width:w,height:h});await page.goto(base+'/#'+slug);await wait(title);await snap('responsive-'+w);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2),false);
 }record('responsive');await page.setViewportSize({width:1600,height:1000});
 // Non-JSON, empty JSON and transport failures must leave a visible, usable shell.
 for(const [name,mode] of [['non_json','html'],['empty_body','empty'],['network_disconnect','abort']]){
  const route=async r=>mode==='abort'?r.abort():r.fulfill({status:mode==='html'?502:200,contentType:mode==='html'?'text/html':'application/json',body:mode==='html'?'<h1>Bad Gateway</h1>':''});
  await page.route('**/api/projects',route);await page.goto(base+'/#home');await page.reload();await wait('让好想法，成为下一部作品。');
  await page.getByRole('alert').filter({hasText:/服务|连接|数据/}).waitFor();await snap('error-'+name);
  await page.unroute('**/api/projects',route);record(name);
 }
 const slowRead=async r=>{await new Promise(resolve=>setTimeout(resolve,25000));try{await r.fulfill({status:200,contentType:'application/json',body:'[]'});}catch{}};
 await page.route('**/api/projects',slowRead);await page.reload();await page.getByRole('alert').filter({hasText:'读取超时'}).waitFor({timeout:27000});await snap('read-timeout');
 await page.unroute('**/api/projects',slowRead);record('bounded_read_timeout');
 // Detail read failure: no perpetual spinner, an explicit retry restores it.
 await page.route('**/api/projects/'+long.id,async r=>r.fulfill({status:500,contentType:'text/html',body:'failed'}));
 await page.goto(base+'/#project/'+long.id);await page.getByRole('button',{name:'重新读取项目'}).waitFor();await snap('project-load-error');
 await page.unroute('**/api/projects/'+long.id);await page.getByRole('button',{name:'重新读取项目'}).click();await wait(long.title);record('detail_error_retry');
 // Same tab keeps its old token across a real service restart. No automatic replay.
 await page.goto(base+'/#memory');await wait('个人审美记忆');await stop();await start();
 let writes=0;page.on('request',r=>{if(r.url()===base+'/api/preferences'&&r.method()==='POST')writes++;});
 await page.getByLabel('自然语言偏好').fill('F2 isolated restart regression');await page.getByRole('button',{name:'保存为候选',exact:true}).click();
 await page.getByRole('alert').filter({hasText:'未自动重发'}).waitFor();assert.equal(writes,1);
 let memories=await(await context.request.get(base+'/api/preferences')).json();assert.equal(memories.some(p=>p.text==='F2 isolated restart regression'),false);record('restart_refreshes_session_without_write_replay');
 await page.getByRole('button',{name:'保存为候选',exact:true}).click();await page.getByRole('status').filter({hasText:'已保存'}).waitFor();
 memories=await(await context.request.get(base+'/api/preferences')).json();const memory=memories.find(p=>p.text==='F2 isolated restart regression');assert.ok(memory);record('explicit_retry_writes_isolated_db');
 const token=(await(await context.request.get(base+'/api/session')).json()).token;
 await context.request.post(base+'/api/preferences/'+memory.id,{headers:{'X-Studio-Token':token},data:{action:'delete'}});
 // Actual synthetic PNG import, filtered-list mutations, and authorization refusal.
 const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAGAAAABgCAIAAABt+uBvAAAA10lEQVR4nO3SMRHAIAAEQYgfvKATlVEAZ2C3/e7m59pncPc9NgRqHhQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJAQaAgUBAoCBQECgIFgYJA4+0H+eAB5322V3UAAAAASUVORK5CYII=','base64');
 const imported=await context.request.post(base+'/api/import-asset',{headers:{'X-Studio-Token':token},multipart:{file:{name:'F2-isolated.png',mimeType:'image/png',buffer:png},metadata:JSON.stringify({kind:'visual',name:'F2 isolated visual',description:'isolated synthetic blue square',source:'F2 synthetic local fixture',rights:'unknown'})}});
 assert.equal(imported.status(),200);const asset=(await imported.json()).id;
 await context.request.post(base+'/api/assets/'+asset,{headers:{'X-Studio-Token':token},data:{action:'rollback',version:1}});
 assert.equal((await context.request.post(base+'/api/assets/'+asset,{headers:{'X-Studio-Token':token},data:{action:'approve',patch:{confirmed:true}}})).status(),409);
 await page.goto(base+'/#assets');await page.reload();await wait('创作素材库');await page.getByLabel('搜索素材').fill('F2 isolated visual');await page.getByRole('button',{name:'检索',exact:true}).click();
 const favorite=page.getByRole('button',{name:'收藏F2 isolated visual',exact:true});await favorite.waitFor();
 let detail=await(await context.request.get(base+'/api/assets/'+asset)).json();const oldFavorite=!!detail.metadata.favorite;await favorite.click();
 await page.waitForFunction(({name,old})=>document.querySelector(`[aria-label="收藏${name}"]`)?.classList.contains('favorited')!==old,{name:'F2 isolated visual',old:oldFavorite});
 await page.getByRole('button',{name:'F2 isolated visual',exact:true}).click();await page.getByRole('button',{name:'归档',exact:true}).click();
 await page.getByRole('button',{name:'收藏F2 isolated visual',exact:true}).waitFor({state:'detached'});
 await page.getByRole('button',{name:'清除筛选',exact:true}).click();
 await page.waitForFunction(()=>[...document.querySelectorAll('.asset-tile')].some(e=>e.textContent.includes('F2 isolated visual')&&e.textContent.includes('已归档')));
 detail=await(await context.request.get(base+'/api/assets/'+asset)).json();assert.equal(detail.metadata.lifecycle,'archived');await snap('asset-search-favorite-archive');record('filtered_asset_favorite_archive_and_rights_gate');
 // Slow identical writes are coalesced, not charged or stored twice.
 await page.goto(base+'/#memory');await wait('个人审美记忆');let duplicateWrites=0;
 const delay=async r=>{if(r.request().method()==='POST'){duplicateWrites++;await new Promise(r=>setTimeout(r,700));}await r.continue();};
 await page.route('**/api/preferences',delay);await page.getByLabel('自然语言偏好').fill('F2 isolated duplicate write');
 await page.getByRole('button',{name:'保存为候选',exact:true}).dblclick();await page.getByRole('status').filter({hasText:'已保存'}).waitFor();await page.unroute('**/api/preferences',delay);assert.equal(duplicateWrites,1);
 memories=await(await context.request.get(base+'/api/preferences')).json();const duplicates=memories.filter(p=>p.text==='F2 isolated duplicate write');assert.equal(duplicates.length,1);
 await context.request.post(base+'/api/preferences/'+duplicates[0].id,{headers:{'X-Studio-Token':token},data:{action:'delete'}});record('duplicate_write_coalesced');
 assert.equal(errors.length,0,errors.join('; '));
}catch(e){checks.push({name:'browser_failure',passed:false,reason:String(e)});throw e;}
finally{
 fs.writeFileSync(path.join(out,'results.local.json'),JSON.stringify({checks,errors,screenshots,model_calls:0,tts_calls:0,remote_uploads:0,feedback_scope:'isolated F2 database'},null,2));
 await browser?.close();await stop();console.log(JSON.stringify({checks:checks.length,errors:errors.length,screenshots:screenshots.length}));
}
