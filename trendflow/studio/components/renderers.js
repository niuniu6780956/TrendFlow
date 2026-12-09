// D.4 candidate components. Host-rendered engineering preview, never an Agent report.
const images=new Map();
const clamp=x=>Math.max(0,Math.min(1,x));
export const ease=(x,name='cubic')=>{x=clamp(x);return name==='linear'?x:name==='sine'?(1-Math.cos(Math.PI*x))/2:1-(1-x)**3;};
export async function prepare(data){
 for(const ch of data.chapters)for(const s of ch.scenes){const file=s.params?.image;
  if(file&&!images.has(file)){if(!/^\/assets\/[a-zA-Z0-9_.-]+$/.test(file))throw Error('Only staged local images allowed');const image=new Image();image.src=file;await image.decode();images.set(file,image);}}
}
function text(c,value,x,y,size,color,maxWidth=900,weight=600){
 c.fillStyle=color;c.font=`${weight} ${size}px "${c.__family||'Noto'}"`;c.textBaseline='top';
 let row='',line=0;for(const letter of String(value)){if(c.measureText(row+letter).width>maxWidth){c.fillText(row,x,y+line*size*1.25);row='';line++;if(line===3)break;}row+=letter;}if(line<3)c.fillText(row,x,y+line*size*1.25);
}
function line(c,x1,y1,x2,y2,color,width=3){c.strokeStyle=color;c.lineWidth=width;c.beginPath();c.moveTo(x1,y1);c.lineTo(x2,y2);c.stroke();}
function circle(c,x,y,r,color){c.fillStyle=color;c.beginPath();c.arc(x,y,Math.max(.01,r),0,2*Math.PI);c.fill();}
function rounded(c,x,y,w,h,color,r=20){c.fillStyle=color;c.beginPath();c.roundRect(x,y,w,h,r);c.fill();}
function background(c,t,p){
 c.fillStyle=p[0];c.fillRect(0,0,1920,1080);
 const glow=c.createRadialGradient(1450+35*Math.sin(t*.4),310,20,1450,310,850);glow.addColorStop(0,p[2]+'28');glow.addColorStop(1,p[0]+'00');c.fillStyle=glow;c.fillRect(0,0,1920,1080);
 c.globalAlpha=.09;for(let i=0;i<18;i++){const x=i*130+(t*9)%130;line(c,x,0,x-240,1080,p[1],1);}c.globalAlpha=1;
}
export function drawComponent(c,type,params,t,duration,brief){
 const p=params.colors||brief.palette,e=ease(t/Math.min(.9,duration*.3),params.easing),out=ease((duration-t)/.45),a=e*out;
 c.__family=/^[a-zA-Z0-9 _-]+$/.test(params.font||'')?params.font:'Noto';
 if(c.__family==='Noto Sans SC')c.__family='Noto';
 c.save();c.globalAlpha=(params.entry==='none'?1:e)*(params.exit==='none'?1:out);
 c.translate((params.position?.x||0)+(params.entry==='none'?0:(1-e)*55)+(params.exit==='slide'?(1-out)*70:0),params.position?.y||0);
 const title=params.text||type;const size=params.size||brief.title_size;
 if(type==='dynamic_title'||type==='chapter_open'||type==='text_reveal'){
  const visible=type==='text_reveal'?title.slice(0,Math.ceil(title.length*ease(t/1.6))):title;
  text(c,visible,110,240,size,p[1],1420,700);line(c,112,620,112+1300*e,620,p[2],6);
  text(c,params.subtitle||'真实素材 · 确定性动画 · 本地工程验收',115,680,42,p[2],1500);
  if(type==='chapter_open')circle(c,1650,300,55+8*Math.sin(t*1.7),p[3]);
 }else if(type==='number_roll'){
  text(c,title,110,200,(params.size||68),p[1]);text(c,Math.round((params.value??30)*ease(t/2)).toString(),180,360,230,p[2],1000,700);text(c,params.unit||'FPS / 示例参数',780,530,48,p[1]);
 }else if(type==='image_motion'){
  text(c,title,110,220,(params.size||82),p[1],760);const im=images.get(params.image);c.save();c.beginPath();c.roundRect(1040,180,740,590,35);c.clip();
  if(im){const scale=1.02+.05*Math.sin(t*.6);const ratio=Math.max(740/im.width,590/im.height)*scale;const w=im.width*ratio,h=im.height*ratio;c.drawImage(im,1410-w/2+20*Math.sin(t*.5),475-h/2,w,h);}
  else{rounded(c,1040,180,740,590,p[2]);circle(c,1410,470,140,p[0]);}c.restore();
 }else if(type==='timeline'){
  text(c,title,110,190,(params.size||84),p[1],1600);line(c,180,530,1740,530,p[2],7);
  for(let i=0;i<4;i++){const x=180+i*520;circle(c,x,530,18+8*ease((t-i*.4)/.7),p[3]);text(c,(params.labels||['输入','制作','渲染','验收'])[i],x-30,600,48,p[1],340);}
 }else if(type==='chart'){
  text(c,title,110,180,(params.size||78),p[1],1600);const values=params.values||[12,12,12],max=Math.max(...values,1);
  values.forEach((v,i)=>{const h=v/max*330*ease((t-i*.12)/1.2);rounded(c,320+i*450,740-h,240,h,p[i%2+2]);text(c,String(v),380+i*450,320,60,p[1]);});
 }else if(type==='flowchart'){
  text(c,title,110,180,(params.size||80),p[1]);for(let i=0;i<3;i++){const x=150+i*570;rounded(c,x,410,470,200,p[0]);c.strokeStyle=p[2];c.lineWidth=3;c.strokeRect(x,410,470,200);text(c,(params.labels||['真实输入','分章制作','完整合成'])[i],x+45,465,56,p[1],390);if(i<2)line(c,x+480,510,x+550,510,p[3],6);circle(c,x+470+70*((t*.6)%1),510,7,p[3]);}
 }else if(type==='comparison'){
  text(c,title,110,170,(params.size||80),p[1]);line(c,960,340,960,790,p[2],3);for(let i=0;i<2;i++){text(c,(params.labels||['统一视觉规范','章节局部变化'])[i],150+i*960,380,62,p[1],750);circle(c,460+i*960,650,65+22*Math.sin(t*.7+i),p[i+2]);}
 }else if(type==='code_demo'){
  text(c,title,110,170,(params.size||78),p[1]);rounded(c,150,340,1620,430,'#102632');const rows=params.lines||['render(time) → frame','chapter.cache → reuse','compose(chapters) → MP4'];rows.forEach((row,i)=>{const n=Math.ceil(row.length*ease((t-i*.3)/1.1));text(c,row.slice(0,n),220,410+i*100,48,i===1?p[3]:p[2],1450);});
 }else if(type==='transition'){
  text(c,title,110,200,(params.size||86),p[1]);const phase=ease((Math.sin(t*.8)+1)/2);circle(c,400+950*phase,560,100,p[2]);line(c,400,710,1350,710,p[3],5);text(c,'连续位置与速度 · 不依赖上一帧',110,760,44,p[1],1600);
 }else if(type==='background'){
  text(c,title,110,220,(params.size||90),p[1]);for(let i=0;i<4;i++){c.globalAlpha=a*.2;circle(c,1200+70*i+30*Math.sin(t*.5+i),380+80*i,180-i*24,p[i%2+2]);}c.globalAlpha=a;text(c,'克制纹理 / 光影 / 空间层次',115,690,50,p[1],1600);
 }else if(type==='subtitle_safe'){
  text(c,title,110,220,(params.size||88),p[1]);rounded(c,120,420,1680,330,'#17333f');text(c,'主视觉与字幕分别拥有安全区域',180,510,64,p[2],1500);line(c,120,845,1800,845,p[3],3);
 }else throw Error('Unknown component '+type);
 c.restore();
}
export function renderProject(canvas,caption,data,time){
 const t=Math.max(0,Math.min(data.duration-.00001,time));let start=0,ch=data.chapters[0],local=t;
 for(const item of data.chapters){if(t<start+item.duration){ch=item;local=t-start;break;}start+=item.duration;}
 const c=canvas.getContext('2d');c.__family='Noto';c.setTransform(data.width/1920,0,0,data.height/1080,0,0);c.globalAlpha=1; background(c,local,ch.palette||data.brief.palette);
 const p=ch.palette||data.brief.palette;text(c,data.fixture?'TRENDFLOW / 工程夹具 · 既有旁白复用':'TRENDFLOW / 制作候选 · 专业审片待完成',110,66,34,p[2],1600);
 text(c,ch.title||ch.id,110,122,38,p[1],1600);
 const scene=ch.scenes.find(s=>s.start<=local&&local<s.end)||ch.scenes[ch.scenes.length-1];
 drawComponent(c,scene.component,{...scene.params,text:scene.text,colors:scene.params?.colors||p},local-scene.start,scene.end-scene.start,data.brief);
 const sub=(ch.captions||[]).find(s=>s.start<=local&&local<s.end);caption.style.fontSize=((scene.params?.caption_size||data.brief.caption_size)*data.height/1080)+'px';caption.style.display=sub?'block':'none';caption.textContent=sub?.text||'';
}
