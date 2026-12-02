// Trusted offline browser geometry collector. The rendering engine is unchanged.
import fs from 'node:fs';import path from 'node:path';import {createRequire} from 'node:module';
const root=process.cwd(),spec=JSON.parse(fs.readFileSync('requirements/request.json','utf8'));
const runtime=JSON.parse(fs.readFileSync('requirements/layout-runtime.json','utf8'));
const require=createRequire(path.join(runtime.node_modules,'package.json')),{chromium}=require('playwright');
let browser;
try{
 browser=await chromium.launch({channel:'chrome',headless:true,chromiumSandbox:true,args:['--force-color-profile=srgb']});
 const context=await browser.newContext({viewport:{width:spec.width,height:spec.height},serviceWorkers:'block',acceptDownloads:false});
 await context.route('**/*',async route=>{
  const url=route.request().url();if(!url.startsWith('https://trendflow.local/'))return route.abort();
  let file;try{file=path.resolve(root,'.'+decodeURIComponent(new URL(url).pathname));}catch{return route.abort();}
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()||!fs.realpathSync(file).startsWith(root+path.sep)||!['src','assets','audio'].includes(path.relative(root,file).split(path.sep)[0]))return route.fulfill({status:404,body:'Missing local asset'});
  const mime={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.ttf':'font/ttf','.woff2':'font/woff2','.wav':'audio/wav','.png':'image/png','.jpg':'image/jpeg','.svg':'image/svg+xml'};
  return route.fulfill({status:200,body:fs.readFileSync(file),contentType:mime[path.extname(file)]||'application/octet-stream',headers:{'Content-Security-Policy':"default-src 'self' data:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; frame-src 'none'"}});
 });
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('https://trendflow.local/src/index.html?w='+spec.width+'&h='+spec.height);await page.waitForFunction(()=>window.READY===true,{},{timeout:30000});
 const events=await page.evaluate(()=>window.LAYOUT_EVENTS||[]);const times=new Map();
 for(let i=0;i<Math.round(spec.duration*spec.fps);i++)times.set((i/spec.fps).toFixed(6),true);
 for(const value of events){if(!Number.isFinite(value))throw Error('Nonfinite layout event');for(const delta of [-.5/spec.fps,0,.5/spec.fps]){const t=Math.max(0,Math.min(spec.duration-1/spec.fps,value+delta)),key=t.toFixed(6);if(!times.has(key))times.set(key,false);}}
 const samples=[];
 for(const [key,counts_for_duration] of [...times].sort((a,b)=>Number(a[0])-Number(b[0]))){
  const time=Number(key);await page.evaluate(async t=>await window.render(t),time);
  const snapshot=await page.evaluate(t=>{
   const box=r=>({left:r.left,top:r.top,right:r.right,bottom:r.bottom});
   const quad=r=>[[r.left,r.top],[r.right,r.top],[r.right,r.bottom],[r.left,r.bottom]];
   const tags=[...document.querySelectorAll('[data-role],[data-layout-role]')];const id=el=>el.dataset.layoutId||el.id||`semantic-${tags.indexOf(el)}`;
   const styleVisible=el=>{let opacity=1;for(let n=el;n instanceof Element;n=n.parentElement){let s=getComputedStyle(n);if(s.display==='none'||s.visibility==='hidden')return false;opacity*=Number(s.opacity);}return opacity>.08;};
   const regions=[];
   for(const el of tags){
    let role=el.dataset.layoutRole||el.dataset.role;if(role==='caption')role='subtitle';if(!styleVisible(el))continue;
    const css=getComputedStyle(el),bounds=el.getBoundingClientRect(),strokePad=el instanceof SVGGraphicsElement&&css.stroke!=='none'?(parseFloat(css.strokeWidth)||0)/2:0;if(bounds.width+2*strokePad<.5||bounds.height+2*strokePad<.5)continue;
    const isText=['headline','body-text','annotation','subtitle','source-label'].includes(role);const text=isText?(el.innerText??el.textContent).trim():'';
    let geometry=box(bounds),points=quad(bounds),basis='Post-transform DOM rectangle';
    if(el instanceof SVGGraphicsElement){try{const b=el.getBBox(),m=el.getScreenCTM();points=[[b.x-strokePad,b.y-strokePad],[b.x+b.width+strokePad,b.y-strokePad],[b.x+b.width+strokePad,b.y+b.height+strokePad],[b.x-strokePad,b.y+b.height+strokePad]].map(([x,y])=>{let p=new DOMPoint(x,y).matrixTransform(m);return[p.x,p.y]});geometry={left:Math.min(...points.map(p=>p[0])),top:Math.min(...points.map(p=>p[1])),right:Math.max(...points.map(p=>p[0])),bottom:Math.max(...points.map(p=>p[1]))};basis='SVG local bounds including stroke envelope transformed by actual getScreenCTM';}catch{}}
    else if(isText&&text&&!el.dataset.layoutObstacle){const range=document.createRange();range.selectNodeContents(el);const r=range.getBoundingClientRect();if(r.width&&r.height){geometry=box(r);points=quad(r);basis='Actual transformed DOM text Range';}}
    let matrix=new DOMMatrix();for(let n=el;n instanceof Element;n=n.parentElement){let transform=getComputedStyle(n).transform;if(transform!=='none')matrix=new DOMMatrix(transform).multiply(matrix);}
    if(el instanceof SVGGraphicsElement)matrix=el.getScreenCTM()||matrix;
    const sx=Math.hypot(matrix.a,matrix.b),sy=Math.hypot(matrix.c,matrix.d);const rotation=Math.atan2(matrix.b,matrix.a)*180/Math.PI;
    const skew=Math.asin(Math.max(-1,Math.min(1,(matrix.a*matrix.c+matrix.b*matrix.d)/Math.max(.0001,sx*sy))))*180/Math.PI;
    let clipped=false;
    if(isText&&text){for(let n=el.parentElement;n;n=n.parentElement){const s=getComputedStyle(n);if(/hidden|clip|scroll/.test(s.overflow+s.overflowX+s.overflowY)){const b=n.getBoundingClientRect();if(geometry.left<b.left-2||geometry.right>b.right+2||geometry.top<b.top-2||geometry.bottom>b.bottom+2)clipped=true;}}}
    const linesMap=new Map();
    if(isText&&text){const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);for(let node=walker.nextNode();node;node=walker.nextNode())for(let i=0;i<node.textContent.length;i++){const ch=node.textContent[i];if(!ch.trim())continue;const r=document.createRange();r.setStart(node,i);r.setEnd(node,i+1);const b=r.getBoundingClientRect();if(b.width<.1||b.height<.1)continue;const key=Math.round(b.top/4)*4;linesMap.set(key,(linesMap.get(key)||'')+ch);}}
    const lines=[...linesMap].sort((a,b)=>a[0]-b[0]).map(x=>x[1]);
    const raw_bounds={...geometry};let intentional_crop=null;
    if(['chart','critical-graphic'].includes(role)&&el.dataset.allowCrop==='viewport'&&el.dataset.cropReason){
      const clip=(poly,axis,value,keepGreater)=>{let output=[];if(!poly.length)return output;let previous=poly.at(-1);const inside=p=>keepGreater?p[axis]>=value:p[axis]<=value;for(const current of poly){if(inside(current)!==inside(previous)){let u=(value-previous[axis])/(current[axis]-previous[axis]);output.push([previous[0]+u*(current[0]-previous[0]),previous[1]+u*(current[1]-previous[1])]);}if(inside(current))output.push(current);previous=current;}return output;};
      points=clip(clip(clip(clip(points,0,0,true),0,innerWidth,false),1,0,true),1,innerHeight,false);if(!points.length)continue;
      points=points.map(([x,y])=>[Math.max(0,Math.min(innerWidth,x)),Math.max(0,Math.min(innerHeight,y))]);
      geometry={left:Math.min(...points.map(p=>p[0])),top:Math.min(...points.map(p=>p[1])),right:Math.max(...points.map(p=>p[0])),bottom:Math.max(...points.map(p=>p[1]))};
      intentional_crop={reason:el.dataset.cropReason,raw_bounds,clip:'viewport',policy:'Only explicitly declared non-text graphics; crossing/essential data need separate un-cropped protected regions'};
    }
    const ancestors=[];for(let n=el.parentElement;n;n=n.parentElement)if(tags.includes(n))ancestors.push(id(n));
    regions.push({id:id(el),role,text,bounds:geometry,quad:points,geometry_basis:basis,intentional_crop,font_size:parseFloat(css.fontSize)*Math.min(sx,sy),font_weight:css.fontWeight,typography_role:el.dataset.typography||null,lines,ancestors,
      split_latin_word:lines.some((s,i)=>i&&/[A-Za-z0-9]$/.test(lines[i-1])&&/^[A-Za-z0-9]/.test(s)),
      overflow:!(el instanceof SVGElement)&&(el.scrollWidth>el.clientWidth+2||el.scrollHeight>el.clientHeight+2),clipped,
      text_transform:{scale_ratio:sx/Math.max(.0001,sy),rotation,skew},obstacle:el.dataset.layoutObstacle==='true',allow_overlap:(el.dataset.allowOverlap||'').split(/\s+/).filter(Boolean),overlap_reason:el.dataset.overlapReason||null});
   }
   let extra=[],metadata_errors=[];try{extra=typeof window.layoutRegions==='function'?window.layoutRegions(t):[];if(!Array.isArray(extra))throw Error('Expected region array');}catch(e){metadata_errors.push(String(e));extra=[];}
   const valid=extra.filter(r=>{const okay=r&&typeof r.id==='string'&&typeof r.role==='string'&&r.bounds&&['left','top','right','bottom'].every(k=>Number.isFinite(r.bounds[k]))&&r.bounds.right>r.bounds.left&&r.bounds.bottom>r.bounds.top&&r.coordinate_space==='viewport';if(!okay)metadata_errors.push('Invalid transformed surface region');return okay;});
   const uncovered=[...document.querySelectorAll('canvas')].filter(el=>styleVisible(el)&&el.getBoundingClientRect().width>0&&!(el.dataset.role==='decorative'&&el.dataset.overlapReason)).filter(el=>!valid.some(r=>r.surface_id===el.id)).map(el=>el.id||'unnamed-canvas');
   return {regions:[...regions,...valid],metadata_errors,uncovered_surfaces:uncovered,surface_metadata_count:valid.length};
  },time);
  samples.push({time,counts_for_duration,...snapshot});
 }
 fs.mkdirSync('qa',{recursive:true});fs.writeFileSync('qa/layout-samples.json',JSON.stringify({errors,samples}));
}finally{await browser?.close();}
