"""Verify and package the newly rendered D4 without overwriting older cuts."""
import json,shutil,subprocess
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.render_bridge import host_runtime
from trendflow.music.library import AssetLibrary

BASE=ROOT/'output/TrendFlow-Bold-V0.5.4'


def main():
    p=Path(read(BASE/'current.json')['workspace']);tech=read(p/'qa/review-final/technical-review.json');layout=read(p/'qa/layout-review.json');final_review=read(p/'qa/independent-final-review.json')
    assert tech['passed'] and layout['passed'] and final_review['verdict']=='acceptable_with_manual_review'
    assert read(p/'qa/independent-motion-preview.json')['verdict']=='acceptable_for_final_render'
    gate=read(p/'qa/pre-export-gate.json');assert not gate['complete_mp4_existed_before_gate']
    assert gate['source_files']=={str(f.relative_to(p)):sha(f) for f in (p/'src').rglob('*') if f.is_file()}
    voice=read(p/'requirements/audio-reuse.json');assert all(sha(p/'audio'/name)==value for name,value in voice['files'].items())
    source=Path(voice['source_workspace']);ff=host_runtime()['ffmpeg']
    def audio_packets(file):return subprocess.run([ff,'-v','error','-i',str(file),'-map','0:a:0','-c','copy','-f','hash','-hash','sha256','-'],capture_output=True,check=True).stdout.decode().strip()
    packet_comparison={'D3':audio_packets(source/'out/final.mp4'),'D4':audio_packets(p/'out/final.mp4')};packet_comparison['identical']=packet_comparison['D3']==packet_comparison['D4']
    samples=read(p/'qa/layout-samples.json')['samples'];metrics=[]
    for t in (1.5,4.95,7.05,11.65):
        sample=min(samples,key=lambda r:abs(r['time']-t));metrics.append({'requested_time':t,'sample_time':sample['time'],'actual_text':[{'id':r['id'],'text':r['text'],'font_px':r.get('font_size'),'font_weight':r.get('font_weight'),'bounds':r['bounds']} for r in sample['regions'] if r.get('text')]})
    save(p/'qa/design-measurements.json',{'keyframes':metrics,'aesthetic_verdict':'Independent visual reports and user viewing; these measurements alone do not prove impact','source_notes':'Source36px at specific evidence/closing moments; no persistent header or ornamental English','brand_size_exception':'AutoFA300px: short Latin proper name enlarged per user reference4'})
    unified=read(p/'narration/music-timeline.json');unified.update(shots=read(p/'storyboard/shots.json')['shots'],D4_visual_timeline='src/timeline.json',D4_visual_notes={'brand_reveal_start':read(p/'requirements/d4-anchors.json')['tool']+.15,'purpose_start':10.2,'source_note_showing':'case and ending only'},audio_unchanged_from='D3');save(p/'narration/music-timeline.json',unified)
    history=[]
    for row in read(ROOT/'output/TrendFlow-Music-V0.5.2/delivered-openings.json')['outputs']:
        assert sha(Path(row['video']))==row['video_sha256'];history.append({'variant':row['variant'],'path':row['video'],'sha256':row['video_sha256'],'unchanged':True})
    d3=read(ROOT/'output/TrendFlow-Opening-V0.5.3/acceptance-report.json');assert sha(Path(d3['video']))==d3['video_sha256'];history.append({'variant':'D3','path':d3['video'],'sha256':d3['video_sha256'],'unchanged':True})
    target=BASE/'D4';target.mkdir(exist_ok=True)
    for folder in ('src','assets','audio','narration','research','storyboard','requirements','qa','creative','music','logs'):shutil.copytree(p/folder,target/folder,dirs_exist_ok=True)
    shutil.copytree(p/'reference',target/'reference',dirs_exist_ok=True)
    (target/'tools').mkdir(exist_ok=True);(target/'out').mkdir(exist_ok=True);shutil.copy2(ROOT/'trendflow/render.mjs',target/'tools/render.mjs')
    (target/'BUILD.md').write_text('# 本机重建\n在本目录打开PowerShell，沿用requirements/runtime.json记录的现有运行环境：\n\n```powershell\nnode tools/render.mjs stills\nnode tools/render.mjs final\n```\n\n源码src、合法字体assets/fonts和锁定音轨audio均已包含。输出到本目录out，不覆盖历史成片；无需配音、音乐生成或付费API。渲染器未改。\n',encoding='utf-8')
    shutil.copytree(ROOT/'output/TrendFlow-Music-V0.5.2/license-evidence/D2',target/'license-evidence',dirs_exist_ok=True)
    shutil.copy2(p/'out/final.mp4',BASE/'D4-AutoFA-15s.mp4');shutil.copy2(p/'qa/style-preview/compositions-sheet.jpg',BASE/'four-compositions.jpg');shutil.copy2(p/'qa/style-preview/frame-00.png',BASE/'D4-cover.png')
    tests=(BASE/'automated-tests.txt').read_text(encoding='utf-8').strip().splitlines()[-1]
    model_error=read(p/'qa/image-model-error.json') if (p/'qa/image-model-error.json').exists() else None
    model_result=read(p/'requirements/image-model-result.json') if (p/'requirements/image-model-result.json').exists() else None
    report={'version':'0.5.4','reported_at':now(),'task_id':p.name,'video':str(BASE/'D4-AutoFA-15s.mp4'),'sha256':sha(p/'out/final.mp4'),'dimensions':[1920,1080],'fps':30,'duration':15,'decoded_frames':tech['actual_decoded_frames'],
        'technical_checks':tech['checks'],'layout_passed':layout['passed'],'layout_samples':layout['coverage']['sampled_frames'],'loudness_lufs':tech['loudness']['input_i'],'true_peak_dbtp':tech['loudness']['input_tp'],
        'actual_references':read(p/'requirements/visual-session-inputs.json'),'style_persistence':{'guide':'creative/style-guide.md','typography':'creative/typography-rules.json','references':'creative/references','automatic_workspace_copy':True,'default_sdk_visual_input':'Four actual LocalImageInput images'},
        'model_path':'Current Codex creation session received actual attached rasters and inspected all four images; SDK supplement status recorded separately','app_server_error':model_error,'app_server_result':model_result,'model_tokens_not_exposed':True,
        'paid_api_calls':0,'new_tts_requests':0,'new_music_generation':0,'audio_reuse':voice,'encoded_audio_comparison':packet_comparison,'historical_versions':history,'pre_export_gate':gate,'tests':tests,
        'independent_reports':['D4/qa/independent-key-compositions.json','D4/qa/independent-motion-preview.json','D4/qa/independent-determinism-recheck.json','D4/qa/independent-final-review.json'],'design_measurements':'D4/qa/design-measurements.json','source':'D4/src','full_resolution_keyframes':[str(target/r['path']) for r in read(p/'qa/style-preview/page-review.json')['frames'][:4]],
        'render_engine_sha256':sha(ROOT/'trendflow/render.mjs'),'manual_acceptance_required':['aesthetic preference and visual impact','full continuous viewing and listening comfort','perceptual audio-visual synchronization'],
        'not_claimed':['real audience retention','perfect beat recognition','complete subjective viewing/listening by sampled-image reviewer','successful App Server image processing when its routing request failed']}
    save(BASE/'acceptance-report.json',report)
    library=AssetLibrary()
    try:library.record_use('8e85cdb216ab7bb7fe51a846c873ad1b',p.name,'D4',12.585,27.585,report['sha256'])
    finally:library.close()
    (BASE/'README.md').write_text(f'''# TrendFlow V0.5.4 D4

实际新片：D4-AutoFA-15s.mp4，1920×1080 /30FPS /15秒；全片450帧解码，21项程序检查与{layout['coverage']['sampled_frames']}个布局时刻检查通过。{tests}。

四张用户原图已实际进入当前Codex创作会话并被查看，原始PNG与哈希保存在creative/references；官方App Server补充提交同样使用四个LocalImageInput，但路由状态另行保留，未谎称失败请求已处理图像。四图不是最终视频背景，所有视觉由新SVG/文字代码制作。

主标题144/176px、关键词104px、字幕52px；Noto Sans SC真实900可变粗体，OFL保留。短工具名AutoFA300px按内容适配。除阶段性来源与事实限定外，移除了D3页眉/说明栏/小标签/按钮式卡片。

四构图→曲线推进/三处换镜及答案重点连续帧独立审查→冻结源与音轨→完整渲染→实际MP4独立抽帧复核，均保留原始记录。修复了来源字号/底部留边及入场弧线可能压住工具名的问题。不是用无重叠检测代替审美；独立审片范围与不确定性均在报告内。

D3的人声、专业BGM、SFX、混音全部逐字节复用，本次付费API0、TTS0、音乐合成0。最终AAC音频包与D3一致：{packet_comparison['identical']}。D1/D2/D3哈希核对未变。

来源与事实边界：据NVIDIA作者报告，曲线为局部重绘示意；AutoFA是需复核分析结果的研究预览，未宣称独立复现或证明内部因果。专业Fright Night来源许可及原OFL文件保留在交付目录。

长期规则：项目creative/style-guide.md、typography-rules.json、references/；新任务自动复制，默认SDK视觉调用原生提交四张真实图像。旧CLI/MCP保留本地查看指令，不假称已有原生图像传输。WSL根拒绝与创作网络禁用未放宽，新增creative目录只读。

交付目录D4包含源码、字体/许可、四参考、四张完整分辨率构图、转场与成片联系表、独立审片、布局、统一时间轴、四条音轨和日志。acceptance-report.json给出实际方法与消耗。最终视觉冲击力、连续听感和观看舒适度请用户验收；不生成留存率或审美保证。
''',encoding='utf-8')
    state=read(p/'task.json');state.update(state='completed',stage='d4_delivered_pending_user_aesthetic_review',completed_at=now());save(p/'task.json',state)
    print(json.dumps({'video':report['video'],'sha256':report['sha256'],'tests':tests,'same_audio_packets':packet_comparison['identical'],'paid_api_calls':0},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
