/* Shared geometry: browser drawing and Node verification consume this exact state. */
(function(root){
const clamp=x=>Math.max(0,Math.min(1,x)),smooth=x=>{x=clamp(x);return x*x*x*(10+x*(-15+6*x));},r=(t,a,b)=>smooth((t-a)/(b-a)),lerp=(a,b,p)=>a+(b-a)*p;
function stateAt(time){
 const t=Math.max(0,Math.min(10,time)),fold=r(t,5.805,6.769),travel=r(t,6.769,7.744),open=r(t,7.744,8.707),close=r(t,9.195,9.683);
 // Camera moves into the translation result, then pulls back to its full relationship.
 const camera={scale:1+.035*fold-.055*open+.015*close,x:18*travel-20*open,y:-16*fold+25*open};
 const map=(id,x,y,w,h,opacity=1)=>({id,x:960+(x-960)*camera.scale+camera.x,y:480+(y-480)*camera.scale+camera.y,w:w*camera.scale,h:h*camera.scale,opacity,scale:camera.scale});
 const nameOut=r(t,2.90,2.98),yearIn=r(t,2.985,3.06);
 const texts=[map('source',150,100,650,64),map('name',125-22*nameOut,242-12*nameOut,760,440,t<2.98?1-nameOut:0),
 map('date',130+170*fold+60*open,300-55*fold-15*open,810,270,t>=2.985?yearIn:0),
 map('fact',132+168*fold+60*open,650-120*fold+5*open,805,130,t>=4.1?1:0)];
 // Right-side document becomes a wide, curved baseline. No reset of coordinates.
 const paper={x:lerp(1170+28*(1-r(t,0,.9)),310,r(t,6.293,6.769))-30*travel+55*open,y:lerp(190-20*r(t,0,.9),720,r(t,5.805,6.293))+35*travel+18*open,w:lerp(570,1260,r(t,6.293,6.769))+90*open,h:lerp(650,115,r(t,5.805,6.293))-15*open,bend:25+18*travel-25*open+8*close};
 const caption=FILM.captions.find(c=>t>=c.start&&t<c.end);
 return {t,texts,paper,camera,fold,travel,open,close,caption:caption?.text||''};
}
root.Motion={stateAt,r,lerp};
})(typeof window==='undefined'?globalThis:window);
