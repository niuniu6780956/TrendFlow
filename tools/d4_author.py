"""One-off AutoFA D4 artwork, informed by the four actual user images.

No voice/music generation. No source-image raster is used as a scene.
"""
import json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.music.engine import read,sha

BASE=ROOT/'output/TrendFlow-Bold-V0.5.4'


def main():
    p=Path(read(BASE/'current.json')['workspace']);timing=read(p/'narration/timeline.json');units=timing['segments'][0]['timestamps'];text='';projection=[]
    for unit in units:text+=unit['text'];projection.extend([unit]*len(unit['text']))
    anchor=lambda phrase:projection[text.index(phrase)]['start']
    times={'case':anchor('英伟达'),'evidence':anchor('蓝线超过黄线'),'contrast':anchor('最后'),'answer':anchor('却选黄线'),'name':anchor('AutoFA'),'tool':anchor('追查'),'voice_end':timing['duration']}
    save(p/'requirements/d4-anchors.json',times)
    (p/'src/data.js').write_text('window.DATA='+json.dumps({'times':times,'captions':read(p/'narration/captions.json')['captions']},ensure_ascii=False)+';',encoding='utf-8')
    html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>D4</title><style>
@font-face{font-family:Noto;src:url('../assets/fonts/NotoSansSC.ttf');font-weight:100 900}@font-face{font-family:Archivo;src:url('../assets/fonts/Archivo.ttf');font-weight:100 900}
*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#191B1C;color:#EFEDE4;font-family:Noto;line-height:1.55}
#art{position:absolute;inset:0;width:1920px;height:1080px;overflow:hidden}#intro{position:absolute;left:80px;top:195px;width:1760px;text-align:center;font-weight:900;white-space:nowrap;line-height:1.55}#title-a{font-size:144px}#title-b{font-size:176px;color:#FF6840}
.word{position:absolute;top:105px;width:800px;text-align:center;font-size:104px;font-weight:900;line-height:1.55;white-space:nowrap}#left-word{left:80px;color:#EFEDE4}#right-word{left:1040px;color:#FF6840}
#brand{position:absolute;left:96px;top:242px;width:1728px;height:375px;text-align:center;font:900 300px/1.25 Archivo,Noto;white-space:nowrap}#brand span{color:#FF6840}
#purpose{position:absolute;left:96px;top:718px;width:1728px;font-size:76px;font-weight:800;text-align:center;white-space:nowrap}
#subtitle{position:absolute;left:96px;right:96px;bottom:92px;min-height:100px;display:flex;justify-content:center;align-items:center;font-size:52px;line-height:1.5;white-space:nowrap}#subtitle span{display:block;padding:3px 20px;color:#EFEDE4;background:#191b1ceb;line-height:1.5}
.source{position:absolute;left:96px;top:994px;width:1728px;text-align:center;font-size:36px;font-weight:500;line-height:1.5;white-space:nowrap}#case-source{color:#191B1C}#final-source{color:#EFEDE4}
</style>
<svg id="art" viewBox="0 0 1920 1080"><rect id="split-panel" data-layout-role="decorative" x="960" y="0" width="960" height="1080" fill="#EFEDE4"/>
<g id="camera"><path id="blue-curve" data-layout-role="critical-graphic" data-allow-crop="viewport" data-crop-reason="Intentional edge-to-edge curve and camera zoom; crossing is separately protected" fill="none" stroke="#2C60C4" stroke-width="42" stroke-linecap="round"/>
<path id="yellow-curve" data-layout-role="critical-graphic" data-allow-crop="viewport" data-crop-reason="Curve endpoints intentionally extend past the frame, not the crossing or evidence" fill="none" stroke="#D6A329" stroke-width="42" stroke-linecap="round"/>
<circle id="crossing" data-layout-role="critical-graphic" cx="960" cy="470" r="125" fill="none" stroke="#FF6840" stroke-width="7" stroke-dasharray="23 15"/>
<circle id="evidence-dot" data-layout-role="critical-graphic" r="16" fill="#EFEDE4" stroke="#2C60C4" stroke-width="7"/></g>
<path id="wrong-cross" data-layout-role="critical-graphic" d="M1260 330 L1660 710 M1260 710 L1660 330" fill="none" stroke="#FF6840" stroke-width="57" stroke-linecap="round"/>
<g id="not-equal" data-layout-role="critical-graphic" stroke="#FF6840" stroke-width="15" stroke-linecap="square"><path d="M902 458 H1018 M902 523 H1018 M1001 419 L919 564"/></g></svg>
<div id="intro"><div id="title-a" data-layout-role="headline">AI 看对了图</div><div id="title-b" data-layout-role="headline">为何还答错？</div></div>
<div id="left-word" class="word" data-layout-role="headline">识别对了</div><div id="right-word" class="word" data-layout-role="headline">却答错了</div>
<canvas id="brand" width="1728" height="375"></canvas><div id="purpose" data-layout-role="body-text">追查 AI 答错的线索</div>
<div id="subtitle" data-role="caption" data-layout-role="subtitle"><span></span></div>
<div id="case-source" class="source" data-layout-role="source-label">据 NVIDIA 作者报告 · 曲线为局部重绘示意</div>
<div id="final-source" class="source" data-layout-role="source-label">研究预览 · 非独立复现 · 分析结果需复核</div>
<script src="data.js"></script><script src="motion.js"></script></html>'''
    (p/'src/index.html').write_text(html,encoding='utf-8')
    js='''const $=id=>document.getElementById(id),C={black:'#191B1C',cream:'#EFEDE4',orange:'#FF6840'},T=DATA.times;
