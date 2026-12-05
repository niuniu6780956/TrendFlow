// Opt-in local browser evidence. No server, remote request, Agent or model call.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
const project=path.resolve(process.argv[2]);
const state=JSON.parse(fs.readFileSync(path.join(project,'status.local.json'),'utf8'));
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const rows=[];let browser;
try{
 for(const [id,ch] of Object.entries(state.chapters)){
  const root=path.resolve(ch.workspace),runtime=JSON.parse(fs.readFileSync(path.join(root,'requirements/runtime.json'),'utf8'));
  if(!browser){const {chromium}=createRequire(path.join(runtime.node_modules,'package.json'))('playwright');browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,args:['--force-color-profile=srgb']});}
  const context=await browser.newContext({viewport:{width:1920,height:1080},serviceWorkers:'block',acceptDownloads:false});
  await context.route('**/*',async r=>{
   const url=new URL(r.request().url());if(url.origin!=='https://trendflow.local')return r.abort();
   const file=path.resolve(root,'.'+decodeURIComponent(url.pathname));
   if(!file.startsWith(root+path.sep)||!['src','assets','audio'].includes(path.relative(root,file).split(path.sep)[0])||!fs.existsSync(file)||!fs.statSync(file).isFile()||!fs.realpathSync(file).startsWith(root+path.sep))return r.fulfill({status:404,body:'denied'});
   const mime={'.html':'text/html','.js':'text/javascript','.ttf':'font/ttf','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg'};
   return r.fulfill({body:fs.readFileSync(file),contentType:mime[path.extname(file)]||'application/octet-stream',headers:{'Content-Security-Policy':"default-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; frame-src 'none'"}});
  });
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('https://trendflow.local/src/index.html');await page.waitForFunction(()=>window.READY===true,{},{timeout:30000});
  const data=JSON.parse(fs.readFileSync(path.join(root,'src/data.js'),'utf8').replace(/^export default /,'').trim().replace(/;$/,''));
  for(const scene of data.chapters[0].scenes){
   const times=[.25,.5,.75].map(x=>scene.start+(scene.end-scene.start)*x),hashes=[];
   const screenshot=async t=>{await page.evaluate(t=>window.render(t),t);if(errors.length)throw Error(errors.join(';'));return page.screenshot({type:'png'});};
   for(const t of times)hashes.push(hash(await screenshot(t)));
   for(let i=times.length-1;i>=0;i--){await screenshot(.001);if(hash(await screenshot(times[i]))!==hashes[i])throw Error('Non-deterministic component '+scene.component);}
   rows.push({chapter:id,shot:scene.id,component:scene.component,times,hashes,source_sha256:hash(fs.readFileSync(path.join(root,'src/components.js'))),passed:true});
  }
  await context.close();
 }
 const report={passed:true,browser:'real Chrome, sandbox enabled',external_requests:0,formal_agent_calls:0,cases:rows,unique_components:[...new Set(rows.map(x=>x.component))],user_approval:false};
 fs.writeFileSync(path.join(project,'component-browser-check.local.json'),JSON.stringify(report,null,2));
 console.log(JSON.stringify({passed:true,cases:rows.length,components:report.unique_components.length}));
}finally{await browser?.close();}
