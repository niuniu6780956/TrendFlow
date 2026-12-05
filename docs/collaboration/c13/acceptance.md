# C.13：10秒视频质量优化

基线master `0c294ba`，2026-12-05（Asia/Shanghai）。独立质量项目，不是完整24岗生产流程。**V2、V3均已实际生成；V3通过原正常有口播宿主程序QA，Gemini完整视频最终复审为pass并保留2项minor。正式动画构建报告有效，正式合成及技术测试岗位交付仍未完成；不等于最终发布合格。**

## 本地交付

以下路径均相对仓库根目录，MP4、音频、关键帧和原始日志未上传公开仓库。

| 版本 | 实际MP4路径 | 来源与状态 |
|---|---|---|
| V1 | `reports/collaboration/c12/host-preview/out/final.mp4` | 原C.12文件原封保留 |
| V2 | `reports/collaboration/c13/v2_host-candidate/out/final.mp4` | 第一轮Codex失败后，宿主依据用户要求及真实GPT方案实施的明确标记改版；Gemini复审revise |
| V3 | `reports/collaboration/c13/v3_host-candidate/out/final.mp4` | 第二轮实际Codex正式动画源码，字节不变交给宿主渲染；Gemini复审pass、2项minor |

V2/V3均为10.000秒、1920×1080、30FPS、300帧，H.264/AAC，完整解码。V2 SHA256 `3f4a469689993aa2e4a4f3d3ff40757e6ad91b00380bdbdd3916b01477e17600`；V3 SHA256 `6b2e6d2c33db072c8eacb6ce0a6367f31b1676224e13d360c076801f97539f4a`。

联系表：`reports/collaboration/c13/v2_host-candidate/qa/c13-v2/contact-1.jpg`及`contact-2.jpg`；V3对应`v3_host-candidate/qa/c13-v3/`。同时间点V1/最终候选对比：`reports/collaboration/c13/v3-comparison/v1-candidate-comparison.jpg`；4.1、4.35、4.65、4.9秒实际转场对比：同目录`transition-comparison.jpg`。全部来自真实MP4解码，不用页面静帧冒充成片。

完整可运行源码在各候选的`src/`，本地`assets/`含已登记字体及固定光照纹理；公开源码副本见[source/v2](source/v2/)、[source/v3](source/v3/)。[原始/公开源码哈希](source-manifest.json)，公开副本仅规范为LF换行，实际原文件未覆盖。现有`tools/render.mjs`及可信RenderBridge保持不变；实际回执与溯源见[v2](v2-authorship.json)、[v3](v3-authorship.json)。

## 实际画面改进

| 项目 | V1／V2的问题 | V3实际结果及证据 |
|---|---|---|
| 开场 | V1平涂线框、图文相交；V2有层次但人名退场早 | 暖纸纹、柔和光影、折角纸页与双行大字分区；人名保持至约2.9秒覆盖真实语音 |
| 信息锚点 | V2正文出现晚于原声，年份位移被感知为硬跳 | 年份约3秒出现，完整“翻译了一篇论文”约4.1秒随原声出现；原字幕边界未动 |
| 4—5秒转场 | V1叠印，V2纸上线条脱出 | 同一纸页持续存在，所有内部标记裁剪在相同轮廓内，不再出现浮动的多余单独“翻译” |
| 后半段 | V1长时间固定卡片；V2缓动与节拍仍弱 | 纸页收拢为横条、向左展开、文字重心及相机连续调整；最终复审认为连贯性改善，但5.6—7.8秒缓动和7.8—10秒卡点仍有minor改进空间 |

这不是仅换颜色或字号：V3实际新增共享几何状态、轮廓裁剪、对象连续变形与相机位移。音乐仍为原合法Deep Urban，分析实际48000Hz波形50ms RMS，复用同源节拍估计并明确估计误差，不伪称毫秒级人耳校拍。[音乐测量](music-analysis.json)。原5.5844167秒MiniMax旁白、完整混音、供应商字幕、正文及事实限定全部锁定，没有变速、裁切、新TTS或新增事实。

## 三技术岗与真实许可

