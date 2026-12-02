// Companion diagnostics for the existing engine; does not change rendering.
import fs from 'node:fs';import path from 'node:path';import {createRequire} from 'node:module';
const root=process.cwd(),require=createRequire(path.join(process.env.TRENDFLOW_DIAGNOSTIC_MODULES,'package.json'));
const {chromium}=require('playwright'),report={errors:[],failed_requests:[],console_errors:[]};
const browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true});
try{
 const context=await browser.newContext({viewport:{width:1920,height:1080},serviceWorkers:'block'});
 await context.route('**/*',async route=>{
  const url=route.request().url();if(!url.startsWith('https://trendflow.local/'))return route.abort();
  const file=path.resolve(root,'.'+decodeURIComponent(new URL(url).pathname));
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()||!fs.realpathSync(file).startsWith(root+path.sep)||!['src','assets','audio'].includes(path.relative(root,file).split(path.sep)[0]))return route.fulfill({status:404,body:'Missing local asset'});
  const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.ttf':'font/ttf','.wav':'audio/wav','.png':'image/png','.svg':'image/svg+xml'};
  return route.fulfill({status:200,body:fs.readFileSync(file),contentType:mime[path.extname(file)]||'application/octet-stream',headers:{'Content-Security-Policy':"default-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; frame-src 'none'"}});
 });
 const page=await context.newPage();page.on('pageerror',e=>report.errors.push(e.message));page.on('requestfailed',r=>report.failed_requests.push({url:r.url(),error:r.failure()?.errorText}));page.on('console',m=>{if(m.type()==='error')report.console_errors.push(m.text())});
 await page.goto('https://trendflow.local/src/index.html?w=1920&h=1080');await page.waitForTimeout(1500);
 report.contract=await page.evaluate(()=>({READY:window.READY===true,render:typeof window.render,DUR:window.DUR??null}));
 fs.writeFileSync('qa/page-diagnostics.json',JSON.stringify(report,null,2));console.log(JSON.stringify(report));
}finally{await browser.close()}
