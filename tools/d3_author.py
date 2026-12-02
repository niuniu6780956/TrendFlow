"""Current Codex-session D3 authoring after documented App Server routing failure.

Uses the existing licensed library/mixer and unchanged trusted renderer.
"""
import json,shutil,subprocess
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.music.engine import read,sha
from trendflow.music.service import MusicService
from trendflow.creative import CreativeDirector,HookDirector
from trendflow.render_bridge import host_runtime
from trendflow.captions import build_captions

BASE=ROOT/'output/TrendFlow-Opening-V0.5.3'


def main():
    p=Path(read(BASE/'current.json')['workspace']);(p/'tools').mkdir(exist_ok=True);timing=read(p/'narration/timeline.json');assert (p/'narration/production-ready.json').is_file()
    # Merge only at existing provider-unit boundaries, never invent word times.
    from trendflow.captions import semantic_captions
    build_captions(p,semantic=True);caps=read(p/'narration/captions.json')['captions']
    units=timing['segments'][0]['timestamps'];joined='';projection=[]
    for unit in units:joined+=unit['text'];projection.extend([unit]*len(unit['text']))
    def anchor(text):return projection[joined.index(text)]['start']
    times={'case':anchor('英伟达'),'evidence':anchor('蓝线超过黄线'),'answer':anchor('却选黄线'),'tool':anchor('AutoFA'),'explain':timing['duration']+.16}
    (p/'narration/hook-expected.json').write_text(json.dumps(HookDirector().brief('AI图表问答中，识别到正确图像证据却仍给出矛盾答案；由NVIDIA报告的案例引入AutoFA失败分析。'),ensure_ascii=False,indent=2),encoding='utf-8')
    save(p/'requirements/creative-contract.json',{'policy':CreativeDirector().prompt('AI看对了图，为何还答错？'),'rollout':'D3 opt-in trial only; full production defaults unchanged until user approval','authoring_mode':'Current Codex session wrote source; separate App Server control-plane routing unavailable, not a claimed successful autonomous App Server turn'})
    plan={'mode':'library','asset_id':'8e85cdb216ab7bb7fe51a846c873ad1b','selection_reason':'User retained D2 professional suspense direction. Reuse its real analyzed Fright Night excerpt12.585–27.585s, with newly aligned speech/SFX; no music-engine redesign.','original':None,
        'clip':{'start':12.585,'end':27.585,'reason':'Explicit reuse of previously evaluated D2 excerpt with recorded real whole-song analysis and license'},
        'narrative_music_dip':{'start':times['answer']-.12,'end':times['answer'],'gain_db':-14},
        'sfx':{'engine':'native','bpm':60,'direction':'Supplementary accents only; professional external BGM remains the sole bed','arc':[{'start':0,'end':15,'intent':'Theme first, evidence then contradiction, restrained tool introduction'}],
            'tracks':[{'name':'case-transition','instrument':'whoosh','gain':.05,'parameters':{'peak':.7},'events':[{'at':times['case']-.21,'duration':.3,'notes':[],'velocity':.45}]},
                {'name':'evidence-tick','instrument':'tick','gain':.045,'parameters':{},'events':[{'at':times['evidence'],'duration':.1,'notes':[],'velocity':.4}]},
                {'name':'answer-impact','instrument':'impact','gain':.06,'parameters':{'size':.4},'events':[{'at':times['answer'],'duration':.4,'notes':[],'velocity':.45}]}]}}
    save(p/'narration/music-plan.json',plan);clock={**timing,'duration':15,'semantic_events':[{'anchor':key,'start':value} for key,value in times.items()]}
    service=MusicService();service.build(p,plan,15,clock,service.candidates(target_platform='douyin'))
    ff=host_runtime()['ffmpeg'];temporary=p/'audio/final-normalized.wav'
    result=subprocess.run([ff,'-y','-hide_banner','-i',str(p/'audio/final.wav'),'-af','loudnorm=I=-14:TP=-2:LRA=7:print_format=json','-ar','48000','-c:a','pcm_s16le',str(temporary)],capture_output=True,check=True)
    (p/'logs/level-correction.log').write_bytes(result.stderr);temporary.replace(p/'audio/final.wav')
    ready=read(p/'narration/music-ready.json')
    for item in ready['files']:
        if item['path']=='audio/final.wav':item['sha256']=sha(p/'audio/final.wav')
    ready['post_mix_quality_correction']={'filter':'loudnorm=I=-14:TP=-2:LRA=7','voice_file_unchanged':True};save(p/'narration/music-ready.json',ready)
    html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>开场</title><style>