| 单元 | 实际执行 | 结果 |
|---|---|---|
| GPT视觉及节奏方案 | 1次，原gpt-5.6-sol/Chat | 按原分镜契约登记策划；不把未上传的视频称作已看过 |
| V2动画开发 | 原gpt-6.1-sol/App Server，1回合，51.984秒 | 服务端execution失败，willRetry=false，无新源码或成功报告；不重试 |
| V2合成／QA | 0回合 | 缺少正式动画报告，跳过；V2宿主改版来源明确 |
| V2完整视频审核 | Gemini Native，1次，输入V1/V2两个完整带声MP4 | revise，明确人名提前退场、线条外溢、正文滞后等具体区间；触发唯一第二轮 |
| V3动画开发 | 原gpt-6.1-sol，1回合，285.016秒 | completed；源码及正式animation-build-report.json登记；300帧共享状态与Node检查通过，三份先前失败检查保留 |
| V3合成 | 1回合；实际可信stills成功 | 服务端随后公告willRetry=true，宿主停止现有进程；interrupted，未补发任务，无正式合成报告 |
| V3技术测试 | 1回合，123.344秒 | 服务端公告willRetry=true后自动守卫立即请求interrupt，实际turn状态interrupted；未取得正式QA报告，不伪称成功 |
| V3完整视频复审 | Gemini Native，1次，输入V2/V3两个完整带声MP4 | **pass，仍有2项minor**；完整原始意见保留 |

正式报告：[V3动画构建](formal/v3_animation_engineer/animation-build-report.json)、[V2真实审片](formal/v2_review/audiovisual-review.json)、[V3真实最终复审](formal/v3_review/audiovisual-review.json)。原Schema、来源及专业标准未放宽。[逐项模型/供应商/协议/预算/用量/错误](real-results.json)、[正式登记与原始/公开报告哈希](formal-manifest.json)。Claude四个失效岗位均跳过，0调用，绑定未改，不伪造其产物。

技术任务单独1200秒，未修改全局配置或角色1800秒上限。沙箱仅源码、静态与Node检查；Chrome/FFmpeg渲染交给既有可信桥；保留Root deny、文件只读范围和工具禁网。没有重跑L1—L5、排查Claude、防火墙或WSL迁移。

**重试边界**：宿主未自动补发失败逻辑任务。官方App Server曾公告willRetry=true，不能据此保证底层HTTP请求绝对只发生一次或断言隐藏重试数为零；实际次数unknown。合成回合在观察到公告后停止；后续新增守卫让QA回合在公告时立即interrupt。没有复用其许可发起新回合。服务端execution错误的精确根因unknown，不将旧沙箱Chrome错误武断认定为唯一原因。

## 严格技术验收与保留的失败

V2、V3均实际运行原`production.reviewer.technical_review`，**未使用6秒恢复profile**。[V2](v2-measurements.json)、[V3](v3-measurements.json)。完整300帧解码、10秒1080p30、音轨、字幕完整/顺序/边界/DOM安全区、页面运行、旁白锁定及解码混音一致性全通过；响度-15.12 LUFS、真峰值-1.42dBTP；无黑帧或>=2秒异常静止段。测量不是审美合格证明。

首个V2静帧有局部代码错误，修正后严格往返截图仍发现动态SVG渐变的历史相关像素差；失败回执和差分保留。本地改成固定光照纹理PNG与显式清空重绘Canvas后，原渲染器的逐字节截图相等检查通过，没有改容差或引擎。首次final请求在编码前被确定性检查拒绝，0编码帧；修正后才编码实际V2，非重复收费模型请求。V2首次普通QA缺少真实shots.md，补齐宿主说明后离线复验，未重渲视频。

逐帧Chrome正文范围检查覆盖300帧，真实字幕另由正常QA验证。V3存在120处Noto字体保守Range框相交，原警告未删除；进一步在实际MP4全300帧解码中对这些日期红字／正文绿字检查真实字形边界，120处均无字形交叠，其余类型不自动豁免。[V3字形细化证据](v3-actual-glyph-separation.json)。此限定方法不替代整个视频的人眼/Gemini专业审查。V3绘图与Node测试使用同一geometry state，实际浏览器像素往返亦通过；逻辑测试不是浏览器布局测试的替代。

## 用量、回归及后续

实际7个新增逻辑单元／上限9，包括4个Codex回合；未用V2合成/QA额度挪作重试。两次Gemini请求各含两个完整MP4（共4个媒体附件，未抽帧替代）。新增TTS为0。已回报输入1,189,551 Token、输出19,132、缓存输入子集1,000,013；失败及中断后的最终量unknown，数字是已观测量而非完整账单。所有金额unknown，4096是Codex建议输出预算而非硬Token上限。[用量](usage.json)

相关回归与提交前安全扫描见[测试记录](tests.json)。原V1及17份冻结输入、原20秒23份历史产物哈希全部不变：[保留性](preservation.json)。模型、认证、安全策略、原正式文稿和历史失败均保留。

下一步由用户实际观看V3决定画风是否满意。可选改进仅为Gemini保留的两项minor卡点建议；本轮唯一修改与复审已执行，不再增加真实请求或第三轮修订。正式合成／QA执行器错误与完整24岗验收仍未解决，发布门禁未自动解除。视频未公开，C阶段未宣告完成，未进入D。
