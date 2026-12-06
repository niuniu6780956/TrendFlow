// Real Studio production preview only. No content confirmation, fee grant or execution is submitted.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';import {spawn} from 'node:child_process';import {createRequire} from 'node:module';
const root=process.cwd(),base='http://127.0.0.1:8858',out=path.resolve('reports/studio/e1/browser');fs.mkdirSync(out,{recursive:true});
process.env.TEMP='D:/TrendFlowTemporary/e1-production';process.env.TMP=process.env.TEMP;
const project=JSON.parse(fs.readFileSync('reports/studio/e1/project.local.json','utf8')).project;
const old=JSON.parse(fs.readFileSync('reports/production/d4-multichapter/project/status.local.json','utf8'));const runtime=JSON.parse(fs.readFileSync(path.join(old.chapters.ch001.workspace,'requirements/runtime.json'),'utf8'));const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');
let server,browser;const checks=[],errors=[],writes=[];
try{
 let occupied=false;try{await fetch(base+'/api/session');occupied=true}catch{}assert.equal(occupied,false,'Do not replace an existing service');
 const code="from trendflow.workbench.api import create_app;import uvicorn;uvicorn.run(create_app(allow_worker=False),host='127.0.0.1',port=8858,access_log=False,log_level='warning')";
 server=spawn(path.resolve('.venv/Scripts/python.exe'),['-c',code],{cwd:root,windowsHide:true,stdio:'ignore',env:{...process.env,PYTHONUTF8:'1'}});
 for(let i=0;i<80;i++){try{if((await fetch(base+'/api/session')).ok)break}catch{}await new Promise(r=>setTimeout(r,250))}
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});const page=await browser.newPage({viewport:{width:1800,height:1100}});page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(r.method()==='POST')writes.push(r.url())});
 await page.goto(base+'/#project/'+project);await page.getByRole('button',{name:'正式生产计划与授权',exact:true}).click();await page.getByText('路线A：外部资料与双稿',{exact:true}).waitFor();checks.push('real_saved_project_route_A_formal_entry');
 await page.getByText('审阅待确认研究与文稿',{exact:true}).click();assert.ok((await page.locator('.production-consent').innerText()).includes('同一道计算，为什么要反复做'));checks.push('actual_draft_sources_and_claims_visible');
 const actual=await (await fetch(base+'/api/projects/'+project+'/production-plan')).json();assert.equal(await page.getByRole('button',{name:'确认本版研究资料与双稿（不授权收费）',exact:true}).count(),actual.prepared_content.confirmed?0:1);checks.push(actual.prepared_content.confirmed?'explicit_user_content_confirmation_persisted':'separate_content_confirmation_visible_not_clicked');
 assert.equal(await page.getByRole('button',{name:'保存本次范围授权',exact:true}).isDisabled(),true);assert.equal(await page.getByRole('button',{name:'按此授权启动生产',exact:true}).isDisabled(),true);checks.push('billable_confirmation_and_start_blocked');
 const text=await page.locator('.production-consent').innerText();assert.ok(text.includes('gpt-5.6-sol')&&text.includes('gpt-6.1-sol')&&text.includes('gemini-4-neon'));checks.push('actual_downstream_models_and_scope_visible');
 await page.screenshot({path:path.join(out,'formal-entry-and-draft.png'),fullPage:true});await page.reload();await page.getByRole('button',{name:'正式生产计划与授权',exact:true}).click();await page.getByText('路线A：外部资料与双稿',{exact:true}).waitFor();checks.push('refresh_preserves_project_without_execution');
 assert.equal(errors.length,0);assert.equal(writes.length,0);checks.push('no_confirmation_grant_job_or_external_model_post');console.log(JSON.stringify({project,checks,errors,writes}));
}finally{fs.writeFileSync(path.join(out,'results.local.json'),JSON.stringify({project,checks,errors,writes,models:0,tts:0,uploads:0},null,2));await browser?.close();if(server&&server.exitCode===null)await new Promise(r=>{server.once('exit',r);server.kill()})}