@font-face{font-family:Noto;src:url('../assets/fonts/NotoSansSC.ttf')}@font-face{font-family:Archivo;src:url('../assets/fonts/Archivo.ttf')}
*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#111918;color:#f3f0e6;font-family:Noto}#hero{position:absolute;left:96px;top:260px;font-size:94px;font-weight:750;line-height:1.55;letter-spacing:-.025em;white-space:nowrap}#hero span{display:block}
.badge{position:absolute;left:1320px;width:450px;height:108px;display:flex;align-items:center;justify-content:center;font-size:42px;font-weight:600;border:2px solid;border-radius:18px}#good{top:345px;color:#9cb9ec}#wrong{top:535px;color:#d8b759}
#case-label{position:absolute;left:96px;top:228px;font-size:36px;font-weight:600}.legend{position:absolute;top:232px;font-size:32px}#blue-label{left:770px;color:#396bb7}#yellow-label{left:940px;color:#8a6715}
#graph{position:absolute;left:96px;top:320px;width:1000px;height:510px;overflow:visible}#case-note{position:absolute;left:96px;top:845px;font-size:28px;color:#59655e}
#evidence{position:absolute;left:1190px;top:302px;width:634px}#evidence-label{font-size:32px;color:#5b685f;margin-bottom:15px}#evidence-main{font-size:48px;font-weight:650;white-space:nowrap}#evidence-boundary{font-size:32px;margin-top:18px;white-space:nowrap}
#answer{position:absolute;left:1190px;top:565px;width:634px;height:174px;padding:22px 30px;background:#dfbd61;border-radius:16px;color:#252c22;font-size:32px}#answer-label{font-size:32px}#answer-main{font-size:58px;font-weight:750;line-height:1.3}
#tool-tag{position:absolute;left:1190px;top:810px;font-size:40px;font-weight:600;white-space:nowrap}
#tool-panel{position:absolute;left:1190px;top:300px;width:634px}#tool-name{font:700 80px Archivo,Noto;line-height:1.2}#tool-description{font-size:46px;font-weight:650;margin-top:24px;white-space:nowrap}#tool-purpose{font-size:33px;margin-top:36px;white-space:nowrap}#tool-limit{font-size:30px;margin-top:112px;color:#59655e}
#subtitle{position:absolute;left:100px;right:100px;bottom:83px;min-height:88px;display:flex;align-items:center;justify-content:center;font-size:46px;line-height:1.3;white-space:nowrap}#subtitle span{display:block;padding:.16em .6em;border-radius:9px;color:#f7f4eb;background:#15211eef;line-height:1.3}
#source{position:absolute;left:96px;top:1013px;font-size:28px;line-height:1.2;white-space:nowrap}#rule{position:absolute;left:96px;right:96px;top:180px;height:1px;background:currentColor;opacity:.18}
</style>
<div id="hero" data-layout-role="headline"><span>AI 看对了图，</span><span>为何还答错？</span></div>
<div id="good" class="badge" data-layout-role="annotation">识别正确</div><div id="wrong" class="badge" data-layout-role="annotation">回答却错了</div><div id="rule" data-layout-role="decorative"></div>
<div id="case-label" data-layout-role="body-text">NVIDIA 报告的曲线案例</div><div id="blue-label" class="legend" data-layout-role="annotation">蓝线</div><div id="yellow-label" class="legend" data-layout-role="annotation">黄线</div>
<svg id="graph" data-layout-role="chart" viewBox="0 0 1000 510"><g stroke="#283d31" opacity=".09" fill="none"><path d="M60 60V430H960M60 160H960M60 260H960M60 360H960"/></g><path id="yellow" data-layout-role="critical-graphic" d="M60 120 C250 120 450 180 580 210 S830 330 940 360" fill="none" stroke="#bd9231" stroke-width="9" stroke-linecap="round"/><path id="blue" data-layout-role="critical-graphic" d="M60 340 C250 390 470 290 580 210 S850 80 940 110" fill="none" stroke="#407cce" stroke-width="9" stroke-linecap="round"/><circle id="cross" data-layout-role="critical-graphic" cx="580" cy="210" r="20" fill="none" stroke="#223b30" stroke-width="2"/><circle id="dot" data-layout-role="critical-graphic" r="11" fill="#407cce" stroke="#f2efe5" stroke-width="4"/></svg>
<div id="case-note" data-layout-role="source-label">曲线为重绘示意，并非实验原图</div>
<div id="evidence"><div id="evidence-label" data-layout-role="annotation">推理记录中的判断</div><div id="evidence-main" data-layout-role="body-text">蓝线超过黄线</div><div id="evidence-boundary" data-layout-role="annotation">没有一条线始终在上</div></div>
<div id="answer" data-layout-role="annotation" data-layout-obstacle="true"><div id="answer-label">最终答案</div><div id="answer-main">黄线</div></div>
<div id="tool-tag" data-layout-role="body-text">AutoFA · 失败分析</div>
<div id="tool-panel"><div id="tool-name" data-layout-role="headline">AutoFA</div><div id="tool-description" data-layout-role="body-text">AI 失败分析工具</div><div id="tool-purpose" data-layout-role="annotation">从失败案例中寻找改进线索</div><div id="tool-limit" data-layout-role="source-label">研究预览，分析结果需人工复核</div></div>
<div id="subtitle" data-role="caption" data-layout-role="subtitle"><span></span></div><div id="source" data-layout-role="source-label">据 NVIDIA 作者报告 · 不代表独立复现</div>
<script src="data.js"></script><script src="motion.js"></script></html>'''
    (p/'src/index.html').write_text(html,encoding='utf-8')
    (p/'src/data.js').write_text('window.DATA='+json.dumps({'times':times,'captions':caps},ensure_ascii=False)+';',encoding='utf-8')
    motion='''const $=id=>document.getElementById(id),clamp=x=>Math.max(0,Math.min(1,x)),s=(t,a,b)=>{let u=clamp((t-a)/(b-a));return u*u*(3-2*u)},T=DATA.times;
