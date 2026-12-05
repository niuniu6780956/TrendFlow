window.READY=false;window.DUR=10;
const ctx=document.getElementById('scene').getContext('2d'),background=new Image();background.src='../assets/c13-light-texture.png';
const nodes=Object.fromEntries(['source','name','date','fact','caption'].map(id=>[id,document.getElementById(id)]));
window.stateAt=Motion.stateAt;
function paperPath(p){const{x,y,w,h,bend:b}=p;return new Path2D(`M${x} ${y+24} C${x+w*.3} ${y-b} ${x+w*.72} ${y+b} ${x+w} ${y+10} Q${x+w+12} ${y+h*.5} ${x+w-34} ${y+h} C${x+w*.66} ${y+h+b} ${x+w*.3} ${y+h-b} ${x} ${y+h-8} Q${x-18} ${y+h*.5} ${x} ${y+24}Z`);}
window.render=(time,frame={})=>{
 const s=Motion.stateAt(time),p=s.paper,c=s.camera;ctx.clearRect(0,0,1920,1080);ctx.drawImage(background,0,0,1920,1080);
 ctx.save();ctx.translate(960+c.x,480+c.y);ctx.scale(c.scale,c.scale);ctx.translate(-960,-480);
 const path=paperPath(p);ctx.save();ctx.shadowColor='#33453538';ctx.shadowBlur=32;ctx.shadowOffsetX=12;ctx.shadowOffsetY=18;ctx.fillStyle='#f8f1df';ctx.fill(path);ctx.restore();
 const light=ctx.createLinearGradient(p.x,p.y,p.x+p.w,p.y+p.h);light.addColorStop(0,'#fffaf0');light.addColorStop(.65,'#eee3cc');light.addColorStop(1,'#d6c9aa');ctx.fillStyle=light;ctx.fill(path);
 // Every internal mark and folded corner is clipped to the SAME animated silhouette.
 ctx.save();ctx.clip(path);ctx.globalAlpha=.19;ctx.drawImage(background,p.x-80*s.open,p.y,p.w+160,p.h);ctx.globalAlpha=1;
 ctx.fillStyle='#d6c5a3';ctx.beginPath();ctx.moveTo(p.x+p.w-95,p.y);ctx.quadraticCurveTo(p.x+p.w-75,p.y+100,p.x+p.w,p.y+125);ctx.lineTo(p.x+p.w+20,p.y);ctx.fill();
 for(let n=0;n<5;n++){const u=n/5,x=p.x+75+(n%2)*35*s.travel,y=p.y+135+n*61*(1-s.fold)+n*8*s.fold;ctx.strokeStyle='#627867';ctx.globalAlpha=.55;ctx.lineWidth=4;ctx.beginPath();ctx.moveTo(x,y);ctx.bezierCurveTo(x+p.w*.2,y-8*s.travel,p.x+p.w*.6,y+18*s.travel,p.x+p.w-95-(n%2)*60*(1-s.open),y);ctx.stroke();}
 ctx.globalAlpha=1;ctx.strokeStyle='#b94d37';ctx.lineWidth=7;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(p.x+50,p.y+p.h*.72);ctx.bezierCurveTo(p.x+p.w*.3,p.y+p.h*.5,p.x+p.w*.65,p.y+p.h*.95,p.x+p.w-70,p.y+p.h*.65);ctx.stroke();ctx.restore();ctx.restore();
 for(const b of s.texts){const e=nodes[b.id];e.style.display=b.opacity>0?'block':'none';e.style.opacity=b.opacity;e.style.transform=`translate(${b.x}px,${b.y}px) scale(${b.scale})`;}
 const ct=frame.frameTime??s.t;nodes.caption.textContent=FILM.captions.find(c=>ct>=c.start&&ct<c.end)?.text||'';
};
Promise.all([background.decode(),document.fonts.load('850 232px Noto'),document.fonts.load('550 52px Noto'),document.fonts.ready]).then(()=>{window.render(0);window.READY=true;}).catch(e=>{window.LOAD_ERROR=String(e);});