const clamp=x=>Math.max(0,Math.min(1,x)),ease=(t,a,b)=>{let u=clamp((t-a)/(b-a));return u*u*(3-2*u)},mix=(a,b,u)=>a+(b-a)*u;
const show=(id,alpha)=>{const el=$(id);el.style.opacity=clamp(alpha);el.style.visibility=alpha>.001?'visible':'hidden'};
const blue=[-100,760,280,780,650,490,960,470,1270,450,1660,160,2020,180],yellow=[-100,180,280,160,650,450,960,470,1270,490,1660,780,2020,760];
const check=[260,520,330,560,390,640,470,710,620,590,760,415,850,330],arc=[510,470,510,240,710,70,960,70,1210,70,1410,240,1410,470];
const path=a=>`M${a[0]} ${a[1]} C${a.slice(2,8).join(' ')} C${a.slice(8).join(' ')}`,lerp=(a,b,u)=>a.map((v,i)=>mix(v,b[i],u));

let brandPixels=null,brandInk=null;
const brandCanvas=$('brand'),brandContext=brandCanvas.getContext('2d',{willReadFrequently:true});
function prepareBrand(){
 brandContext.clearRect(0,0,1728,375);brandContext.font='900 300px Archivo';brandContext.textBaseline='alphabetic';
 const a=brandContext.measureText('Auto'),f=brandContext.measureText('FA'),m=brandContext.measureText('AutoFA'),width=a.width+f.width;
 const baseline=(375-((m.fontBoundingBoxAscent??m.actualBoundingBoxAscent)+(m.fontBoundingBoxDescent??m.actualBoundingBoxDescent)))/2+(m.fontBoundingBoxAscent??m.actualBoundingBoxAscent),x=(1728-width)/2;
 brandContext.fillStyle=C.cream;brandContext.fillText('Auto',x,baseline);brandContext.fillStyle=C.orange;brandContext.fillText('FA',x+a.width,baseline);
 brandPixels=brandContext.getImageData(0,0,1728,375);brandInk={left:x-m.actualBoundingBoxLeft,top:baseline-m.actualBoundingBoxAscent,right:x+m.actualBoundingBoxRight,bottom:baseline+m.actualBoundingBoxDescent};
}
function renderBrand(alpha){
 brandCanvas.style.opacity='1';brandCanvas.style.visibility=alpha>.08?'visible':'hidden';
 if(!brandPixels||alpha<=.08)return;
 if(alpha>=.999999){brandContext.putImageData(brandPixels,0,0);return;}
 const data=new Uint8ClampedArray(brandPixels.data);for(let i=3;i<data.length;i+=4)data[i]=Math.round(data[i]*alpha);brandContext.putImageData(new ImageData(data,1728,375),0,0);
}
window.layoutRegions=function(t){const alpha=ease(t,T.tool+.15,T.tool+.5);if(alpha<=.08||!brandInk)return[];const b=brandCanvas.getBoundingClientRect();return[{id:'brand-ink',role:'headline',surface_id:'brand',coordinate_space:'viewport',text:'AutoFA',font_size:300,font_weight:'900',bounds:{left:b.left+brandInk.left,top:b.top+brandInk.top,right:b.left+brandInk.right,bottom:b.top+brandInk.bottom},geometry_basis:'Actual fixed licensed-font ink metrics and current viewport canvas position; checked in actual frames'}]};

