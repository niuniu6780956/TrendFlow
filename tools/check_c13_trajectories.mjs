// Host-only, fixed offline origin and original Chrome sandbox. No model execution.
import fs from 'node:fs';import path from 'node:path';import crypto from 'node:crypto';import{createRequire}from'node:module';
const root=process.cwd(),runtime=JSON.parse(fs.readFileSync('requirements/runtime.json','utf8'));
const req=createRequire(path.join(runtime.node_modules,'package.json')),{chromium}=req('playwright');
let browser;
try{
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,args:['--force-color-profile=srgb']});
 const ctx=await browser.newContext({viewport:{width:1920,height:1080},serviceWorkers:'block'});
 await ctx.route('**/*',async r=>{
  const url=r.request().url();if(!url.startsWith('https://trendflow.local/'))return r.abort();
  let p;try{p=path.resolve(root,'.'+decodeURIComponent(new URL(url).pathname));}catch{return r.abort()}
  if(!p.startsWith(root+path.sep)||!fs.existsSync(p)||!fs.statSync(p).isFile()||!fs.realpathSync(p).startsWith(root+path.sep)||!['src','assets','audio'].includes(path.relative(root,p).split(path.sep)[0]))return r.fulfill({status:404,body:'Missing'});
  const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.ttf':'font/ttf','.json':'application/json'};
  return r.fulfill({status:200,body:fs.readFileSync(p),contentType:mime[path.extname(p)]||'application/octet-stream',headers:{'Content-Security-Policy':"default-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'"}});
 });
 const page=await ctx.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('https://trendflow.local/src/index.html');await page.waitForFunction(()=>window.READY===true,{},{timeout:30000});
 const frames=await page.evaluate(()=>{
  const result=[];const overlaps=(a,b)=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
  for(let f=0;f<300;f++){
   const t=f/30;window.render(t);
   const visible=[...document.querySelectorAll('[data-zone], [data-role="caption"]')].filter(el=>{let s=getComputedStyle(el),b=el.getBoundingClientRect();return s.display!=='none'&&Number(s.opacity)>.05&&b.width>0&&el.textContent.trim()});
   const entries=visible.map(el=>{const range=document.createRange();range.selectNodeContents(el);const r=range.getBoundingClientRect();return{id:el.id,rect:{left:r.left,right:r.right,top:r.top,bottom:r.bottom}}});
   const collisions=[];for(let i=0;i<entries.length;i++)for(let j=i+1;j<entries.length;j++)if(overlaps(entries[i].rect,entries[j].rect))collisions.push([entries[i].id,entries[j].id]);
   const out=entries.filter(e=>e.rect.left<54||e.rect.right>1866||e.rect.top<32||e.rect.bottom>1048).map(e=>e.id);
   // SVG filled-paper bounding boxes are conservative; report warnings for text
   // intersections, not false guarantees about transparent/curved silhouettes.
   const paper=document.querySelector('#ribbon');let p=paper?.getBoundingClientRect();
   if(!p&&window.stateAt){const s=window.stateAt(t),v=s.p;
    if(Array.isArray(v))p={left:Math.min(v[0],v[10]-55),right:v[4]+30,top:Math.min(v[1],v[3]-20,v[11]-100),bottom:Math.max(v[7],v[9]+30)};
    else if(s.paper){const q=s.paper,c=s.camera??{scale:1,x:0,y:0};const x=v=>960+(v-960)*c.scale+c.x,y=v=>480+(v-480)*c.scale+c.y;p={left:x(q.x-18),right:x(q.x+q.w+12),top:y(q.y-q.bend),bottom:y(q.y+q.h+q.bend)};}
   }
   const paperText=p?entries.filter(e=>e.id!=='caption'&&overlaps(e.rect,p)).map(e=>e.id):[];
   result.push({f,t,collisions,out,paper_bbox_intersections:paperText,entries});
  }return result;
 });
 const report={passed:!errors.length&&frames.every(f=>!f.collisions.length&&!f.out.length),sampled_frames:300,
  text_collisions:frames.filter(f=>f.collisions.length),safe_frame_failures:frames.filter(f=>f.out.length),
  paper_bbox_warnings:frames.filter(f=>f.paper_bbox_intersections.length).map(f=>({t:f.t,ids:f.paper_bbox_intersections})),
  errors,method:'Actual Chrome DOM text ranges at every frame; paper bounding-box intersections conservative warnings, inspect real contour screenshots separately.'};
 fs.writeFileSync('qa/trajectory-checks.json',JSON.stringify(report,null,2));
 for(const [i,t]of[.5,1.5,2.8,4.1,4.5,4.9,6.7,8.7,9.6].entries()){await page.evaluate(t=>window.render(t),t);await page.screenshot({path:`qa/trajectory-${i}.png`})}
 const hashes=[],times=[1,2,4,6.5,8.5],repeat=[];
 for(const [i,t]of times.entries()){await page.evaluate(t=>window.render(t),t);const b=await page.screenshot({path:`qa/repeat-a-${i}.png`});hashes.push(crypto.createHash('sha256').update(b).digest('hex'))}
 for(let i=4;i>=0;i--){await page.evaluate(()=>window.render(.015));await page.screenshot();await page.evaluate(t=>window.render(t),times[i]);const b=await page.screenshot({path:`qa/repeat-b-${i}.png`});repeat.push({t:times[i],same:crypto.createHash('sha256').update(b).digest('hex')===hashes[i]})}
 fs.writeFileSync('qa/roundtrip.json',JSON.stringify(repeat,null,2));
 console.log(JSON.stringify({passed:report.passed,text_collisions:report.text_collisions.length,safe_frame_failures:report.safe_frame_failures.length,paper_warnings:report.paper_bbox_warnings.length}));
}finally{await browser?.close()}
