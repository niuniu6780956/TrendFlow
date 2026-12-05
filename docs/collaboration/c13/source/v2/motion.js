window.READY=false;window.DUR=10;
const el=Object.fromEntries(['name','date','verb','fact','source','caption'].map(k=>[k,document.getElementById(k)]));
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
const ctx=document.getElementById('scene').getContext('2d'),background=new Image();background.src='../assets/c13-light-texture.png';
window.render=(time,frame={})=>{
 const s=stateAt(time),t=s.t,p=s.p,d=shape(p);ctx.clearRect(0,0,1920,1080);ctx.drawImage(background,0,0);
 const path=new Path2D(d);ctx.save();ctx.translate(14,21);ctx.fillStyle='#d8d5c4';ctx.fill(path);ctx.restore();
 ctx.fillStyle='#f4eddd';ctx.fill(path);ctx.strokeStyle='#bfc4ae';ctx.lineWidth=1.6;ctx.stroke(path);
 const[x,y,c,d2,e,f,g,h,i,j,k,l]=p;
 ctx.save();ctx.clip(path);ctx.fillStyle='#eee3cc';ctx.beginPath();ctx.moveTo(e-140,f);ctx.quadraticCurveTo(g+60,h-80,g,h);ctx.lineTo(g+110,h+45);ctx.lineTo(e+100,f);ctx.fill();ctx.restore();
 ctx.strokeStyle='#b94d37';ctx.lineWidth=7;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(x+65,y+72);ctx.bezierCurveTo(c-130,d2+120,e-160,f+110,g-45,h-62);ctx.stroke();
 for(let n=0;n<5;n++){const move=ramp(t,4.354,5.317),x1=mix(x+105,k+170,move),y1=mix(y+132+n*34,l-34+n*9,move);ctx.strokeStyle='#6c8068';ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(x1,y1);ctx.quadraticCurveTo(mix(c-40,i-120,move),mix(d2+180+n*31,j-40+n*10,move),mix(e-150,g-130,move),mix(f+110+n*30,h-90+n*14,move));ctx.stroke();}
 style(el.name,s.nameVisible,s.nameX,s.nameY,1,s.nameOpacity);
 style(el.date,s.dateVisible,s.dateX,s.dateY,s.dateScale,ramp(t,2.426,2.72));
 style(el.verb,s.verbVisible,s.verbX,s.verbY,1,s.verbOpacity);
 style(el.fact,s.factVisible,s.factX,s.factY,1,s.factOpacity);
 const captionTime=frame.frameTime??t,caption=FILM.captions.find(c=>captionTime>=c.start&&captionTime<c.end);el.caption.textContent=caption?caption.text:'';
};
Promise.all([background.decode(),document.fonts.load('850 232px Noto'),document.fonts.load('550 52px Noto'),document.fonts.ready]).then(()=>{window.render(0);window.READY=true;});