window.DUR=15;window.READY=false;window.LAYOUT_EVENTS=[0,.25,.6,T.case,T.case+.3,T.evidence,T.contrast,T.contrast+.4,T.answer,T.answer+.25,T.tool,T.tool+.45,10.2,10.6,11.9,12.2,13.4];
window.render=function(t){
 t=Math.max(0,Math.min(15,t));const inCase=t>=T.case&&t<T.contrast,morph=ease(t,T.contrast,T.contrast+.4),reveal=ease(t,T.tool,T.tool+.45),retire=1-ease(t,T.tool-.18,T.tool),zoom=1+.32*ease(t,T.evidence,T.contrast)*(1-morph);
 document.body.style.background=inCase?C.cream:C.black;
 show('intro',t<T.case?1:0);$('intro').style.transform='none';$('intro').style.top=(195+Math.round(28*(1-ease(t,0,.35))))+'px';
 show('title-a',1);show('title-b',ease(t,.12,.42));
 show('art',t>=T.case?1:0);show('split-panel',t>=T.contrast?1:0);$('split-panel').setAttribute('x',960+960*reveal);
 $('camera').setAttribute('transform',`translate(960 470) scale(${zoom}) translate(-960 -470)`);
 let b=lerp(blue,check,morph);if(t>=T.tool)b=lerp(check,arc,reveal);
 $('blue-curve').setAttribute('d',path(b));$('yellow-curve').setAttribute('d',path(yellow));
 const beforeTool=t<T.tool;const critical=beforeTool?'critical-graphic':'decorative';$('blue-curve').dataset.layoutRole=critical;
 $('blue-curve').setAttribute('stroke',t>=T.tool?C.orange:morph>.65?C.cream:'#2C60C4');
 $('blue-curve').setAttribute('stroke-width',t>=T.tool?mix(57,4,ease(t,T.tool,T.tool+.18)):mix(42,57,morph));
 $('blue-curve').style.strokeDasharray='none';$('yellow-curve').style.strokeDasharray='none';
 if(t<T.contrast){for(const id of ['blue-curve','yellow-curve']){const e=$(id),length=e.getTotalLength();e.style.strokeDasharray=length;e.style.strokeDashoffset=length*(1-ease(t,T.case,T.case+.8));}}
 else {$('blue-curve').style.strokeDashoffset=0;$('yellow-curve').style.strokeDashoffset=0;}
 show('blue-curve',t>=T.tool?mix(1,.12,ease(t,T.tool,T.tool+.18)):1);show('yellow-curve',(1-morph));
 show('crossing',ease(t,T.case+.18,T.case+.45)*(1-morph));$('crossing').setAttribute('r',125+12*ease(t,T.evidence,T.evidence+.6));
 const dot=$('blue-curve').getPointAtLength($('blue-curve').getTotalLength()*(.51+.31*ease(t,T.evidence,T.contrast)));$('evidence-dot').setAttribute('cx',dot.x);$('evidence-dot').setAttribute('cy',dot.y);show('evidence-dot',ease(t,T.evidence,T.evidence+.18)*(1-morph));
 show('left-word',ease(t,T.contrast+.4,T.contrast+.55)*retire);show('right-word',ease(t,T.answer,T.answer+.2)*retire);
 show('wrong-cross',ease(t,T.answer,T.answer+.2)*retire);$('wrong-cross').style.strokeDasharray='600 0';
 show('not-equal',ease(t,T.answer+.12,T.answer+.3)*retire);
 const brandIn=ease(t,T.tool+.15,T.tool+.5);renderBrand(brandIn);$('brand').style.transform='none';$('brand').style.top=(242+Math.round(30*(1-brandIn)))+'px';
 show('purpose',ease(t,10.2,10.6));show('case-source',ease(t,T.case+.05,T.case+.25)*(1-ease(t,T.contrast-.25,T.contrast-.03)));
 show('final-source',ease(t,11.9,12.2));
 const cap=DATA.captions.find(c=>t>=c.start&&t<c.end);$('subtitle').querySelector('span').textContent=cap?cap.text:'';show('subtitle',cap?1:0);
};
Promise.all([document.fonts.load('900 176px Noto'),document.fonts.load('500 52px Noto'),document.fonts.load('900 300px Archivo')]).then(()=>document.fonts.ready).then(()=>{prepareBrand();window.render(0);window.READY=true});'''
    (p/'src/motion.js').write_text(js,encoding='utf-8')
    cuts=[0,times['case'],times['contrast'],times['tool'],15];goals=['全屏大字明确AI识别与答案的冲突','曲线满屏，推进交叉点与蓝线证据','同一蓝线变形成正确符号，强烈对照错误答案','从对照构图揭晓AutoFA及其失败分析目的']
    shots=[{'id':f'S{i+1}','start':a,'end':b,'goal':goals[i],'state_change':['完整词组入场，橙红突出反常','从边缘描绘曲线，交叉点推近，蓝线标记向上越过','曲线连续变为识别正确的符号，错误符号按真实口播出现','分割面退出，符号过渡为分析弧线，大型文字揭晓'][i],'evidence_ids':['F1','F3','F4'],'speech_segment_ids':[0]} for i,(a,b) in enumerate(zip(cuts,cuts[1:]))]
    save(p/'storyboard/shots.json',{'shots':shots});(p/'storyboard/shots.md').write_text('\n'.join(f"{s['start']:.3f}–{s['end']:.3f}s：{s['goal']}；{s['state_change']}" for s in shots),encoding='utf-8')
    save(p/'src/timeline.json',{'duration':15,'fps':30,'shots':shots,'events':[{'event':k,'time':v,'basis':'Unchanged real D3 MiniMax word timing' if k!='voice_end' else 'Decoded PCM sample count'} for k,v in times.items()],'holds':[[13.4,15]],'reference_images':'creative/references/manifest.json','audio':'../audio/final.wav'})
    (p/'requirements/brief.md').write_text('''# D4 Bold Editorial Motion
