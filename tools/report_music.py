"""Package real V0.5.1 results, rights and timing limits without listening claims."""
import json,shutil,sqlite3
from pathlib import Path
from trendflow.config import ROOT,Settings
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.music.library import AssetLibrary

def main():
    base=ROOT/'output/TrendFlow-Music-V0.5.1';qa=read(base/'technical-report.json');hybrid=read(base/'hybrid-engine-report.json');plan=read(base/'composition-plan.json')
    if not qa['passed'] or not hybrid['voice_unchanged'] or not hybrid['warm_cache_reused']:raise ValueError('Real music verification has unresolved failures')
    skill=Settings().skill_path();audit=read(base/'skill-audit/comparison.json');current=[]
    for row in audit:
        installed=skill/row['path'];unchanged=sha(installed)==row['local_sha256'];current.append({'path':row['path'],'installed_unchanged_since_audit':unchanged,'normalized_same_as_repo':row['normalized_identical']})
        if not unchanged:raise ValueError('Installed Skill changed during the task')
    lib=AssetLibrary()
    try:assets=lib.search()+lib.search(kind='sfx');integrity=lib.db.execute('PRAGMA integrity_check').fetchone()[0]
    finally:lib.close()
    for case in ('A','B','C'):
        p=base/case
        (p/'README.md').write_text('# '+case+' 15秒试听\n\n上级目录的'+case+'-AutoFA-15s.mp4为可播放成片。\n\n独立音轨：audio/voice.wav（原始MiniMax完整首段＋静音）、audio/narration.wav（Skill标准化的同一人声）、audio/music.wav、audio/sfx.wav、audio/final.wav。\n\n时间轴：src/music-timeline.json / timeline.js；谱面：score.mjs.json或score.tone.js.json及sfx.mjs.json；原生工具日志与波形频谱见logs/及qa/。不包含新的TTS请求。音乐与口播听感尚待用户试听。\n',encoding='utf-8')
    library_bundle=base/'licensed-materials';library_bundle.mkdir(exist_ok=True)
    for item in assets:
        shutil.copy2(item['absolute_path'],library_bundle/Path(item['absolute_path']).name)
        shutil.copy2(ROOT/'media-library'/item['metadata']['evidence_file'],library_bundle/Path(item['metadata']['evidence_file']).name)
    save(base/'local-library-catalog.json',assets)
    calls=read(base/'music-model-call.json');usage=calls['usage']['total'];tests=(ROOT/'logs/music-full-regression.log').read_text(encoding='utf-8')
    shutil.copy2(ROOT/'logs/music-full-regression.log',base/'automated-tests.log')
    measured={'created_at':now(),'status':'technical_checks_passed_awaiting_user_audition','skill_comparison':current,'upstream':read(base/'skill-audit/upstream-version.json'),
        'technical':qa,'hybrid':hybrid,'library_integrity':integrity,'asset_count':len(assets),'local_assets':assets,'composition':plan,
        'model_usage':{'requested_model':'gpt-6.1-sol','actual_app_server_turns':1,'session_id':calls['session_id'],'input_tokens':usage['inputTokens'],'output_tokens':usage['outputTokens'],
            'cached_input_tokens':usage['cachedInputTokens'],'cache_write_input_tokens':usage['cacheWriteInputTokens'],'total_tokens':usage['totalTokens'],'cached_input_included_in_input':True,'actual_currency_charge':None},
        'paid_music_api_calls':0,'tts_calls':0,'music_model_downloads':0,'library_provenance_note':'C uses an actual previous AutoFA commissioned code-synthesized bed, not a third-party catalog track or newly generated music masquerading as existing music',
        'default':read(ROOT/'config/music.json'),'regression':tests,'render_engine_sha256':sha(ROOT/'trendflow/render.mjs'),
        'limits':['All15s comparisons use exactly the same complete first spoken paragraph, not the full47.1s explanation','Native beat analysis is an estimate; A104 authored BPM vs122.31 automatic estimate is a known mismatch','Native strong-beat grouping assumes4;7/8 and triple-meter downbeats are not verified','SFX/narrative events are measured aligned; most semantic events are not coincident with a detected music beat','No subjective listening preference or music taste evaluation has been fabricated','New music graph integration and modes tested; did not run another full45–60s video production through the entire new graph'],
        'export_paths':{'A':str(base/'A-AutoFA-15s.mp4'),'B':str(base/'B-AutoFA-15s.mp4'),'C':str(base/'C-AutoFA-15s.mp4')}}
    save(base/'acceptance-report.json',measured)
    lines=['# TrendFlow V0.5.1 实测与试听说明','',f'报告时间：{now()}（UTC，用户时区Asia/Shanghai）。','',
        '## 三段真实对照','',
        '|版本|实际音乐实现|设计与实测|','|---|---|---|',
        '|[A 原生电子](A-AutoFA-15s.mp4)|Motion Showreel原生合成器：rim、bass、pad、mallet四轨|D Dorian，非对称7/8设计，104 BPM；自动估计122.31 BPM，未假称正确|',
        '|[B Tone.js原创](B-AutoFA-15s.mp4)|真实Tone Offline：FM、AM、单音低音、膜鼓四轨，无采样下载|慢速三拍叙事；78 BPM设计，自动估计77.71 BPM|',
        '|[C 已有音乐＋音效](C-AutoFA-15s.mp4)|从本地库读取先前AutoFA原创音乐，叠加新程序化稀疏音效|有真实旧资产清单、生成源码与哈希；不是Pixabay/Mixkit/Freesound曲目|','',
        '- 每段1920×1080、30FPS、450帧、15秒，同一段MiniMax完整口播0–12.457520833秒，余下时间用于收束。三版逐样本人声PCM一致，原首段样本与原录音精确相同；没有新TTS或变速。',
        '- 核心内容相同，保留旧片曲线、判断与错误答案的画面，加入读取各自实测拍点的轻微视觉标记。不是三条不同解说稿，也未将后半段截断口播填入。',
        '- 每版audio目录提供独立voice、narration、music、sfx、final WAV；B另附四条Tone参考音轨。原生谱面、Tone谱面、统一时轴、混音元数据及完整工具日志一并保留。','',
        '## 实测','',
        *[f'- {r["case"]}：程序检测全部通过；MP4响度{r["loudness"]["input_i"]} LUFS，真峰值{r["loudness"]["input_tp"]} dBTP。' for r in qa['cases']],
        '- A的原始WAV真峰值合格，但首次AAC成片实测为-0.19dBTP，修复最终混音余量并复封装后才通过；原始混音、修复依据和最终测量均保留。',
        '- 6.357秒曲线交叉、10.240秒错误答案的SFX实测起音误差约0.04/0.08毫秒，说明共同时间轴有效；这是阈值起音计量，不等于用户感受到的卡点好坏。',
        '- 音乐拍点没有被虚报为完全一致：A两个叙事点距检测拍约191/232毫秒；B约63/0毫秒；C约157/163毫秒。保持口播准确优先，没有为追拍移动语音。',
        '- 原生beats的downbeats按4拍分组，不适合直接证明7/8或三拍的真正重拍。设计节奏与算法估计分别保存，A偏差如实保留，后续可人工听拍/指定BPM重新分析。',
        '- Hybrid默认引擎另完成真实构建：已有音乐、原创补充层、独立SFX同时存在；锁定原人声未改变，第二次缓存复用成功。该验证为音频构建，不另冒充第四条试听视频。','',
        '## 工程与来源','',
        '- 重点10个Skill文件与仓库统一换行后内容一致。保留现有Skill与视频引擎，仅项目音频工具副本补依赖路径、Chrome沙箱及Tone网络限制；原生合成器、音乐/音效、节拍、混音和语音时间工具复用。',
        '- Original / Library / Hybrid模式已接CLI与生产music节点。Hybrid为初始配置，用户试听偏好仍null，未擅自认定A/B/C胜出。',
        f'- 本地素材库保存名称、作者、商用/改编条件、署名、凭据文件及其哈希、BPM、风格、情绪、能量、拍点、潜在高潮；SQLite完整性{integrity}。外部无明确授权的不进入候选，不批量下载。',
        '- C为本用户既有委托原创音乐，来源证明在licensed-materials与existing-music-provenance.json；未伪造外站许可、作者或CC0，没有购买/付费音乐服务。',
        '- Tone15.1.22和ffprobe固定包已校验registry SHA512，只提取需要文件，不运行npm安装脚本；没有修改系统软件。',
        '- 为节省本机磁盘，FFmpeg/ffprobe副本使用同盘硬链接复用已验证二进制，清理仅本次下载的临时包；未删除既有项目、Skill或视频。','',
        '## 消耗与测试','',
        f'- Codex官方App Server / gpt-6.1-sol：实际1轮谱面规划。输入{usage["inputTokens"]:,}、输出{usage["outputTokens"]:,}、缓存输入{usage["cachedInputTokens"]:,}、合计{usage["totalTokens"]:,} Token；缓存输入包含在输入内。货币扣费与订阅余额接口未提供，保持未知。',
        '- MiniMax调用0次，付费音乐API0次，大型音频模型下载0次。','',
        '```text',tests.strip(),'```','',
        '- 新增测试包含许可/凭据缺失、去重、篡改、不可商用排除、谱面白名单与路径限制、拍点缺失与语义时轴优先、三模式严格区分；原视频/配音/新闻回归保留。',
        '- 所有音乐均实际生成并封装。未新增一条45～60秒完整生产任务；新音乐节点的自动化与Hybrid实测不能冒充另一次全链路成片验收。','',
        '## 等待用户试听','',
        '本报告没有评价“更好听”“更自然”或“卡点已感知通过”。请实际播放A/B/C后选择偏好；可选原生电子、Tone多轨、已有音乐＋音效，或继续Hybrid混合。config/music.json的最终试听选择保持待定。',
        '查看独立音轨可分别打开A/audio、B/audio、C/audio；混音与波形图在各版qa目录。']
    (base/'acceptance-report.md').write_text('\n'.join(lines),encoding='utf-8')
    (base/'README.md').write_text('# AutoFA 15秒音乐对照\n\n请实际试听：\n\n- [A 原生电子](A-AutoFA-15s.mp4)\n- [B Tone.js多轨原创](B-AutoFA-15s.mp4)\n- [C 既有授权音乐＋程序音效](C-AutoFA-15s.mp4)\n\n每版audio包含人声、BGM、音效和最终混音；core口播完全相同。C的已有音乐来自此前交付的AutoFA委托原创，不是外站曲目。\n\n完整实测、授权依据、消耗与边界见acceptance-report.md；最终音乐偏好待用户试听决定。\n',encoding='utf-8')
    print(json.dumps({'report':str(base/'acceptance-report.md'),'technical_passed':qa['passed'],'tests':tests.strip().splitlines()[-1],'default_preference':measured['default']['audition_preference']},ensure_ascii=False))
if __name__=='__main__':main()
