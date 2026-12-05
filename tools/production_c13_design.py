"""Explicit host-authored C13 derivative when the real Codex role failed.

No model output/role receipt is fabricated. Frozen voice, facts and captions stay.
"""
import json,shutil,argparse
from pathlib import Path
from tools.production_c13 import OUT
from tools.production_c12 import load
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json
from trendflow.agents.technical import prepare_technical_workspace
from trendflow.config import ROOT
from trendflow.render_bridge import RenderBridge,host_runtime
from uuid import uuid4

HTML='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>艾达·洛夫莱斯</title>
<link rel="stylesheet" href="style.css"><main id="stage">
<svg id="scene" viewBox="0 0 1920 1080" aria-label="原创抽象纸带，非历史文献影像">
<defs><radialGradient id="light"><stop stop-color="#fffdf5"/><stop offset="1" stop-color="#e5dfcf"/></radialGradient>
<linearGradient id="paper" x1="0" y1="0" x2=".9" y2="1"><stop stop-color="#fffdf5"/><stop offset=".55" stop-color="#f3e9d5"/><stop offset="1" stop-color="#c8c5b0"/></linearGradient>
<linearGradient id="edge"><stop stop-color="#d4d0bb"/><stop offset=".5" stop-color="#aeb7a1"/><stop offset="1" stop-color="#ebe0ca"/></linearGradient>
<filter id="shadow" x="-30%" y="-50%" width="170%" height="220%"><feGaussianBlur stdDeviation="20"/></filter>
<pattern id="grain" width="31" height="37" patternUnits="userSpaceOnUse"><circle cx="4" cy="7" r=".7" fill="#76694b" opacity=".14"/><circle cx="20" cy="27" r=".6" fill="#fff" opacity=".55"/><path d="M9 31l3-1M25 9l2 1" stroke="#837759" stroke-width=".5" opacity=".12"/></pattern>
</defs><rect width="1920" height="1080" fill="url(#light)"/><rect width="1920" height="1080" fill="url(#grain)"/>
<g id="diagram"><path id="shade" fill="#5a684c" opacity=".07"/><path id="ribbon" fill="url(#paper)" stroke="#c1c4ac" stroke-width="1.6"/>
<path id="seam" fill="none" stroke="#bc4937" stroke-width="7" stroke-linecap="round"/><g id="ink"></g></g>
</svg><div id="source" data-zone="source">据IET生平资料记述</div>
<div id="name" data-zone="title"><b>艾达</b><span>洛夫莱斯</span></div>
<div id="date" data-zone="date">1843<span>年</span></div>
<div id="verb" data-zone="verb">翻译</div><div id="fact" data-zone="fact">翻译了一篇论文</div>
<div id="caption" data-role="caption"></div></main><script src="timeline.js"></script><script src="motion.js"></script></html>'''

CSS='''@font-face{font-family:Noto;src:url('../assets/NotoSansSC.ttf');font-weight:100 900;font-display:block}
*{box-sizing:border-box}html,body{margin:0;background:#ece6d7;overflow:hidden}#stage{position:relative;width:1920px;height:1080px;overflow:hidden;font-family:Noto,sans-serif;color:#183b30;transform-origin:0 0}svg{position:absolute;inset:0;width:100%;height:100%}
#source,#name,#date,#verb,#fact{position:absolute;transform-origin:0 0;white-space:nowrap;line-height:1.1}
#source{left:124px;top:100px;font-size:49px;font-weight:650;letter-spacing:1px;border-left:7px solid #b94a36;padding-left:24px}
#name{left:125px;top:242px}#name b{display:block;font-size:232px;font-weight:850;letter-spacing:-10px;line-height:1.06}#name span{display:block;font-size:130px;font-weight:750;letter-spacing:1px;margin-top:32px}
#date{left:128px;top:280px;font-size:322px;font-weight:800;letter-spacing:-15px;color:#b84b36;font-variant-numeric:tabular-nums}#date span{font-size:88px;letter-spacing:0;margin-left:16px}
#verb{left:1265px;top:165px;font-size:125px;font-weight:800;letter-spacing:-5px}#fact{left:132px;top:760px;font-size:104px;font-weight:750;letter-spacing:-2px}
#caption{position:absolute;left:120px;right:120px;bottom:62px;min-height:70px;text-align:center;font-size:52px;font-weight:550;line-height:1.32;color:#183b30}
'''

JS=r'''window.READY=false;window.DUR=10;
const el=Object.fromEntries(['name','date','verb','fact','source','caption','diagram','ribbon','shade','seam','ink'].map(k=>[k,document.getElementById(k)]));
const clamp=x=>Math.max(0,Math.min(1,x)),smooth=x=>{x=clamp(x);return x*x*x*(x*(x*6-15)+10)},ramp=(t,a,b)=>smooth((t-a)/(b-a)),mix=(a,b,p)=>a+(b-a)*p;
// Fixed paper control points are morphed, never reset between shots.
const poses=[
 [1130,216,1610,112,1820,264,1630,702,1190,680,1060,530],
 [1170,260,1620,244,1800,360,1640,732,1190,694,1100,510],
 [1110,610,1480,570,1780,610,1600,770,1160,720,1040,680],
 [340,620,900,540,1630,570,1480,690,800,670,270,650],
 [530,590,1080,540,1690,590,1580,710,980,680,450,650],
 [570,610,1170,560,1700,600,1530,708,1020,690,490,660]];
const stages=[0,2.2,4.8,6.769,8.22,10];
const lerpPose=(a,b,p)=>a.map((x,i)=>mix(x,b[i],p));
function poseAt(t){let i=0;while(i<stages.length-2&&t>stages[i+1])i++;return lerpPose(poses[i],poses[i+1],ramp(t,stages[i],stages[i+1]));}
function shape(p){let[a,b,c,d,e,f,g,h,i,j,k,l]=p;return `M${a} ${b} C${c-200} ${d-20},${c} ${d},${e} ${f} Q${e+30} ${f+130},${g} ${h} C${i+110} ${j+30},${i} ${j},${k} ${l} Q${k-55} ${l-100},${a} ${b}Z`;}
function style(node,visible,x,y,scale=1,alpha=1){node.style.display=visible?'block':'none';node.style.transform=`translate(${x}px,${y}px) scale(${scale})`;node.style.opacity=alpha;}
function stateAt(t){
 t=Math.max(0,Math.min(10,t));let p=poseAt(t);
 const nameExit=ramp(t,1.939,2.426),dateEnter=ramp(t,2.426,2.902),reframe=ramp(t,5.805,6.769),settle=ramp(t,8.707,9.683);
 return {t,p,nameVisible:t<2.426,nameX:-45*nameExit,nameY:-26*nameExit,nameOpacity:1-nameExit,
  dateVisible:t>=2.426,dateX:20*(1-dateEnter)+1000*reframe+16*settle,dateY:90*(1-dateEnter)-45*reframe,dateScale:mix(.91,1,dateEnter)*mix(1,.65,ramp(t,4.841,5.317))*mix(1,1.07,settle),
  verbVisible:t>=3.866&&t<5.805,verbX:42*(1-ramp(t,3.866,4.354)),verbY:0,verbOpacity:1-ramp(t,5.317,5.805),
  factVisible:t>=7.256,factX:45*(1-ramp(t,7.256,7.744)),factY:25*(1-ramp(t,7.256,7.744)),factOpacity:ramp(t,7.256,7.744)};
}
window.stateAt=stateAt;
const paths=Array.from({length:5},()=>{const p=document.createElementNS('http://www.w3.org/2000/svg','path');p.setAttribute('fill','none');p.setAttribute('stroke','#294d3b');p.setAttribute('stroke-width','5');p.setAttribute('stroke-linecap','round');el.ink.appendChild(p);return p;});
window.render=(time,frame={})=>{
 const s=stateAt(time),t=s.t,p=s.p,d=shape(p);el.ribbon.setAttribute('d',d);el.shade.setAttribute('d',d);el.shade.setAttribute('transform','translate(18 30)');
 // Seam follows same paper center; no title-plane crossing.
 const[x,y,c,d2,e,f,g,h,i,j,k,l]=p;
 el.seam.setAttribute('d',`M${x+65} ${y+72} C${c-130} ${d2+120},${e-160} ${f+110},${g-45} ${h-62}`);
 paths.forEach((node,n)=>{const q=n/4,move=ramp(t,4.354,5.317),x1=mix(x+105,k+170,move),y1=mix(y+132+n*34,l-34+n*9,move);node.setAttribute('d',`M${x1} ${y1} Q${mix(c-40,i-120,move)} ${mix(d2+180+n*31,j-40+n*10,move)},${mix(e-150,g-130,move)} ${mix(f+110+n*30,h-90+n*14,move)}`);node.style.opacity=String(.23+.55*ramp(t,3.866,4.354));});
 style(el.name,s.nameVisible,s.nameX,s.nameY,1,s.nameOpacity);
 style(el.date,s.dateVisible,s.dateX,s.dateY,s.dateScale,ramp(t,2.426,2.72));
 style(el.verb,s.verbVisible,s.verbX,s.verbY,1,s.verbOpacity);
 style(el.fact,s.factVisible,s.factX,s.factY,1,s.factOpacity);
 const captionTime=frame.frameTime??t,caption=FILM.captions.find(c=>captionTime>=c.start&&captionTime<c.end);el.caption.textContent=caption?caption.text:'';
};
Promise.all([document.fonts.load('850 232px Noto'),document.fonts.load('550 52px Noto'),document.fonts.ready]).then(()=>{window.render(0);window.READY=true;});
'''

def stage():
    root=prepare_technical_workspace(OUT/'v2_host-candidate')
    for folder in ('src','assets','audio','narration','storyboard'):shutil.copytree(OUT/'frozen'/folder,root/folder,dirs_exist_ok=True)
    for name,content in [('index.html',HTML),('style.css',CSS),('motion.js',JS)]: (root/'src'/name).write_text(content,encoding='utf8')
    # Retain real supplier timeline, expose only frozen data to authored animation.
    original=load(OUT/'frozen/narration/captions.json')
    (root/'src/timeline.js').write_text('window.FILM='+json.dumps({'duration':10,'captions':original['captions']},ensure_ascii=False)+';',encoding='utf8')
    atomic_json(root/'requirements/request.json',{'width':1920,'height':1080,'fps':30,'duration':10})
    atomic_json(root/'requirements/runtime.json',host_runtime())
    (root/'requirements/brief.md').write_text('C13 independent10s quality optimization. Source authored by host from user direct brief and real GPT plan after Codex role failure; NOT formal role success. Original voice, mix, captions/facts unchanged.',encoding='utf8')
    (root/'qa/review_log.md').write_text('Host-authored derivative. Must inspect actual keyframes/trajectory safety and normal narrated QA; no automatic aesthetic pass. Original C12 and failed Codex receipts preserved.',encoding='utf8')
    for name in ('render.mjs','request_render.py'):shutil.copyfile(ROOT/'trendflow'/name,root/'tools'/name)
    atomic_json(root/'authorship.local.json',{'source':'Explicit host-authored derivative of real C12 code, using user C13 requirements and GPT plan; NOT a claimed Codex deliverable','files':{x.name:file_hash(x) for x in (root/'src').iterdir() if x.is_file()},'TTS':0,'source_animation_role':'failed; preserved','model_binding_changed':False})
    return root

def stabilize_canvas():
    """Replace browser-dithered SVG gradients with a fixed local light/texture PNG.

    Exact screenshot round trips remain required; no tolerance or engine change.
    """
    import numpy as np
    from PIL import Image
    root=OUT/'v2_host-candidate';yy,xx=np.mgrid[0:1080,0:1920]
    radial=np.maximum(0,1-np.sqrt(((xx-630)/1800)**2+((yy-240)/1300)**2))
    grain=(np.sin(xx*12.9898+yy*78.233)*43758.5453)%1-.5
    base=np.array([230,224,207])[None,None,:]+radial[:,:,None]*np.array([19,20,22])[None,None,:]+grain[:,:,None]*2
    Image.fromarray(np.uint8(np.clip(base,0,255))).save(root/'assets/c13-light-texture.png')
    html=HTML[:HTML.index('<svg id="scene"')]+ '<canvas id="scene" width="1920" height="1080" aria-label="原创抽象纸带，非历史文献影像"></canvas>'+HTML[HTML.index('</svg>')+6:]
    js=JS.replace("['name','date','verb','fact','source','caption','diagram','ribbon','shade','seam','ink']","['name','date','verb','fact','source','caption']")
    begin=js.index('const paths=');end=js.index('window.render=',begin)
    js=js[:begin]+"const ctx=document.getElementById('scene').getContext('2d'),background=new Image();background.src='../assets/c13-light-texture.png';\n"+js[end:]
    begin=js.index('el.ribbon.setAttribute');end=js.index(" style(el.name",begin)
    js=js[:begin]+'''ctx.clearRect(0,0,1920,1080);ctx.drawImage(background,0,0);
 const path=new Path2D(d);ctx.save();ctx.translate(14,21);ctx.fillStyle='#d8d5c4';ctx.fill(path);ctx.restore();
 ctx.fillStyle='#f4eddd';ctx.fill(path);ctx.strokeStyle='#bfc4ae';ctx.lineWidth=1.6;ctx.stroke(path);
 const[x,y,c,d2,e,f,g,h,i,j,k,l]=p;
 ctx.save();ctx.clip(path);ctx.fillStyle='#eee3cc';ctx.beginPath();ctx.moveTo(e-140,f);ctx.quadraticCurveTo(g+60,h-80,g,h);ctx.lineTo(g+110,h+45);ctx.lineTo(e+100,f);ctx.fill();ctx.restore();
 ctx.strokeStyle='#b94d37';ctx.lineWidth=7;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(x+65,y+72);ctx.bezierCurveTo(c-130,d2+120,e-160,f+110,g-45,h-62);ctx.stroke();
 for(let n=0;n<5;n++){const move=ramp(t,4.354,5.317),x1=mix(x+105,k+170,move),y1=mix(y+132+n*34,l-34+n*9,move);ctx.strokeStyle='#6c8068';ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(x1,y1);ctx.quadraticCurveTo(mix(c-40,i-120,move),mix(d2+180+n*31,j-40+n*10,move),mix(e-150,g-130,move),mix(f+110+n*30,h-90+n*14,move));ctx.stroke();}
''' + js[end:]
    js=js.replace("Promise.all([document.fonts.load", "Promise.all([background.decode(),document.fonts.load")
    (root/'src/index.html').write_text(html,encoding='utf8');(root/'src/motion.js').write_text(js,encoding='utf8')
    css=CSS.replace('svg{','canvas{');(root/'src/style.css').write_text(css,encoding='utf8')
    atomic_json(root/'rasterization-fix.local.json',{'initial':'Exact screenshot roundtrip failed with browser SVG gradient/opacity rasterization; actual diff retained','fix':'Fixed local light/texture PNG and explicit cleared Canvas path painting, original screenshot equality remains enforced','policy_change':False,'models':0})
    atomic_json(root/'authorship.local.json',{'source':'Explicit host-authored C13 derivative after failed Codex role; not a successful Codex deliverable',
        'files':{f.name:file_hash(f) for f in (root/'src').iterdir() if f.is_file()},'texture_sha256':file_hash(root/'assets/c13-light-texture.png'),'TTS':0})
    return root

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--render',choices=['stills','final']);args=parser.parse_args()
    root=OUT/'v2_host-candidate'
    if not root.exists():
        root=stage();stabilize_canvas()
    if args.render:
        if args.render=='final':
            with (root/'final-render-once.lock').open('x'):pass
        result=RenderBridge(root).render({'id':uuid4().hex,'mode':args.render});atomic_json(root/(args.render+'-render.local.json'),result);print(json.dumps(result,ensure_ascii=False))
