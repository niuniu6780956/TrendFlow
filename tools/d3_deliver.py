"""Package only a genuinely rendered, technically/layout/hook reviewed D3."""
import json,shutil
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.music.library import AssetLibrary

BASE=ROOT/'output/TrendFlow-Opening-V0.5.3'


def main():
    p=Path(read(BASE/'current.json')['workspace']);technical=read(p/'qa/review-final/technical-review.json');layout=read(p/'qa/layout-review.json');hook=read(p/'qa/hook-review.json')
    assert technical['passed'] and layout['passed'] and hook['passed'],'Actual reviews must pass before delivery'
    assert hook['video_sha256']==layout['video_sha256']==sha(p/'out/final.mp4')
    independent=read(p/'qa/independent-visual-review.json');assert independent['verdict']=='acceptable_with_manual_review'
    assert sha(p/'audio/narration.wav')==read(p/'narration/production-ready.json')['audio_sha256']
    baseline=read(ROOT/'output/TrendFlow-Music-V0.5.2/delivered-openings.json');history=[]
    for r in baseline['outputs']:
        assert sha(Path(r['video']))==r['video_sha256']==sha(ROOT/'output/TrendFlow-Music-V0.5.2'/(r['variant']+'-AutoFA-15s.mp4'));history.append({'variant':r['variant'],'video':r['video'],'sha256':r['video_sha256'],'unchanged':True})
    target=BASE/'D3';target.mkdir(exist_ok=True)
    for folder in ('src','assets','audio','narration','storyboard','requirements','qa','research','music'):
        shutil.copytree(p/folder,target/folder,dirs_exist_ok=True)
    shutil.copytree(Path(hook['blind_input']['review_workspace']),target/'qa/hook-blind-material',dirs_exist_ok=True)
    (target/'logs').mkdir(exist_ok=True)
    for file in (p/'logs').glob('*'):
        if file.is_file():shutil.copy2(file,target/'logs'/file.name)
    shutil.copytree(ROOT/'output/TrendFlow-Music-V0.5.2/license-evidence/D2',target/'license-evidence',dirs_exist_ok=True)
    shutil.copy2(p/'out/final.mp4',BASE/'D3-AutoFA-15s.mp4')
    usage=read(p/'narration/voice-usage.json');failures=[read(p/'qa'/name) for name in ('planner-fallback.json','app-server-design-error.json')]
    model={'authoring':'Current Codex desktop session authored project-local source; official App Server planning unavailable due routing errors','failed_app_server_planning_attempts':2,'failure_records':failures,'input_tokens':None,'output_tokens':None,'cached_input_tokens':None,'token_note':'No usage event returned by failed App Server turns; current host-session/reviewer token usage not exposed. Unknown, not asserted zero.','paid_model_api_fallback':False}
    save(BASE/'model-usage.json',model);save(BASE/'voice-usage.json',usage)
    library=AssetLibrary()
    try:
        asset=library.get('8e85cdb216ab7bb7fe51a846c873ad1b');assert asset['sha256']==sha(p/'audio/library-source.wav')
        save(BASE/'music-provenance.json',asset);library.record_use(asset['id'],p.name,'D3',12.585,27.585,sha(p/'out/final.mp4'))
    finally:library.close()
    tests=(BASE/'automated-tests.txt').read_text(encoding='utf-8').strip().splitlines()[-1]
    report={'version':'0.5.3','delivered_at':now(),'task_id':p.name,'video':str(BASE/'D3-AutoFA-15s.mp4'),'video_sha256':sha(p/'out/final.mp4'),'width':1920,'height':1080,'fps':30,'duration':15,
        'actual_decoded_frames':technical['actual_decoded_frames'],'technical_checks':technical['checks'],'loudness_lufs':technical['loudness']['input_i'],'true_peak_dbtp':technical['loudness']['input_tp'],
        'layout':{'passed':layout['passed'],'sampled_frames':layout['coverage']['sampled_frames'],'issues':layout['issues'],'report':str(target/'qa/layout-review.json')},'hook':{'passed':hook['passed'],'blind_first':True,'report':str(target/'qa/hook-review.json'),'retention_rate':None},
        'independent_visual_review':str(target/'qa/independent-visual-review.json'),'actual_voice_duration':usage['actual_duration'],'voice_usage':usage,'model_usage':model,'automated_tests':tests,'historical_versions':history,
        'source':str(target/'src'),'stems':{name:str(target/'audio'/name) for name in ('narration.wav','music.wav','sfx.wav','final.wav')},
        'music':'Fright Night — Michael Ramir C. / Mixkit, user-approved D2 professional excerpt12.585–27.585s','paid_music_purchases':0,
        'repairs':['Headline line box and transition text overlap detected by actual geometry checks','Whole-case subtitle disclosed final answer early; split only at real natural contrast clause'],
        'render_engine_sha256':sha(ROOT/'trendflow/render.mjs'),'rollout':'D3 trial only. Await user approval before applying to complete production workflow.',
        'human_review_required':['actual viewing comfort and final visual acceptance','voice naturalness and continuous audio/video synchronization','full continuous motion quality'],
        'open_problems':['App Server control-plane workspace-routing failure unresolved; isolation unchanged','First unsuccessful TTS request billing unknown; no receipt returned','Heuristic layout and blinded still-image comprehension are not pixel-perfect semantic proof or real audience retention']}
    save(BASE/'acceptance-report.json',report)
    (BASE/'README.md').write_text(f'''# TrendFlow V0.5.3 D3 真实交付

新15秒1080p/30FPS开场，实际全片解码450帧，21项程序检查通过；布局{layout['coverage']['sampled_frames']}个帧时刻/事件边界检查通过。前3秒/5秒分别先盲述、冻结答案，再揭示预期主题对照。独立审片基于实际MP4抽帧，不能替代用户连续观看/试听。

主题先行：AI看对了图，为何还答错？随后以NVIDIA作者报告的曲线案例支撑，再引入AutoFA。图是明确标注的重绘示意；不声称独立复现实验或证明模型内部因果。曲线和答案卡分栏，文字不压缩/倾斜，字幕按完整问题或自然语义句组织。

实际修复：逐帧检查发现标题行盒溢出和转场文字交叠，已修正；盲审注意到字幕过早给出最终答案，已缩短字幕语义块，仅使用真实MiniMax单位边界，不重配音。修订前视频与报告保存在工作空间out/revisions及qa中。

配音：真实新音频{usage['actual_duration']:.3f}秒，成功请求报告95计费字符；首次代理路径请求网络失败，计费状态未知。第二次国内直连经过额外明确授权，合计上限140提交/240计费字符，没有第三次合成、没有自动重试或更换服务。成功部分按公开价格参考约0.03325元，实际账户扣费未查询，首次是否扣费未知。

音乐沿用已认可的专业Fright Night片段，真实来源/许可见D3/license-evidence；原生工具只生成补充音效。人声、BGM、SFX和混音在D3/audio。D1/D2文件哈希已核对，均保留不变。

自动化回归：{tests}。原有生产流程测试保留；未另行调用付费语音制作完整长片冒充回归。

模型方式：本次官方App Server握手及登录状态可用，但两次规划请求的workspace routing discovery超时/失败；未获取Token使用回执。当前Codex会话完成项目内源码，使用既有可信渲染桥实际渲染，独立审片会话完成媒体复核。没有伪造App Server成功、Token消耗或观众留存率，没有放开WSL沙箱。

文件：D3-AutoFA-15s.mp4；D3/src、assets、narration、storyboard、audio、qa、logs、requirements、research、license-evidence；acceptance-report.json、voice-usage.json、model-usage.json、automated-tests.txt。布局和开场报告在D3/qa。

当前为D3试验，完整视频工作流尚未默认启用新规则，等待用户观看确认后再推广。
''',encoding='utf-8')
    state=read(p/'task.json');state.update(state='completed',stage='d3_delivered_pending_user_review',completed_at=now(),revision=1);save(p/'task.json',state)
    print(json.dumps({'video':report['video'],'sha256':report['video_sha256'],'layout_frames':layout['coverage']['sampled_frames'],'tests':tests},ensure_ascii=False))


if __name__=='__main__':main()
