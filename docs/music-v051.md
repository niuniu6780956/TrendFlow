# V0.5.1 混合音乐引擎

本次保留本地 motion-showreel Skill 与既有视频渲染器。已对照 ConardLi/garden-skills 的 motion-showreel 最新提交 `9a31c6019c9088d1452fb0717f964b868e0e4a35`（release 0.2.1）：SKILL、sound、narration、craft、audio.mjs、narration.mjs、两种 score starter、timeline.js、tone-render.mjs 共10个文件统一换行后内容一致。原始文件指纹及仓库快照在 `output/TrendFlow-Music-V0.5.1/skill-audit/`，没有覆盖本地安装。

## 复用范围

`vendor/motion-showreel-audio` 为本地版本的独立副本。原生合成器、session buses、乐器、母带、Tone Offline、节拍/能量分析和独立BGM/SFX/人声混音均直接复用已有实现。没有新增音频模型或第三方音乐生成API。只有两份兼容适配：从显式路径查找现有Playwright与独立Tone依赖；要求Chrome进程沙箱并限制Tone渲染页仅访问本机loopback。原生脚本入口及合成器保持不变。

Tone15.1.22（MIT）与ffprobe-static3.1.0使用固定npm包及registry提供的SHA512校验，只提取所需bundle/本机二进制与许可证，不执行npm生命周期脚本、不修改系统软件。`tools/install_music_dependencies.py`与`prepare_music_runtime.py`记录安装及适配。已安装Skill文件仍原样保留。

## 三种模式

- **Original**：Codex根据内容产生受限谱面数据，通过原生session或Tone.js编曲。谱面含BPM、节奏方向、调式、段落/情绪曲线、独立轨道、音符、时间、力度与稀疏音效。受信任编译器仅把白名单乐器/有界参数/音符转换为Skill score，不在宿主运行模型返回的任意Node代码。不是固定和弦、旋律或模板填充。
- **Library**：从本地有授权记录的music素材中选取，保留原始文件、来源及许可证据；可截取乐句、淡入淡出及补静音，不暗自变调、变速或循环。
- **Hybrid（配置初始默认）**：已有音乐＋原创补充层＋程序化音效。缺可用授权素材时明确失败，不能静默改成其他模式。

`config/music.json` 的 `audition_preference` 仍为null，表示用户尚未试听选择最终偏好。初始技术默认Hybrid来自本次明确需求，不等于用户已认可试听。选B后可把Original引擎设为Tone；三种模式与A/B/C对照并非一一等同：A/B都是Original，C是Library+程序音效，完整Hybrid另有真实音频验证。

## 本地素材库

目录：`media-library/music`、`media-library/sfx`、`media-library/evidence`；SQLite目录为`media-library/catalog.sqlite3`。每项保存名称、作者、来源URL、许可证/许可URL、商业条件、改编许可、署名、许可凭据、文件哈希、BPM、风格/情绪、能量曲线、节拍与高潮位置。无法可靠测得或不存在的值保留null/空数组，不填造高潮。

```powershell
python -m trendflow music import '本机歌曲.wav' --metadata '许可与标签.json' --evidence '下载时保存的许可凭据.txt'
python -m trendflow music search --kind music --mood curious --genre knowledge-explainer
python -m trendflow music analyze ASSET_ID
```

外部素材须有原始来源与许可URL、实际本地许可证据文件；没有商用/改编授权、缺必要署名或文件/许可凭据被篡改时不进入正式候选。目录检索不会联网批量抓取Pixabay、Mixkit或Freesound，不绕过登录、验证码及访问限制。填写作者/许可元数据不等于平台已经核实授权，人工导入者需保留真实许可证明；系统不伪造批准。

本次C使用**已经交付的AutoFA原创代码合成音乐**，其旧资产清单和生成源码/哈希作为来源证据。作者标为本项目委托Codex代码创作，不冒称人类作者、外站素材或CC0。没有第三方采样，也不宣称版权独占。该旧曲真实导入库并完成整首的实测分析。新生成音效亦有源谱面及单独目录。

## 统一时间轴与生产接入

LangGraph在voice与animation之间新增music节点。生产命令可用 `pipeline run ... --music-mode original|library|hybrid`。MusicService使用已有Codex会话输出谱面，完成音乐、SFX、真实人声混音后，再把 `narration/music-plan.json`、`music-timeline.json` 和 `src/music-timeline.js` 提供创作引擎；已准备音轨在Codex沙箱里额外设为只读。新增限制不放宽既有WSL网络/文件策略。

实际MiniMax时间戳为最高优先级，不移动或伸缩人声来追拍。`audio.mjs beats --engine js`分析实际音乐，提供估算的BPM、拍点、onset、能量和潜在高潮。奇数拍/三拍及稀疏环境音乐可能导致半拍/倍速误判；原工具的downbeat按4拍分组，不应当作7/8或3/4的准确重拍。设计BPM、检测BPM、叙事锚点与测量偏差分别保存，不能声称全部准确卡点。语义音效使用实际声轴，装饰动画可跟随估算音乐拍点。

音乐构建/分析/离线Tone/渲染沿用重资源互斥锁并串行执行；生产节点保留低内存/磁盘保护。MVP谱面上限8轨、320事件、120秒；不下载大型音频模型。源码/谱面、输入音轨、许可及声音时间轴共同影响缓存；人声或编曲改变会失效，动画修改仍复用已准备音频。

## 15秒实际试听

```powershell
python -m trendflow music audition
python -m trendflow music prefer original --comparison A
python -m trendflow music prefer original --comparison B
python -m trendflow music prefer library --comparison C
python -m trendflow music prefer hybrid
```

本次三版使用AutoFA第一完整口播段落0–12.457520833秒，真实音频不变、不加速，余下约2.54秒留作画面/音乐收束。视频内容与核心画面保持一致，各版本带音乐拍点视觉标记以便公平对照；非重新生成整条口播。每版目录audio中有独立voice、narration、music、sfx、final文件；音效在三版保持相同，减少比较变量。B的四轨Tone逐轨渲染另存stems，是单独母带的轨道参考，不宣称相加必等于最终母带。

三段都是新渲染的1080p/30FPS、450帧视频，使用原视频引擎；A曾测得AAC编码后的真峰值超标，保留原混音并降低1.4dB余量、短尾淡出，再直接封装原视觉视频流。修复及复测均保留，没有拿WAV测量冒充MP4测量。

实际文件、独立音轨、计划、来源、测量及自动化结果位于`output/TrendFlow-Music-V0.5.1/`。各自的`logs/`保留原生工具完整分析；薄低频或静音等WARN是测量线索，需结合设计与试听，不等于听感评价。仍由用户观看试听后决定风格、人声是否清晰和卡点是否自然，系统不虚构这些结论。