const show=(id,v)=>{let e=$(id);e.style.opacity=Math.max(0,Math.min(1,v));e.style.visibility=v>.001?'visible':'hidden'};
const blue=$('blue'),yellow=$('yellow'),lb=blue.getTotalLength(),ly=yellow.getTotalLength();
window.DUR=15;window.READY=false;window.LAYOUT_EVENTS=[0,.3,2.2,2.45,2.6,T.case,T.case+.35,3.6665,T.evidence,T.answer,T.tool,T.explain,T.explain+.35,12.8,13.4];
window.render=function(t){t=clamp(t/15)*15;const intro=t<T.case,close=s(t,2.2,2.6),caseIn=s(t,T.case,T.case+.35),toolIn=s(t,T.explain,T.explain+.35);
 document.body.style.background=intro?'#111918':'#f2efe5';document.body.style.color=intro?'#f3f0e6':'#20372b';
 $('hero').style.top=(260-190*close)+'px';$('hero').style.fontSize=(94-40*close)+'px';$('hero').style.lineHeight='1.55';$('hero').querySelectorAll('span').forEach(e=>e.style.display=t<2.45?'block':'inline');
 show('hero',1);show('good',(1-s(t,2.2,2.6))*s(t,0,.28));show('wrong',(1-s(t,2.2,2.6))*s(t,.3,.65));show('rule',caseIn*.2);
 for(const id of ['case-label','blue-label','yellow-label','graph','case-note'])show(id,caseIn);
 $('graph').style.transform=`translateX(${20*(1-caseIn)}px) scale(${.985+.015*caseIn})`;
 blue.style.strokeDasharray=lb;yellow.style.strokeDasharray=ly;const draw=s(t,T.case,4.25);blue.style.strokeDashoffset=lb*(1-draw);yellow.style.strokeDashoffset=ly*(1-draw);
 show('cross',caseIn);$('cross').setAttribute('r',18+6*(1-s(t,T.evidence,T.evidence+.5)));
 const dot=blue.getPointAtLength(lb*(.62+.33*s(t,T.evidence,5.84)));$('dot').setAttribute('cx',dot.x);$('dot').setAttribute('cy',dot.y);show('dot',s(t,T.evidence,T.evidence+.25));
 show('evidence',s(t,3.6665,3.95)*(1-s(t,T.explain-.2,T.explain)));show('evidence-main',s(t,T.evidence,T.evidence+.25));show('evidence-boundary',s(t,5.465,5.8));
 show('answer',s(t,T.answer,T.answer+.2)*(1-s(t,T.explain-.2,T.explain)));$('answer').style.transform=`translateY(${12*(1-s(t,T.answer,T.answer+.2))}px)`;
 show('tool-tag',s(t,T.tool,T.tool+.25)*(1-s(t,T.explain-.2,T.explain)));show('tool-panel',toolIn);
 show('tool-purpose',s(t,11,11.4));show('tool-limit',s(t,11.6,12));
 $('tool-name').style.transform=`translateY(${12*(1-toolIn)}px)`;
 const caption=DATA.captions.find(c=>t>=c.start&&t<c.end);$('subtitle').querySelector('span').textContent=caption?caption.text:'';show('subtitle',caption?1:0);
 $('source').style.color=intro?'#b4bdb7':'#59655e';
};
Promise.all([document.fonts.load('750 54px Noto'),document.fonts.load('500 46px Noto'),document.fonts.load('700 80px Archivo')]).then(()=>document.fonts.ready).then(()=>{window.render(0);window.READY=true});'''
    (p/'src/motion.js').write_text(motion,encoding='utf-8')
    cuts=[0,times['case'],times['evidence'],times['answer'],times['explain'],15];goals=['前3秒明确AI视觉问答主题和反常问题','交代NVIDIA作者报告的案例与曲线交叉','显示模型识别到的证据','将最终答案与图中证据分栏对照','引入AutoFA失败分析与后续解说']
    shots=[{'id':f'S{i+1}','start':a,'end':b,'goal':goals[i],'state_change':['问题与正确识别/错误回答形成反差','同一曲线对象逐段展开至交点','蓝色标记沿正确曲线前进','图外答案卡出现，曲线和交叉点全程可见','保留案例图，以同一右栏承接失败分析工具介绍'][i],'evidence_ids':['F1','F3','F4'] if i>0 else ['F3','F4'],'speech_segment_ids':[0] if a<timing['duration'] else []} for i,(a,b) in enumerate(zip(cuts,cuts[1:]))]
    save(p/'storyboard/shots.json',{'shots':shots});(p/'storyboard/shots.md').write_text('\n'.join(f"{s['start']:.3f}–{s['end']:.3f}s：{s['goal']}；{s['state_change']}" for s in shots),encoding='utf-8')
    save(p/'src/timeline.json',{'duration':15,'fps':30,'shots':shots,'events':[{'event':key,'time':value,'basis':'Actual MiniMax word boundary' if key!='explain' else 'Actual decoded voice end plus160ms'} for key,value in times.items()],'speech_anchors':[{'text':k,'time':v} for k,v in times.items()],'holds':[[13.4,15]],'voice_authority':'Actual provider units and decoded sample count; no stretch or truncation'})
    unified=read(p/'narration/music-timeline.json');unified['shots']=shots;unified['visual_events']='src/timeline.json';save(p/'narration/music-timeline.json',unified)
    (p/'requirements/brief.md').write_text('''# D3 主题先行开场
