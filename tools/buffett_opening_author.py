"""Original hybrid opening artwork; real footage remains real, audio is locked."""
import json
from pathlib import Path
P=Path('D:/TrendFlow-Productions/Buffett-001/chapters/00-opening')

def main():
 caps=json.loads((P/'narration/captions.json').read_text(encoding='utf-8'))['captions']
 (P/'src/data.js').write_text('window.DATA='+json.dumps({'captions':caps},ensure_ascii=False)+';',encoding='utf-8')
 html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>巴菲特｜纪录片开场</title><style>
@font-face{font-family:Noto;src:url('../assets/fonts/NotoSansSC.ttf');font-weight:100 900}
@font-face{font-family:Archivo;src:url('../assets/fonts/Archivo.ttf');font-weight:100 900}
*{box-sizing:border-box}html,body{margin:0;width:1920px;height:1080px;overflow:hidden;background:#191B1C;color:#EFEDE4;font-family:Noto}
.scene{position:absolute;inset:0;overflow:hidden}.text{position:absolute;white-space:nowrap;line-height:1.6;font-weight:900}.minor{font-weight:500;font-size:38px;line-height:1.5}
#portrait{position:absolute;left:995px;top:76px;width:930px;height:780px;object-fit:contain;mask-image:linear-gradient(90deg,transparent,#000 14%,#000 96%,transparent)}
#opening-kicker{left:100px;top:90px;font-size:38px;font-weight:500;color:#EFEDE4}#name{left:90px;top:150px;font-size:180px;letter-spacing:0}
#life{left:100px;top:455px;font-size:66px;font-family:Archivo,Noto;font-weight:700}#death{left:90px;top:576px;font-size:132px;color:#FF6840}
video{position:absolute;left:200px;top:100px;width:1520px;height:855px;object-fit:contain;background:#101111}#live,#legacy{background:#EFEDE4;color:#191B1C}
.archive-label{left:200px;top:32px;font-size:38px;font-weight:600}.archive-credit{left:200px;top:1008px;font-size:36px;font-weight:500}
#route-canvas{position:absolute;inset:0;width:1920px;height:1080px}#omaha-title{left:96px;top:170px;font-size:160px;color:#191B1C}
#route-note{left:100px;top:744px;font-size:38px;color:#191B1C;font-weight:500}
#choice-canvas{position:absolute;inset:0;width:1920px;height:1080px}#good{left:180px;top:620px;font-size:92px}#bad{left:1090px;top:620px;font-size:72px;color:#FF6840}
#good-note{left:180px;top:805px;font-size:36px;font-weight:500}#bad-note{left:1090px;top:805px;font-size:36px;font-weight:500}
#neutral-portrait{position:absolute;left:510px;top:80px;width:900px;height:780px;object-fit:contain}
#legacy-title{left:160px;top:285px;font-size:168px;line-height:1.6}#legacy-word{color:#FF6840}
#legacy-portrait{position:absolute;left:1090px;top:200px;width:710px;height:650px;object-fit:contain;mask-image:linear-gradient(90deg,transparent,#000 12%,#000 95%,transparent)}
#time-canvas{position:absolute;inset:0;width:1920px;height:1080px}#year{position:absolute;left:96px;top:165px;width:1728px;text-align:center;font:900 300px/1.6 Noto;white-space:nowrap}
#year-place{position:absolute;left:96px;top:630px;width:1728px;text-align:center;font-size:110px;font-weight:900;line-height:1.5;white-space:nowrap}
#subtitle{position:absolute;left:80px;right:80px;top:903px;height:88px;display:flex;align-items:center;justify-content:center;font-size:52px;line-height:1.5;white-space:nowrap;z-index:20}#subtitle span{padding:1px 20px;background:#191b1cf2;color:#EFEDE4}
#source{position:absolute;left:100px;top:1008px;width:1720px;text-align:center;font-size:36px;font-weight:500;line-height:1.4;white-space:nowrap;z-index:20}
</style>
<div id="hero" class="scene"><img id="portrait" src="../assets/portrait.jpg" alt="巴菲特白宫档案肖像"><div id="opening-kicker" class="text" data-layout-role="source-label">2026年12月1日 · 伯克希尔公告</div><div id="name" class="text" data-layout-role="headline">巴菲特</div><div id="life" class="text" data-layout-role="body-text">1930—2026 · 一生不止财富</div><div id="death" class="text" data-layout-role="headline">96岁逝世</div></div>
<div id="live" class="scene"><video id="award-video" src="../assets/award.mp4" preload="auto" muted playsinline></video><div class="text archive-label" data-layout-role="source-label">2011年2月15日 · 白宫授勋现场</div><div class="text archive-credit" data-layout-role="source-label">白宫官方影像 · 原始现场掌声</div></div>
<div id="route" class="scene"><canvas id="route-canvas" data-role="decorative" data-overlap-reason="Original illustrative paper and route, not a historical map"></canvas><div id="omaha-title" class="text" data-layout-role="headline">从奥马哈<br>出发</div><div id="route-note" class="text" data-layout-role="source-label">早年送报经历 · 原创路线示意，非历史地图</div></div>
<div id="choice" class="scene"><canvas id="choice-canvas" data-role="decorative" data-overlap-reason="Original symbolic company objects, not a plotted financial return"></canvas><div id="good" class="text" data-layout-role="headline">可口可乐</div><div id="bad" class="text" data-layout-role="headline">德克斯特鞋业</div><div id="good-note" class="text" data-layout-role="source-label">1988年 · 开始大量买入</div><div id="bad-note" class="text" data-layout-role="source-label">1993年 · 以股票支付收购</div></div>
<div id="neutral" class="scene"><img id="neutral-portrait" src="../assets/portrait.jpg" alt="巴菲特历史肖像"></div>
<div id="legacy" class="scene"><video id="legacy-video" src="../assets/legacy.mp4" preload="auto" muted playsinline></video><div class="text archive-label" data-layout-role="source-label">2011年 · 巴菲特获总统自由勋章</div><div class="text archive-credit" data-layout-role="source-label">白宫授勋档案 · 表彰投资及慈善贡献</div></div>
<div id="meaning" class="scene"><img id="legacy-portrait" src="../assets/portrait.jpg" alt="巴菲特肖像"><div id="legacy-title" class="text" data-layout-role="headline">留下<br><span id="legacy-word">什么？</span></div></div>
<div id="rewind" class="scene"><canvas id="time-canvas" data-role="decorative" data-overlap-reason="Original temporal reel, decorative marks only"></canvas><div id="year" data-layout-role="headline">1930</div><div id="year-place" data-layout-role="headline">奥马哈</div></div>
<div id="subtitle" data-role="caption" data-layout-role="subtitle"><span></span></div><div id="source" data-layout-role="source-label"></div>
<script src="data.js"></script><script src="motion.js"></script></html>'''
 (P/'src/index.html').write_text(html,encoding='utf-8')
 js='''const $=id=>document.getElementById(id),ids=['hero','live','route','choice','neutral','legacy','meaning','rewind'];
const C={black:'#191B1C',cream:'#EFEDE4',orange:'#FF6840',yellow:'#D6A329'},clamp=x=>Math.max(0,Math.min(1,x));
const smooth=(t,a,b)=>{const u=clamp((t-a)/(b-a));return u*u*(3-2*u)},lerp=(a,b,u)=>a+(b-a)*u;
let current='';const show=id=>{current=id;for(const n of ids)$(n).style.visibility=n===id?'visible':'hidden'};
const move=(id,x,y,opacity=1)=>{$(id).style.transform=`translate(${Math.round(x)}px,${Math.round(y)}px)`;$(id).style.opacity=opacity};
for(const id of ['route-canvas','time-canvas','choice-canvas']){$(id).width=1920;$(id).height=1080}
const route=$('route-canvas').getContext('2d'),clock=$('time-canvas').getContext('2d'),choices=$('choice-canvas').getContext('2d');
async function seek(v,t){
 const at=(Math.floor(Math.max(0,Math.min(v.duration-1/30,t))*30+1e-5)+.5)/30;
 if(Math.abs(v.currentTime-at)>.00001){await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Historical video seek timeout')),8000);v.addEventListener('seeked',()=>{clearTimeout(timer);resolve()},{once:true});v.currentTime=at})}
 await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
}
function paper(t){
 if(t>=14.777778){
  const u=smooth(t,14.777778,16.776);route.fillStyle=C.cream;route.fillRect(0,0,1920,1080);route.save();route.translate(1400,460);
  route.strokeStyle='#bdb9ae';route.lineWidth=5;route.beginPath();route.arc(0,0,300,0,Math.PI*2);route.stroke();
  for(const w of [110,220]){route.beginPath();route.ellipse(0,0,w,300,0,0,Math.PI*2);route.stroke()}
  for(const y of [-155,0,155]){route.beginPath();route.ellipse(0,y,Math.sqrt(90000-y*y),50,0,0,Math.PI*2);route.stroke()}
  const nodes=[[-250,90],[-140,-180],[110,-190],[260,75],[80,230]];route.strokeStyle=C.orange;route.lineWidth=11;
  for(let i=0;i<nodes.length;i++){let p=nodes[i],e=smooth(u,0.12*i,Math.min(1,.25+.12*i));route.globalAlpha=e;route.beginPath();route.moveTo(...nodes[0]);route.quadraticCurveTo(0,-350,p[0],p[1]);route.stroke();route.fillStyle=C.orange;route.beginPath();route.arc(p[0],p[1],18,0,Math.PI*2);route.fill()}
  route.restore();$('omaha-title').innerHTML=t>=17.711111?'远不止<br>赚钱':'影响全球<br>投资界';$('route-note').textContent='人物影响力示意 · 非实际投资网络或规模数据';return;
 }
 $('omaha-title').innerHTML='从奥马哈<br>出发';$('route-note').textContent='早年送报经历 · 原创路线示意，非历史地图';
 const u=smooth(t,12.111,13.15);route.fillStyle=C.cream;route.fillRect(0,0,1920,1080);route.save();route.translate(Math.round(lerp(400,0,u)),0);
 route.strokeStyle='#c9c7bf';route.lineWidth=3;
 for(let i=0;i<8;i++){route.beginPath();route.moveTo(890+i*126,148);route.lineTo(890+i*126,828);route.stroke()}
 for(let i=0;i<6;i++){route.beginPath();route.moveTo(880,160+i*126);route.lineTo(1880,160+i*126);route.stroke()}
 const pts=[[935,730],[1058,730],[1058,602],[1310,602],[1310,350],[1685,350]];
 route.strokeStyle=C.orange;route.lineWidth=14;route.lineCap='round';route.lineJoin='round';route.beginPath();route.moveTo(...pts[0]);
 let length=clamp((t-12.5)/4.4)*(pts.length-1);
 for(let i=1;i<pts.length;i++){if(length>=i)route.lineTo(...pts[i]);else if(length>i-1){const q=length-(i-1);route.lineTo(lerp(pts[i-1][0],pts[i][0],q),lerp(pts[i-1][1],pts[i][1],q));break}}
 route.stroke();route.fillStyle=C.orange;route.beginPath();route.arc(1685,350,24+4*Math.sin(t*2),0,Math.PI*2);route.fill();
 for(let i=0;i<3;i++){const x=910+i*215,y=818-35*smooth(t,13.0+i*.3,14.2+i*.3);route.save();route.translate(x,y);route.rotate(-.08+i*.035);route.fillStyle='#dedbd0';route.fillRect(-50,-87,160,120);route.strokeStyle=C.black;route.lineWidth=5;for(let j=0;j<4;j++){route.beginPath();route.moveTo(-26,-62+j*20);route.lineTo(80,-62+j*20);route.stroke()}route.restore()}
 route.restore();
}
function investments(t){
 choices.fillStyle=C.black;choices.fillRect(0,0,1920,1080);const u=smooth(t,19.04,19.992);choices.save();choices.translate(480,360+80*(1-u));
 choices.strokeStyle=C.cream;choices.fillStyle=C.cream;choices.lineWidth=17;choices.lineJoin='round';choices.beginPath();choices.moveTo(-55,-190);choices.lineTo(55,-190);choices.lineTo(55,-130);choices.bezierCurveTo(57,-80,100,-55,94,15);choices.lineTo(78,202);choices.quadraticCurveTo(0,230,-78,202);choices.lineTo(-94,15);choices.bezierCurveTo(-100,-55,-57,-80,-55,-130);choices.closePath();choices.stroke();
 choices.fillStyle=C.orange;choices.fillRect(-94,-8,188,90);choices.fillStyle=C.cream;choices.fillRect(-60,-215,120,20);choices.restore();
 const decay=smooth(t,20.3,22.7);choices.save();choices.translate(1420,420-65*(1-u));choices.strokeStyle=C.orange;choices.lineWidth=19;choices.lineCap='round';choices.lineJoin='round';choices.setLineDash(decay>0?[120*(1-decay)+15,35*decay]:[]);
 choices.beginPath();choices.moveTo(-260,35);choices.lineTo(-205,-100);choices.lineTo(-115,-90);choices.quadraticCurveTo(-80,15,90,45);choices.quadraticCurveTo(260,40,270,105);choices.lineTo(-250,105);choices.closePath();choices.stroke();choices.setLineDash([]);
 choices.lineWidth=8;for(let i=0;i<4;i++){choices.beginPath();choices.moveTo(-105+i*40,-52+i*14);choices.lineTo(-110+i*40,-20+i*14);choices.stroke()}
 choices.restore();
 const x=lerp(1340,1080,smooth(t,20.5,22.7));choices.strokeStyle=C.orange;choices.lineWidth=4;choices.strokeRect(x,140,235,110);choices.font='700 54px Noto';choices.fillStyle=C.orange;choices.textAlign='center';choices.fillText('股权',x+117,219);choices.strokeStyle='#656462';choices.lineWidth=3;choices.beginPath();choices.moveTo(930,100);choices.lineTo(930,828);choices.stroke();
}
function temporal(t){
 clock.fillStyle=C.cream;clock.fillRect(0,0,1920,1080);clock.strokeStyle='#d6d2c7';clock.lineWidth=3;
 const s=smooth(t,34.528,37.419);for(let i=-8;i<20;i++){const x=Math.round(960+(i-s*12)*180);clock.beginPath();clock.moveTo(x,80);clock.lineTo(x,1000);clock.stroke()}
 clock.strokeStyle=C.orange;clock.lineWidth=12;clock.beginPath();clock.moveTo(960,105);clock.lineTo(960,160);clock.moveTo(960,790);clock.lineTo(960,850);clock.stroke();
 const year=t<37.419?Math.round(2026-96*s):1930;$('year').dataset.layoutRole=t<37.419?'decorative':'headline';$('year').textContent=String(year);$('year').style.color=C.black;$('year-place').textContent=t>=36.943?'奥马哈':'时间倒流';$('year-place').style.color=t>=36.943?C.orange:C.black;
}
window.render=async t=>{
 t=Math.max(0,Math.min(39.999,t));let scene=t<6.111111?'hero':t<12.111111?'live':t<19.04?'route':t<23.35?'choice':t<25.357369?'neutral':t<30.9?'legacy':t<34.528?'meaning':'rewind';show(scene);
 if(scene==='hero'){move('portrait',-18*smooth(t,0,6),-5*smooth(t,0,6));move('name',lerp(-28,0,smooth(t,0,.55)),0);move('death',lerp(-18,0,smooth(t,.45,1)),0)}
 if(scene==='live')await seek($('award-video'),t-6.111111);
 if(scene==='route'){paper(t);move('omaha-title',lerp(-60,0,smooth(t,12.111,13.05)),0)}
 if(scene==='choice'){investments(t);move('good',0,lerp(30,0,smooth(t,19.04,19.65)));move('bad',0,lerp(-30,0,smooth(t,19.35,19.992)))}
 if(scene==='legacy')await seek($('legacy-video'),t-25.357369);
 if(scene==='meaning'){move('legacy-title',lerp(-45,0,smooth(t,30.9,31.614)),0);move('legacy-portrait',lerp(90,0,smooth(t,30.9,32.264)),0)}
 if(scene==='rewind')temporal(t);
 const cap=DATA.captions.find(c=>t>=c.start&&t<c.end);$('subtitle').style.visibility=cap?'visible':'hidden';$('subtitle').firstElementChild.textContent=cap?cap.text:'';
 let source=scene==='hero'?'肖像为历史档案 · 2011年发布':scene==='meaning'?'肖像：白宫历史档案，2011年发布':scene==='neutral'?'白宫历史肖像 · 非危机或友人离世现场':scene==='choice'?'据伯克希尔1988、2014年度股东信 · 图形示意':scene==='rewind'?'生平资料：伯克希尔股东信、内布拉斯加大学人物百科':'';
 $('source').textContent=source;$('source').style.visibility=source?'visible':'hidden';$('source').style.color=scene==='rewind'?C.black:C.cream;
};
window.layoutRegions=t=>{
 const out=[];if(current==='hero')out.push({id:'portrait-face',role:'critical-graphic',bounds:{left:1230,top:180,right:1575,bottom:510},basis:'manual portrait face envelope, checked against actual full-resolution compositions'});
 if(current==='meaning')out.push({id:'legacy-face',role:'critical-graphic',bounds:{left:1260,top:270,right:1550,bottom:550},basis:'manual portrait face envelope'});
 if(current==='neutral')out.push({id:'neutral-face',role:'critical-graphic',bounds:{left:710,top:190,right:1080,bottom:540},basis:'manual portrait envelope'});
 if(current==='choice')out.push({id:'equity-label',role:'annotation',text:'股权',font_size:54,bounds:{left:1080,top:140,right:1575,bottom:250},coordinate_space:'viewport',surface_id:'choice-canvas',basis:'authored changing share-token envelope; illustration only'});
 if(current==='live'||current==='legacy')out.push({id:'archive-face-zone',role:'critical-graphic',bounds:{left:580,top:170,right:1150,bottom:660},basis:'conservative manual archive face region, not claimed automated face detection'});
 return out.map(r=>({...r,coordinate_space:'viewport'}));
};
window.DUR=40;window.READY=false;
Promise.all([document.fonts.load('900 180px Noto'),document.fonts.load('700 66px Archivo'),...['portrait','legacy-portrait'].map(id=>$(id).decode()),...['award-video','legacy-video'].map(id=>new Promise((resolve,reject)=>{const v=$(id);if(v.readyState>=2)return resolve();v.addEventListener('loadeddata',resolve,{once:true});v.addEventListener('error',()=>reject(Error('Cannot decode authorized archive clip')),{once:true})}))]).then(async()=>{await window.render(0);window.READY=true}).catch(e=>{setTimeout(()=>{throw e},0)});
'''
 (P/'src/motion.js').write_text(js,encoding='utf-8')
 shots=[{'id':n,'start':a,'end':b,'purpose':text} for n,a,b,text in [('hero',0,6.111111,'巴菲特及核心死讯'),('live',6.111111,12.111111,'历史授勋真实动作与掌声'),('route',12.111111,19.04,'送报与奥马哈原创示意'),('choice',19.04,23.35,'成就与代价的并置'),('neutral',23.35,25.357369,'历史肖像承接经历；不冒充危机或友人离世现场'),('legacy',25.357369,30.9,'慈善贡献及人生问题，以有年份的真实授勋档案承接'),('meaning',30.9,34.528,'揭晓完整人生而非收益清单'),('rewind',34.528,40,'时间倒流引入童年')]]
 (P/'storyboard/shots.json').write_text(json.dumps({'shots':shots},ensure_ascii=False,indent=2),encoding='utf-8')
 (P/'requirements/review-job.json').write_text(json.dumps({'version':'opening-preview','times':[1.5,8,15.5,21,26,32.5,38.5],'transitions':[6.111111,12.111111,19.04,23.35,30.9,34.528]},indent=2),encoding='utf-8')
 print('Authored original eight-scene hybrid visual; no TTS or music generation')

if __name__=='__main__':main()