实际参考：用户四张PNG已在当前Codex创作会话中查看，并以原始字节保存和作为App Server LocalImageInput提交；服务是否成功处理图像另见模型日志，不捏造成功。保留AI-Agent-1080p.mp4品质参考。
参考学习：①炭黑底上超大中文/橙红冲突；②大面积粗曲线与交叉焦点；③强烈对比分区与图形符号；④大型AutoFA及有限解释。不是把四张静图做轮播，最终画面不使用这些参考PNG作背景。
候选结构：A只加大D3字体（最小改动，但保留网页式构图）；B同一曲线从全屏图表变为识别符号，空间分割后揭晓工具（选用）；C全片纯动态排版（案例几何证据会变弱）。
主标题144/176px，关键词104px，字幕52px。品牌300px作为短拉丁专有名词的内容适配。Noto Sans SC实际可变wght100–900，采用真实900字重，OFL原许可保留。炭黑/奶油白/橙红为主，曲线蓝黄为必要语义色。
删除D3固定页眉、常驻解释、卡片和按钮。来源仅在案例及收束出现；不得删去NVIDIA报告、重绘示意、非独立复现和研究预览需复核的限定。第一阶段是问题式主题，不证明AI普遍完全理解图像。
声音：逐字节复用D3真实MiniMax人声、专业Fright Night、SFX与最终混音。没有配音重录、付费API或新音乐合成。
流程：先四张1920×1080关键构图独立审片，再检查三个转场与曲线连续运动，解决具体问题后导出完整15秒；审美和连续听感仍需用户终审。
''',encoding='utf-8')
    (p/'qa/review_log.md').write_text('# D4制作日志\n四张真实参考已查看，源码基于大字、满屏曲线、符号变换和空间重组原创。关键构图、转场与最终解码检查将分别记录；未先验宣称审美通过。\n',encoding='utf-8')
    save(p/'assets/manifest.json',{'assets':[{'path':str(f.relative_to(p)),'sha256':sha(f),'license':'Existing font with original OFL license in assets/fonts'} for f in (p/'assets/fonts').glob('*') if f.is_file()],
        'reference_images':'creative/references/manifest.json; reference only, not final raster backgrounds','artwork':'Original topic-specific SVG paths and typography authored in this Codex session'})
    save(p/'requirements/preview-job.json',{'version':'style-preview','times':[1.5,4.95,7.05,11.65,3.15,3.55,3.95,4.35,4.75,5.15,5.55],'transitions':[times['case'],times['contrast'],times['tool'],times['answer']]})
    print('D4 artwork ready',json.dumps(times),flush=True)


if __name__=='__main__':main()