主题：AI图表问答为何会识别正确证据却仍给出矛盾答案。前3秒用完整中文问题和“识别正确/回答却错了”建立继续观看理由，再用NVIDIA作者案例支撑；不把一个案例夸为普遍因果证明。
三个结构：①只改D2旧标题，改动最少但保留旧遮挡风险；②问题先行→持续曲线与图外答案分栏→AutoFA入口（选用）；③从AutoFA工具名进入再讲案例，术语对普通观众不够直接。
视觉沿用D2电影叙事的低频悬念、暗色转纸色、连续曲线，取消倾斜/压扁文字。头部主体问题、左侧曲线、右侧判断/答案、下方口播与来源各有独立区域。镜头里同一图形连续变化，不逐句换标题卡。重要节点使用实际语音时间，不套0–3/3–7的固定模板。
背景音乐：真实Mixkit Fright Night / Michael Ramir C.，沿用D2已分析片段；原生工具只补充音效。静音设计仅衰减背景音乐，不错误称全片静音。
真实新配音10.186秒，其余时间用于AutoFA引入和阅读收束。用户已经明确授权此D3直接输出MP4并做独立审片，无额外预览确认；完整视频等待新版方向确认后再推广。
创作模型情况：App Server握手可用但模型路由失败；当前Codex会话在项目目录完成源码，并保留失败日志与既有隔离策略。没有声称App Server本次成功执行了动画创作。
''',encoding='utf-8')
    save(p/'assets/manifest.json',{'assets':[{'path':str(f.relative_to(p)),'sha256':sha(f),'license':'Existing project-verified open font license; unchanged from validated environment'} for f in (p/'assets/fonts').glob('*') if f.is_file()]})
    shutil.copy2(ROOT/'trendflow/render.mjs',p/'tools/render.mjs');save(p/'requirements/runtime.json',host_runtime());save(BASE/'authoring.json',{'workspace':str(p),'times':times,'voice_sha256':sha(p/'audio/narration.wav'),'engine_sha256':sha(ROOT/'trendflow/render.mjs'),'mode':'current Codex session, existing trusted host render bridge'})
    print('D3 sources and mixed audio authored',json.dumps(times),flush=True)


if __name__=='__main__':main()
