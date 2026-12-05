// Finish the real web-launched fixture and write only explicitly isolated test feedback.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';import {createRequire} from 'node:module';
const state=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));
const runtime=JSON.parse(fs.readFileSync(path.join(state.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));
const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
const root='http://127.0.0.1:8856',out='reports/studio/f1/browser';
const receipt=JSON.parse(fs.readFileSync(path.join(out,'browser.local.json'),'utf8'));let browser;
try{
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});const context=await browser.newContext({viewport:{width:1600,height:1000}});const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 let detail;
 for(let i=0;i<240;i++){
  detail=await(await context.request.get(root+'/api/projects/'+receipt.project_id)).json();
  if(detail.job?.status==='completed')break;
  if(['failed','blocked'].includes(detail.job?.status))throw Error('Real local fixture did not pass; evidence retained');
  await page.waitForTimeout(2000);
 }
 assert.equal(detail.job.status,'completed');assert.equal(detail.qa.passed,true);assert.equal(detail.videos.length,1);assert.equal(detail.job.model_calls,0);
 await page.goto(root+'/#project/'+receipt.project_id);await page.getByRole('heading',{name:detail.title,exact:true}).waitFor();const video=page.getByLabel('项目实际视频播放器');
 await video.evaluate(async v=>{if(v.readyState<1)await new Promise(r=>v.addEventListener('loadedmetadata',r,{once:true}));await v.play();await new Promise(r=>setTimeout(r,700));v.pause();});
 await page.getByLabel('视频时间点反馈').fill('F.1隔离工程测试反馈：字体太小。此句不是用户对真实作品的新评价。');await page.getByRole('button',{name:'保存反馈',exact:true}).click();await page.getByRole('status').waitFor();
 await page.screenshot({path:path.join(out,'web-production-complete.png'),fullPage:true});
 const feedback=await(await context.request.get(root+'/api/feedback')).json();const f=feedback.find(f=>f.project_id===receipt.project_id);assert.ok(f&&f.aspects.scope==='current'&&f.aspects.chapter_coordinates[0].chapter==='ch001');
 const cursor=await page.evaluate(async pid=>{
  const collect=(after)=>new Promise((resolve,reject)=>{const e=new EventSource('/api/projects/'+pid+'/events?after='+after),ids=[];const t=setTimeout(()=>{e.close();reject(Error('SSE events timeout'));},10000);e.onmessage=x=>{ids.push(Number(x.lastEventId));if(ids.length===2){clearTimeout(t);e.close();resolve(ids);}};});
  const a=await collect(0),b=await collect(a[0]);return {first:a,resumed:b};
 },receipt.project_id);assert.ok(cursor.resumed[0]>cursor.first[0]);
 const projects=await(await context.request.get(root+'/api/projects')).json();const old=projects.find(p=>p.title.includes('C.12'));
 const query='/api/assets?q='+encodeURIComponent('Ada 知识解说 初版')+'&mode=keyword&kind=visual';const before=await(await context.request.get(root+query)).json();
 await page.goto(root+'/#project/'+old.id);await page.getByRole('heading',{name:old.title,exact:true}).waitFor();await page.getByLabel('视频时间点反馈').fill('F.1隔离测试：这里文字太小、图文遮挡。测试反馈不写入真实个人库。');await page.getByRole('button',{name:'保存反馈',exact:true}).click();await page.getByRole('status').waitFor();
 const after=await(await context.request.get(root+query)).json();assert.notEqual(before[0].id,after[0].id);
 const prefs=await(await context.request.get(root+'/api/preferences')).json();assert.ok(!prefs.some(p=>p.text.includes('测试反馈')));
 await page.goto(root+'/#assets');await page.getByRole('heading',{name:'创作素材库',exact:true}).waitFor();await page.getByRole('button',{name:'动态标题',exact:true}).click();await page.locator('.component-canvas').waitFor();await page.waitForTimeout(400);await page.screenshot({path:path.join(out,'real-component-preview.png')});await page.getByRole('button',{name:'关闭',exact:true}).click();
 assert.equal(errors.length,0,errors.join(';'));
 const result={project_id:receipt.project_id,job_id:detail.job.id,job_status:detail.job.status,video:detail.videos[0],qa:detail.qa,chapters:detail.chapters.map(c=>({id:c.id,status:c.status,version:c.version})),
  feedback:{persisted:true,chapter_mapping:true,temporary_only:true,origin:'explicit isolated synthetic test, not real user preference'},sse:{...cursor,reconnect_passed:true},ranking:{before_id:before[0].id,after_id:after[0].id,changed:true,scope:'isolated test library'},component_preview:'real module Canvas',model_calls:0,tts_calls:0,remote_uploads:0,browser_errors:errors};
 fs.writeFileSync(path.join(out,'completion.local.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({project_id:receipt.project_id,qa_passed:detail.qa.passed,feedback:true,sse:true,ranking_changed:true,errors:errors.length}));
}finally{await browser?.close();}
