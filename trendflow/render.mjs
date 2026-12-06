// Engine only. Every scene and sound is authored by the Codex task.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
const root=process.cwd(), mode=process.argv[2]||'stills';
const spec=JSON.parse(fs.readFileSync('requirements/request.json','utf8'));
const runtime=JSON.parse(fs.readFileSync('requirements/runtime.json','utf8'));
const require=createRequire(path.join(runtime.node_modules,'package.json'));
const {chromium}=require('playwright');
let browser, encoder, encoding;
function checkCancelled(){
 const marker=process.env.TRENDFLOW_RENDER_CANCEL_FILE;
 if(marker&&fs.existsSync(marker))throw Error('CONTROLLED_RENDER_CANCELLED');
}
try {
 // Virtual HTTP origin: Playwright fulfills local files in memory, no listening
 // socket or network exemption is needed inside the offline Codex sandbox.
 const origin='https://trendflow.local';
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,args:['--force-color-profile=srgb']});
 const context=await browser.newContext({viewport:{width:spec.width,height:spec.height},serviceWorkers:'block',acceptDownloads:false});
 await context.route('**/*',async r=>{
  if(!r.request().url().startsWith(origin+'/'))return r.abort();
  let file;
  try{file=path.resolve(root,'.'+decodeURIComponent(new URL(r.request().url()).pathname));}catch{return r.abort();}
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()||!fs.realpathSync(file).startsWith(root+path.sep)||!['src','assets','audio'].includes(path.relative(root,file).split(path.sep)[0]))return r.fulfill({status:404,body:'Not found'});
  const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.ttf':'font/ttf','.woff2':'font/woff2','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.wav':'audio/wav','.json':'application/json'};
  return r.fulfill({status:200,body:fs.readFileSync(file),contentType:mime[path.extname(file)]||'application/octet-stream',headers:{'Content-Security-Policy':"default-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; frame-src 'none'"}});
 });
 const page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(origin+'/src/index.html?w='+spec.width+'&h='+spec.height);
 await page.waitForFunction(()=>window.READY===true,{},{timeout:30000});
 async function shot(t,type='png') {
  checkCancelled();
  await page.evaluate(async t=>{await window.render(t)},t);
  if(errors.length)throw Error(errors.join('; '));
  return page.screenshot({type,...(type==='jpeg'?{quality:98}:{})});
 }
 const times=[.1,.2,.4,.65,.85].map(x=>spec.duration*x),hashes=[];
 for(let i=0;i<times.length;i++) {
  const frame=await shot(times[i]);
  hashes.push(crypto.createHash('sha256').update(frame).digest('hex'));
  fs.writeFileSync(`qa/frame-${i}.png`,frame);
 }
 for(let i=times.length-1;i>=0;i--) {
  await shot(.015);
  if(crypto.createHash('sha256').update(await shot(times[i])).digest('hex')!==hashes[i])throw Error('Non-deterministic render(t)');
 }
 fs.writeFileSync('qa/determinism.json',JSON.stringify({passed:true,times,hashes},null,2));
 fs.writeFileSync('out/poster.png',await shot(spec.duration*.4));
 if(mode==='final') {
  const total=Math.round(spec.duration*spec.fps);
  const temporary='out/rendering.mp4';
  encoder=spawn(runtime.ffmpeg,['-y','-v','warning','-f','image2pipe','-vcodec','mjpeg','-framerate',String(spec.fps),'-i','pipe:0','-i','audio/final.wav','-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','medium','-crf','16','-pix_fmt','yuv420p','-c:a','aac','-b:a','256k','-t',String(spec.duration),'-movflags','+faststart',temporary],{windowsHide:true,stdio:['pipe','ignore','pipe']});
  let stderr='',pipeError;
  encoder.stderr.on('data',b=>stderr+=b);
  encoder.stdin.on('error',e=>pipeError=e);
  encoding=new Promise((resolve,reject)=>{encoder.on('error',reject);encoder.on('close',code=>code===0?resolve():reject(Error(stderr)));});
  encoding.catch(()=>{});
  for(let i=0;i<total;i++) {
   if(pipeError)throw pipeError;
   if(!encoder.stdin.write(await shot(i/spec.fps,'jpeg')))await once(encoder.stdin,'drain');
   if(i%30===0)console.log(JSON.stringify({rendered_frames:i,total}));
  }
  encoder.stdin.end();await encoding;
  checkCancelled();fs.renameSync(temporary,'out/final.mp4');
  console.log(JSON.stringify({rendered_frames:total,total,output:'out/final.mp4'}));
 }
} finally {
 if(encoder&&encoder.exitCode===null)encoder.kill();
 await browser?.close();
 if(process.env.TRENDFLOW_RENDER_CANCEL_FILE&&fs.existsSync(process.env.TRENDFLOW_RENDER_CANCEL_FILE))fs.rmSync('out/rendering.mp4',{force:true});
}
