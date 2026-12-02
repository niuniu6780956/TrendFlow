# V0.5.2 专业音乐与音画联合创作

用户已否决V0.5.1的A/B/C。当前默认为`library`，专业外部授权BGM为主，Motion Showreel/Tone用于补充SFX；原创BGM仅作显式`original`备用，旧原创不能通过专业素材门槛。既有成片、Skill和149项测试保留。

## 来源与许可

实际检查了[Mixkit条款](https://mixkit.co/terms/)、[Music Free License](https://mixkit.co/license/modal/musicFree/)、[Pixabay API](https://pixabay.com/api/docs/)、[Uppbeat API](https://uppbeat.io/api)及其当前许可。Mixkit不允许机器人批量下载，未找到公开音乐API；Pixabay公开API文档只描述图片/视频；Uppbeat API页为意向登记。按本次指示采用小批人工正常下载，不抓隐藏媒体URL、绕验证码或购买。

用户已指定抖音、B站、小红书个人账号。Mixkit的通用网络/社交视频许可范围据此记录，不冒称平台分别出具的版权证明。逐首保留真实曲名/作者/条目ID、许可及来源快照、用户提供的下载文件、时长与SHA256。下载目录和许可快照不等于个性化证书，报告会如实标注凭据类型。禁止独立音乐再分发、冒认权利或Content ID注册等限制保留；独立音轨仅供本机项目剪辑，不发布成单独音乐素材包。

## 本地分析与选曲

新增`production_class`、publisher、平台范围、vocal_status、实测全曲时长、onsets、downbeats、sections及`asset_usages`。`professional_eligible`必须同时具备外部来源、专业外部类别、发布者、许可和平台记录；委托代码音乐即使允许商用也不符合。旧素材不会被自动改标签为专业音乐。

Creative Director根据原文、观众、情绪与D1/D2需求产生`MusicRequirements`。Music Director只对实际已入库且有音频分析的素材生成至多Top5，不足5首保留真实数量。规则评分结合风格/情绪、BPM、实际能量形状、起音密度、潜在高潮及近30天真实使用惩罚。谱面/网页标签不冒充实际听感，声乐状态未知时不假称无歌词。

使用实际整曲拍点、起音与能量边界搜索完整片段，不默认取前15秒。每个片段保留起止、拟合依据、测量样本与不确定性；模型只能选择实际计算的候选窗口。sections是能量变化推断，不冒充人工听出的曲式。重复同一成片提交不重复惩罚。

```powershell
python -m trendflow music search --kind music --platform douyin
python -m trendflow music search --kind music --include-originals
python -m trendflow music candidates
python -m trendflow music import '歌曲.mp3' --metadata '真实许可及标签.json' --evidence '真实凭据.json'
python -m trendflow music analyze ASSET_ID
python -m trendflow music history
python -m trendflow music openings --d1-asset ID1 --d2-asset ID2 --platform douyin
```

V0.5.1的旧`music audition`不再自动重做被否决音乐。`pipeline`缺专业BGM时在新增付费配音前暂停，不为等待音乐浪费TTS。

## 音画联合开场

先取得专业音乐、分析并选片段，再导入既有MiniMax首个完整语义段0–12.4575秒，建立音乐/语音共同时间轴，最后在全新的隔离工作空间设计动画。不复制旧`src`，只复用研究事实、授权字体、实际配音和视觉质量参考。

D1重新设计黄金3秒与前15秒的科技电子冲突、构图、文字动效、机位和快剪；D2设计低频悬念、铺垫、递进与揭晓。使用精确叙事音效、转场与有依据的音乐拍点，不改变口播字词/语速。实测拍点有估计误差时报告偏差，不虚构完美卡点。

实际产物包含新MP4、独立音轨、来源和许可、统一时轴、选曲及片段排名、源码、检测/卡点报告与消耗。用户实际观看试听决定最终方向，技术检查不替代听感和全片连续运动终审。

网页候选清单、真实本地音频与已验收曲目分开计数。目标30首不是强制下载配额，不为凑数下载未试听的低质量素材。若`openings-status.json`为blocked，不能宣称视频已生成，也不能用旧原创替代。

## 本次真实交付

D1使用Deep Urban的72.818–87.818秒；D2使用Fright Night的12.585–27.585秒。两版15秒1080p/30FPS，各21项程序检查通过；165项完整回归通过。现有149项能力保留。MiniMax新增0次；音乐购买0。

D2已完成独立审片发现的问题范围修复，初审、修订前视频和修复复核均保留。实际CLI重复执行复用了已交付MP4，两个模型事件日志哈希不变，没有新启动Codex或TTS。

交付目录：`output/TrendFlow-Music-V0.5.2`。专业音乐库目前只有2首真实音频，25条网页候选不能算成30首已建成素材库。音乐、人声、音效、混音为私人制作与审听产物，不作为独立背景音乐对外发布。
