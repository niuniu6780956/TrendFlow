/* Original self-drawn abstraction. No historical facsimile. All states derive from t. */
window.READY=false;window.DUR=FILM.duration;window.RENDER_CONTEXT=true;
const stage=document.getElementById('stage'),canvas=document.getElementById('paper'),ctx=canvas.getContext('2d');
const ids=['source','ada','year','action','fact','caption'];const el=Object.fromEntries(ids.map(id=>[id,document.getElementById(id)]));
const q=new URLSearchParams(location.search);const W=Number(q.get('w'))||1920,H=Number(q.get('h'))||1080;
const scale=Math.min(W/1920,H/1080);stage.style.transform=`translate(${(W-1920*scale)/2}px,${(H-1080*scale)/2}px) scale(${scale})`;
canvas.width=1920;canvas.height=1080;
const clamp=x=>Math.max(0,Math.min(1,x)),ease=x=>{x=clamp(x);return x*x*(3-2*x)},ramp=(t,a,b)=>ease((t-a)/(b-a)),mix=(a,b,p)=>a+(b-a)*p;
function text(id,opacity,x=0,y=0,s=1){el[id].style.opacity=clamp(opacity);el[id].style.transform=`translate(${x}px,${y}px) scale(${s})`;el[id].style.transformOrigin='left top';}
function line(points,color,width){ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();}
window.render=(time,frame={})=>{
 const t=Math.max(0,Math.min(window.DUR,Number(time)||0)),a=FILM.anchors;
 const unfold=ramp(t,.05,2.9),yearIn=ramp(t,2.55,3.16),trans=ramp(t,3.86,4.2),settle=ramp(t,4.5,5.35),tail=ramp(t,a.voiceEnd,10);
 ctx.fillStyle='#eee9dc';ctx.fillRect(0,0,1920,1080);
 ctx.save();ctx.beginPath();ctx.rect(0,0,1920,820);ctx.clip();
 // The same sheet travels, folds into a ribbon and opens back into a reading plane.
 const left=mix(1220,126,unfold),top=mix(100,270,yearIn)-mix(0,174,settle)+tail*12;
 const right=mix(1820,1770,unfold)-tail*34,bottom=760-tail*18;
 const fold=150*Math.sin(Math.PI*trans)*(1-settle);
 ctx.beginPath();ctx.moveTo(left,top+80*(1-unfold));ctx.lineTo(right-150*(1-settle),top);ctx.lineTo(right,top+160+fold);ctx.lineTo(right-70*(1-settle),bottom);ctx.lineTo(left+50*(1-settle),bottom-45*(1-settle));ctx.closePath();ctx.fillStyle='#f8f4e9';ctx.fill();ctx.strokeStyle='#a8b7a4';ctx.lineWidth=2;ctx.stroke();
 // Long parallel edge paths visibly inherit the paper's changing geometry.
 ctx.globalAlpha=1-settle;
 for(let i=0;i<7;i++){
 const y=622+i*22;
 line([[mix(1240,left+50,unfold),y],[right-200,y-fold*.23],[right-58,y+fold*.12]],i===0?'#c6452f':'#bdc7b6',i===0?5:2);
 }
 ctx.globalAlpha=1;
 // Abstract paragraph strokes: no invented readable manuscript contents.
 const ink=trans*(1-settle);ctx.globalAlpha=ink;
 for(let i=0;i<5;i++){
 const y=650+i*26,slide=80*Math.sin((t-4.053)*3+i*.3);
 line([[260,y],[620+(i%3)*62,y]],'#163c30',11);
 line([[810+slide*(1-settle),y],[1040+(i%2)*65+slide*(1-settle),y]],'#163c30',11);
 }
 ctx.globalAlpha=1;
 // One red seam becomes the date underline, then the final sheet margin.
 line([[mix(1310,180,settle),mix(248,288,settle)],[mix(1310,180,settle),mix(700,708,settle)]],'#c6452f',7);
 ctx.restore();
 // A clean caption zone is never crossed by the sheet or its information stream.
 ctx.fillStyle='#eee9dc';ctx.fillRect(0,830,1920,250);
 text('source',1,0,-tail*4);
 text('ada',1-yearIn,-120*yearIn,0,1-.03*yearIn);
 text('year',yearIn,0,-106*settle+tail*8,mix(1,.74,settle)-tail*.018);
 text('action',trans*(1-settle),-65*settle,0);
 text('fact',ramp(t,4.736,5.16),0,-28*settle+tail*5,1-tail*.018);
 const captionTime=frame.frameTime??t;const caption=FILM.captions.find(c=>captionTime>=c.start&&captionTime<c.end);
 el.caption.textContent=caption?caption.text:'';
};
Promise.all([document.fonts.load('850 158px Noto'),document.fonts.load('550 52px Noto'),document.fonts.ready]).then(()=>{if(!document.fonts.check('850 158px Noto'))throw Error('Local Noto font unavailable');window.render(0);window.READY=true;});
