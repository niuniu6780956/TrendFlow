// Trusted review companion; never changes the validated rendering engine.
import fs from 'node:fs';import path from 'node:path';import {createRequire} from 'node:module';
const root=process.cwd(),spec=JSON.parse(fs.readFileSync('requirements/request.json','utf8'));
const runtime=JSON.parse(fs.readFileSync('requirements/review-runtime.json','utf8'));
const require=createRequire(path.join(runtime.node_modules,'package.json')),{chromium}=require('playwright');
const captions=JSON.parse(fs.readFileSync('narration/captions.json','utf8')).captions;
const shots=JSON.parse(fs.readFileSync('storyboard/shots.json','utf8')).shots;
const jobs=JSON.parse(fs.readFileSync('requirements/review-job.json','utf8'));
if(!/^[a-z0-9-]+$/.test(jobs.version))throw Error('Invalid review version');
const output=`qa/${jobs.version}`;fs.mkdirSync(output,{recursive:true});
let browser;
try{
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,args:['--force-color-profile=srgb']});
 const context=await browser.newContext({viewport:{width:spec.width,height:spec.height},serviceWorkers:'block',acceptDownloads:false});
 await context.route('**/*',async route=>{
  const url=route.request().url();if(!url.startsWith('https://trendflow.local/'))return route.abort();
  let file;try{file=path.resolve(root,'.'+decodeURIComponent(new URL(url).pathname));}catch{return route.abort();}
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()||!fs.realpathSync(file).startsWith(root+path.sep)||!['src','assets','audio'].includes(path.relative(root,file).split(path.sep)[0]))return route.fulfill({status:404,body:'Missing local asset'});
  const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.ttf':'font/ttf','.woff2':'font/woff2','.wav':'audio/wav','.png':'image/png','.svg':'image/svg+xml'};
  return route.fulfill({status:200,body:fs.readFileSync(file),contentType:mime[path.extname(file)]||'application/octet-stream',headers:{'Content-Security-Policy':"default-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; frame-src 'none'"}});
 });
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('https://trendflow.local/src/index.html?w='+spec.width+'&h='+spec.height);
 await page.waitForFunction(()=>window.READY===true,{},{timeout:30000});
 const layout=[];
 for(const caption of captions){
  const at=(caption.start+caption.end)/2;await page.evaluate(async t=>await window.render(t),at);
  const found=await page.evaluate(()=>[...document.querySelectorAll('[data-role="caption"]')].map(el=>{
   const css=getComputedStyle(el),range=document.createRange();range.selectNodeContents(el);const rect=range.getBoundingClientRect(),box=el.getBoundingClientRect();
   const visible=css.display!=='none'&&css.visibility!=='hidden'&&Number(css.opacity)>.05&&box.width>0&&box.height>0;
   return {text:el.textContent,visible,font_size:parseFloat(css.fontSize),rect:{left:rect.left,top:rect.top,right:rect.right,bottom:rect.bottom},container:{left:box.left,top:box.top,right:box.right,bottom:box.bottom},scroll_overflow:el.scrollWidth>el.clientWidth+2||el.scrollHeight>el.clientHeight+2};
  }));layout.push({caption_id:caption.id,expected:caption.text,at,elements:found});
 }
 const times=jobs.times??Array.from({length:12},(_,i)=>Math.min(spec.duration-.05,(i+.5)*spec.duration/12));
 if(!Array.isArray(times)||times.length>64||times.some(t=>!Number.isFinite(t)||t<0||t>=spec.duration))throw Error('Invalid bounded preview times');
 const frames=[];
 for(let i=0;i<times.length;i++){
  await page.evaluate(async t=>await window.render(t),times[i]);const file=`${output}/frame-${String(i).padStart(2,'0')}.png`;
  await page.screenshot({path:file});frames.push({time:times[i],path:file});
 }
 const cuts=jobs.transitions??[shots.length>1?shots[1].start:spec.duration/2],strip=[];
 if(!Array.isArray(cuts)||cuts.length>16||cuts.some(t=>!Number.isFinite(t)||t<0||t>=spec.duration))throw Error('Invalid transition times');
 for(let c=0;c<cuts.length;c++)for(let i=0;i<(jobs.transitions?8:6);i++){
  const at=Math.max(0,Math.min(spec.duration-.05,cuts[c]+(jobs.transitions?-.35+i*.1:-.5+i*.2)));await page.evaluate(async t=>await window.render(t),at);
  const file=`${output}/transition-${strip.length}.png`;await page.screenshot({path:file});strip.push({time:at,path:file,cut_index:c});
 }
 const report={errors,layout,frames,strip,contract:await page.evaluate(()=>({DUR:window.DUR,READY:window.READY,render:typeof window.render})),method:'Actual DOM text ranges at every provider-caption midpoint; Canvas scene labels require visual review.'};
 fs.writeFileSync(`${output}/page-review.json`,JSON.stringify(report,null,2));
 if(errors.length)throw Error('Page errors during review');
}finally{await browser?.close();}
