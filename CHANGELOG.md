# TrendFlow 迭代记录

以下保留原首页全文。早期 output、reports 等链接指向当时的本地交付目录，公开克隆中仅包含已跟踪文件。

# TrendFlow V0.5.5-C

新增围绕现有AgentRuntime的多岗位DAG协作：SQLite权威状态、LangGraph检查点、版本化产物、持久事件、有限并发、精确任务授权、人工确认及断点恢复。`production` 命令默认不发付费请求；Mock与真实验收分列。[协作教程](docs/collaboration.md) · [C阶段验收](docs/collaboration/acceptance.md)。本阶段不进入长期记忆、自动审片反馈循环或Web工作台。

V0.5.5-B的24个独立专业逻辑岗位继续保留，包含固定默认分配、24份专业提示词、输入输出契约、权限与能力门禁、独立任务运行和CLI。[角色系统教程](docs/role-system.md) · [B阶段验收记录](docs/role-system/acceptance.md)。`team list` 查看岗位，`agent test ROLE_ID` 仅做明确标注的离线契约检查，`agent run` 真实请求需显式授权。最新连接状态与真实协作边界见C阶段验收。

新增 [配置AI模型.bat](配置AI模型.bat) 中文配置向导（也可运行 `python -m trendflow model-setup`），复用原 CLI 添加中转站、隐藏录入凭据、发现或手动选择实际模型，为稳定业务别名逐项授权真实文本与音视频测试。[中文配置与联调教程](docs/model-setup-v055a1.md)。报告写入本机 `reports/model-gateway-v055a1/`；未配置和未授权保持明确状态，原 Codex/WSL2/MiniMax 保留，不进入 24 岗位阶段。

新增独立通用模型网关：Chat Completions、Responses、Anthropic Messages、Gemini Native 和受控 Custom Endpoint，提供供应商/模型配置、Windows 凭据库、模型发现、显式预算探测、流式解析和本地别名路由。[接入教程](docs/model-gateway.md) · [验收记录](docs/gateway-acceptance/acceptance.md) · [实际连接状态](docs/gateway-acceptance/connections.json) · [能力矩阵](docs/gateway-acceptance/capabilities.md)。外部模型初始均未配置，真实推理与媒体能力未冒充通过；原 Codex、WSL2 和 MiniMax 执行路径保留。

默认视觉升级为 **Bold Editorial Motion**：四张用户原图、风格及字号规范持久化至[creative](creative/style-guide.md)，新任务自动复制并在SDK视觉创作时作为四张实际图像输入。[D4真实15秒成片](output/TrendFlow-Bold-V0.5.4/D4-AutoFA-15s.mp4) · [四张关键构图](output/TrendFlow-Bold-V0.5.4/four-compositions.jpg) · [审片、源码及消耗报告](output/TrendFlow-Bold-V0.5.4/README.md) · [集成与边界](docs/bold-editorial-v054.md)。D4逐字节复用D3四条音轨，新增付费API/TTS/音乐合成均为0；192项回归通过，D1/D2/D3保留。

D3试验提供主题先行导演规范、Layout Guardian及前3/5秒分阶段盲审；当前默认视觉以V0.5.4规则为准。[D3真实15秒开场](output/TrendFlow-Opening-V0.5.3/D3-AutoFA-15s.mp4) · [完整交付、费用与已知问题](output/TrendFlow-Opening-V0.5.3/README.md) · [通用接口与审核边界](docs/opening-v053.md)。D1/D2保留。音乐引擎、WSL隔离及视频渲染引擎不变；本次App Server控制面路由超时，由当前Codex会话完成项目内源码并实际渲染，没有冒充App Server成功。

**当前默认：专业外部授权BGM＋补充程序音效。** 用户已否决V0.5.1 ABC；旧原创音乐仅作显式备用，不进入专业素材候选。新增平台范围门槛、整曲片段选择、实际使用历史惩罚及D1/D2新开场入口。[V0.5.2使用与授权获取说明](docs/music-v052.md)。下方V0.5.1的Hybrid初始配置仅为历史记录，不再代表当前默认。

V0.5.2真实交付：[D1科技电子](output/TrendFlow-Music-V0.5.2/D1-AutoFA-15s.mp4) / [D2电影悬念](output/TrendFlow-Music-V0.5.2/D2-AutoFA-15s.mp4)，均为新编写动画、1080p/30FPS/15秒，各21项技术检查通过；[165项完整回归结果](output/TrendFlow-Music-V0.5.2/automated-tests.txt)。使用手动取得并留存来源许可的 Deep Urban / Fright Night 中段，MiniMax新增调用0。D2已按独立审片修正开场问题范围，保留修订前版本。当前仅2首真实专业音频入库，另25条为网页候选，未冒充30首已建成音乐库。[音轨、源码、授权与实际消耗报告](output/TrendFlow-Music-V0.5.2/实际采集与制作报告.md)。最终音乐偏好与连续观看效果等待用户验收，不自动开展完整视频。

V0.5.1 新增混合音乐：Original（原生/Tone.js）/ Library / Hybrid，初始配置Hybrid、最终试听偏好待定。复用Motion Showreel音频工具，保留既有Skill和视频引擎。[三段AutoFA真实15秒试听](output/TrendFlow-Music-V0.5.1/README.md) · [音乐模式、授权导入和统一时间轴说明](docs/music-v051.md)。

本地全链路生产入口：`python -m trendflow pipeline run <已选主题> --allow-paid-voice`。LangGraph+SQLite串行连接真实新闻、证据研究、文案审核、MiniMax B韵律、Codex自主动画、受限渲染、抽帧多模态审片与至多2轮局部反馈修复。默认单片1920×1080/30FPS，保留WSL隔离、CPU INT8向量和已有视频引擎。[使用、预算、恢复、取消及审片边界](docs/production-v05.md)。

本次真实AutoFA验收：新片47.1秒、1080p/30FPS，保留3版本/2次修订，21项程序检测与134项回归测试通过，MiniMax实际3次调用/436计费字符。[播放成片](output/TrendFlow-AutoFA-V0.5/AutoFA-1080p.mp4) · [完整验收与消耗报告](output/TrendFlow-AutoFA-V0.5/acceptance-report.md)。配音自然度与全片连续运动仍需用户终审；本次使用既有真实选题，没有把它混称为V0.5另一次新采集选题验收。

低资源语义方案已接入：multilingual-e5-small通用ONNX INT8、CPU推理、2线程/批量4/256 tokens、SQLite增量缓存、任务结束释放、与受托视频渲染互斥；TF-IDF显式备用，BGE-M3仅预留接口、不下载。[配置、性能与准确率边界](docs/semantic-cpu.md)。

```powershell
# 安装CPU语义可选依赖并获取唯一指定的小模型；不安装CUDA/PyTorch/BGE-M3
./.venv/Scripts/python.exe -m pip install -e '.[semantic]'
$env:PYTHONPATH=(Get-Location).Path
./.venv/Scripts/python.exe tools/setup_e5_cpu.py
./.venv/Scripts/python.exe -m trendflow news embed
./.venv/Scripts/python.exe -m trendflow news vectors
./.venv/Scripts/python.exe -m trendflow news cluster
./.venv/Scripts/python.exe -m trendflow news embed --backend tfidf
```

默认参数见[config/semantic.json](config/semantic.json)。完整模型约129MiB，使用固定SHA256校验。重复新闻不加载模型、不重新推理；新增/有效正文变化才按批量计算。`news scan/watch --embed e5-onnx-int8`可在采集后衔接本地增量计算；资源不足时保留新闻，向量步骤明确deferred/failed，不悄悄调用其它模型。

176条真实新闻实测：首次E5全进程树峰值约495MiB、总27.4秒（纯推理24.2秒），平均CPU占整机27.6%；重复扫描100%命中、模型未加载，约0.68秒；副本单条修改仅重算1条。小样本质量未达到可靠事件合并标准，所有聚类仅为待核实主题候选。[完整数据](output/TrendFlow-Semantic-V0.4.2)。

以下是V0.4.1采集及原视频能力，保持兼容。

新增AI与科技资讯采集：8个独立配置的国内/国外公开来源，可信Python服务并发采集，SQLite保存来源、文章、版本、事件候选及运行记录。APScheduler默认每30分钟扫描，遵守每来源频率和失败退避；没有新增Web UI、自动发布或逐新闻模型调用。[来源与访问规则](docs/news-sources.md)。

```powershell
# 所有命令在项目目录执行；公开新闻采集不要求Codex登录、不需要付费API Key
./.venv/Scripts/python.exe -m trendflow news scan
./.venv/Scripts/python.exe -m trendflow news scan --source arxiv --limit 20
./.venv/Scripts/python.exe -m trendflow news list --since 2026-11-17 --category '芯片与算力' --limit 10
./.venv/Scripts/python.exe -m trendflow news sources
./.venv/Scripts/python.exe -m trendflow news detail <article-id>
./.venv/Scripts/python.exe -m trendflow news sources --disable hacker_news
./.venv/Scripts/python.exe -m trendflow news sources --enable hacker_news
# 前台定时监测，Ctrl+C停止；不是安装开机服务
./.venv/Scripts/python.exe -m trendflow news watch
# 可指定独立数据库，路径选项放在news后、业务子命令前
./.venv/Scripts/python.exe -m trendflow news --db data/news.sqlite3 list --source ithome --limit 5
```

来源配置：[config/news-sources.json](config/news-sources.json)。主数据库：[data/news.sqlite3](data/news.sqlite3)。真实采集快照与报告：[output/TrendFlow-News-V0.4.1](output/TrendFlow-News-V0.4.1)。扫描默认最近14天；`scan/list`支持`--since/--until/--category/--source/--limit`，未带时区的命令行日期按Asia/Shanghai处理，来源日期不猜时区。`scan --limit`是每来源上限，`list --limit`是总结果数。`scan --enrich-body`每来源最多补取配置的允许页面数量，不保证全文可得。

频率、超时、限流、启停等在配置中逐来源设置。`news watch --interval-seconds 2 --duration-seconds 10`只用于短时调度验证，来源next_due/退避与HTTP限流继续生效，不能用它突破访问频率。生产默认1800秒，重启根据数据库中的next_due/next_retry继续判断。定时器定义来自配置，未依赖pickle任务存储。

数据表包括`news_sources/news_articles/news_events/collection_runs/topic_candidates`，另有`article_sources/article_versions/event_links/request_limits`。SQLite WAL及仓库接口已实现；PostgreSQL和Embedding语义聚类仅预留协议，未部署。跨平台相似标题仅作为未核实关联，不是同一事实。所有外部内容标记不可信，采集进程与断网的Codex创作沙箱分离。

回归：`$env:TRENDFLOW_TEST_RENDER='1'; ./.venv/Scripts/python.exe -m pytest -q` 包含真实Chrome+FFmpeg渲染测试。新闻真实验收脚本为 `tools/acceptance_news.py`（scan/repeat/scheduler/failure），测试夹具与真实采集库严格分开。

以下是原视频系统的使用与历史记录，保持兼容。

MiniMax 国内站接入：运行 `.venv/Scripts/python.exe -m trendflow minimax-setup` 在本机安全输入 Key，并自行选择音色。保存后新任务默认采用 MiniMax，保留 ElevenLabs/Edge 显式选项和历史缓存。[配置与实测说明](docs/minimax-voice.md)。

真人感配音升级：新增Codex语义韵律规划、MiniMax官方参数编译、分段自然衔接及 `prosody.json` 音画事件。A/B/C真实试听须先确认具体预算，用户试听后确定默认方案。[实现与试听预算](docs/prosody-upgrade.md)。

V0.3.2 已真实输出39秒1080p中文知识视频与独立配音、字幕和源码；技术检测及消费见 [V0.3.2 实测报告](docs/V0.3.2-status.md)。下方 V0.3.1/V0.3 状态属于历史记录。

**最新状态（2026-12-01，重启后复测）：** WSL2 + Ubuntu 24.04 已安装，官方 Linux Codex 已经由普通浏览器登录；严格文件隔离、Skill 读取、文件创建/修改、跨进程恢复均实测通过。默认执行环境已切至 WSL。新主题 8 秒 1080p 视频及反馈后的第二版均已生成并通过技术检查，共 37 项测试通过。ElevenLabs Key 已安全保存，Sarah 真实试听成功，额度计数消耗 15。见 [最终验收记录](docs/environment-repair.md)。下方旧报告中的“沙箱阻塞、Key 缺失”属于此前历史状态；新视频与新口播合成的整链路尚未追加付费验收。

Linux 负责受限创作和命令执行，固定渲染请求由 Windows 服务调用原始渲染引擎。这样保留 Linux 的项目外读取限制与断网策略，也保留浏览器自身沙箱。没有让模型执行任意 Windows 命令。

主执行器已迁移至官方 Python SDK `openai-codex==0.169.1`，通过 App Server stdio 驱动系统 Codex 0.169.1。视频渲染引擎和五个业务方法保留。**真实文本、多轮、进程重启后的线程恢复和中断已通过；受限文件生成与自主视频验收仍被 Windows 隔离能力阻塞。**

完整现状、验证证据、用量与限制见 [V0.3.1 实测报告](docs/V0.3.1-report.md)。当前 28 项测试通过，包含真实 Chrome/FFmpeg 渲染回归；没有新主题成片。

```powershell
# 系统需已安装 Codex 并使用 ChatGPT 登录；不会再默认安装旧 MCP 版本。
./setup.ps1
./.venv/Scripts/python.exe -m trendflow doctor
# 默认 ElevenLabs；缺少 Key / Voice ID / 付费授权时明确失败，不降级。
./.venv/Scripts/python.exe -m trendflow create '量子点为什么发出不同颜色' --duration 12 --wait
# 仅在明确授权语音 API 消耗后使用（Key 通过环境变量/密钥管理器注入）：
./.venv/Scripts/python.exe -m trendflow --allow-paid-voice --voice-id <voice-id> create '量子点为什么发出不同颜色' --duration 12 --wait
# 明确选择无口播用于视觉诊断：
./.venv/Scripts/python.exe -m trendflow --voice none create '量子点为什么发出不同颜色' --duration 8 --wait
```

全局参数位于子命令前：`--executor app-server|cli|mcp`、`--voice minimax|elevenlabs|edge|none`、`--voice-id`、`--voice-model`、`--minimax-region cn|global`、`--voice-character-budget`、`--allow-paid-voice`、`--allow-cli-fallback`。CLI 与 Edge 均须显式选择，不会因失败自动降低隔离或配音质量。主 App Server 每次修改通过 `thread_resume()` 恢复原线程，不需要常驻旧 MCP 连接。

`ElevenLabsProvider` 提供 `preview(text)`、`synthesize_segment(direction)`、`regenerate_segment(direction)`、`quota()`；`VoiceDirector` 生成口语文案及情绪、语速、停顿、重音设计。生产流程先得到真实音频与字符时间戳，解码计量后才交给 Codex 排分镜。配音导演的情绪意图不等于已验证的听感。音频超出指定片长时明确失败，不自动裁切、加速或再次付费生成。

## V0.3 历史记录（以下仅供旧 MCP 兼容参考）

Python MCP SDK 驱动官方 Codex 视频创作。V0.2 基准工程保持在 `trendflow-v02/`。没有热点监控、发布或 Web UI。

## 本机验证结论（2026-12-01）

**目前不能标为自主创作验收通过。** 已实现业务接口和真实 MCP 客户端，但本机 Windows 沙箱阻止了受限创作会话的启动。

| 项目 | 实测结果 |
| --- | --- |
| 系统 Codex | 0.169.1；已移除 `mcp-server` |
| 项目隔离官方兼容版 | 0.153.0；官方 GitHub release，不替换全局安装 |
| 认证 | `codex login status`：Logged in using ChatGPT；服务不读取或复制 auth.json、keyring 或 token |
| MCP 握手、工具发现 | 通过；`logs/mcp-doctor/logs/tools.json` 有真实 schema |
| Skill | 自动检测 `~/.codex/skills/motion-showreel`，复制制作规范、风格库和工具到每个任务 |
| elevated 限制读取沙箱 | 初始化失败：`helper_sandbox_lock_failed` / `SetNamedSecurityInfoW ... failed: 5` |
| unelevated 同一限制策略 | 官方拒绝：cannot enforce split filesystem read restrictions；未降低隔离 |
| 纯文本 MCP 会话探针 | 90 秒超时，未完成多轮验证；`logs/conversation-probe/report.json` |
| 取消任务 | 实际终止创建中的官方 Codex 工作进程树，状态 cancelled |
| 通用渲染器 | 独立测试夹具真实运行 Chrome + FFmpeg，确定性、编码、音轨、全片解码和规格检查通过 |
| 自主新视频、反馈修改 | 未通过；没有以已有基准或测试夹具冒充新成片 |

单元及真实渲染测试：16 项通过。测试夹具是测试代码，不是生产创作模板。

## 安装和运行

需要 Python 3.11+、Node、Playwright、Chrome、已安装的 motion-showreel Skill。当前机器使用已有 `.venv` 和 Codex bundled Node runtime。其他机器可通过 `Settings(runtime_roots=[...])` 授权特定渲染运行时的只读目录。`requirements/runtime.json` 记录实际路径。

```powershell
./setup.ps1
./.venv/Scripts/python.exe -m trendflow doctor
./.venv/Scripts/python.exe -m trendflow create '一束光如何穿过三棱镜' --duration 12 --wait
./.venv/Scripts/python.exe -m trendflow status <task-id>
./.venv/Scripts/python.exe -m trendflow revise <task-id> '把结尾光谱扩散放慢，强调连续运动'
./.venv/Scripts/python.exe -m trendflow wait <task-id>
./.venv/Scripts/python.exe -m trendflow artifacts <task-id>
./.venv/Scripts/python.exe -m trendflow cancel <task-id>
```

CLI 参数 `--codex`、`--model`、`--timeout`、`--allow-cli-fallback` 放在子命令前。默认每个创作回合最多 1800 秒。握手最长 45 秒。MCP 不能连接时，只有显式 `--allow-cli-fallback` 才尝试 CLI；模型或渲染失败不会自动换执行器重跑。CLI 同样受权限策略限制，无法修复 Windows 沙箱故障。Claude Code 和模型 API 适配器仅保留接口，调用会明确抛出 NotImplementedError。

```python
from trendflow import VideoService

service = VideoService()
task_id = service.create_video("一束光如何穿过三棱镜", duration=12)
state = service.get_task_status(task_id)
files = service.get_artifacts(task_id)
# 完成后：
# service.revise_video(task_id, "延长结尾的光谱展开")
# service.cancel_task(task_id)
```

这些是 TrendFlow 的 Python 业务方法；官方服务器仅提供发现到的 `codex` / `codex-reply`。不假设原生存在 create_video 等工具。

## 工作空间、真实状态与会话

每条任务：`workspaces/<uuid>/`，包含 requirements、narration、storyboard、src、assets、audio、out、qa、logs、Skill 快照和参考视频。`task.json` 保存状态、会话、回合数、错误和检查结果。`settings.json` 不包含凭据；配置包含本地路径。

状态由工作进程和实际产物检查产生：queued → running → validating → succeeded；错误为 failed、timed_out、interrupted、cancelled。不提供编造的百分比。`logs/events.jsonl` 记录官方 `codex/event` 扩展事件和结果；SDK 标准 schema 不识别的扩展事件在流适配层原样观察，不修改第三方 SDK。`logs/mcp-stderr.log`、`logs/worker.log` 保存原始错误。

**会话限制**：0.153.0 的 `codex-reply` 仅查找当前服务器进程内的线程，不从磁盘恢复。成功后工作进程保持 MCP 连接 300 秒，修改请求会使用原 session 的 `codex-reply`。超时退出或主机重启后，重新创建 Codex 线程，读取原工作空间需求、源码与审片记录，记录 `previous_sessions`；这是上下文重建，不声称原生会话恢复。可通过 `Settings(session_idle_timeout=...)` 调整。生产长驻服务可延长此值。

独立进程和 MCP SDK 管理子进程退出，Windows 取消使用 `taskkill /PID ... /T /F`。取消、超时及失败均保留已有产物和日志。每个任务只接受一个正在执行的操作。

## 制作约束

只输入主题即可自动构建创作指令。用户在本项目需求中明确授权自主决策、直接渲染，故记录免预览确认；仍执行 Skill 技术验收。默认 1080p / 30fps / 12 秒，可设 1–1200 秒。无用户口播原稿时不调用 TTS，使用模型设计的本地原创合成配乐及音效，保留解说/无口播说明。没有外部付费服务调用路径。

基准 MP4 和字体许可证复制到任务目录。模型负责新分镜、视觉构图、动画代码与声音；通用 `render.mjs` 只读取页面契约 `render(t)`，不包含题材、镜头或文字模板。浏览器使用虚拟 HTTPS origin + Playwright 内存响应加载允许的本地素材，不需要开放服务器端口，拒绝外部请求。Chrome 自身 sandbox 开启。基础技术检查由服务独立解码验证；主观视觉质量仍需实际审片，不能由 metadata 宣称等同基准。

## 权限和当前阻碍

每个创作调用都显式传入权限配置，不能只给服务器启动参数（官方创建工具会另外构造会话配置）。默认 `:root=deny`、`:minimal=read`、当前任务可写，只有明确列出的 Python/Node/Chrome 运行时目录只读。控制元数据、日志、Skill、基准和可信渲染器只读，防止创作代码改写进度。模型命令网络关闭，审批 never，失败不得升级权限。继承配置中 MCP/插件逐一禁用，web search 关闭。宿主 Codex 自己处理登录和必要的模型请求。

本机 elevated 沙箱的既有 `.codex/.sandbox-bin` ACL 阻止官方 helper 初始化；服务不自动修改用户全局安全 ACL。需要在宿主环境修复官方 Windows 沙箱，或配置具备同等隔离能力的执行环境。修复后必须重跑真实创作和反馈修改，验证文件生成、1080p 渲染、会话连续性与实际画面，才能更新上表为通过。

参考：[官方 MCP Server 移除说明](https://learn.chatgpt.com/docs/mcp-server)、[0.153.0 官方源码](https://github.com/openai/codex/tree/rust-v0.153.0/codex-rs/mcp-server)、[Windows helper 错误的上游报告](https://github.com/openai/codex/issues/45153)。

## 测试

```powershell
./.venv/Scripts/python.exe -m pip install pytest
./.venv/Scripts/python.exe -m pytest -q
$env:TRENDFLOW_TEST_RENDER='1'
./.venv/Scripts/python.exe -m pytest -q
# 明确使用当前 ChatGPT 登录的真实文本探针，不绕过文件沙箱：
$env:PYTHONPATH=(Get-Location).Path
./.venv/Scripts/python.exe tests/live_mcp_probe.py
```

最后一个探针只为纯文本会话禁用自动 AGENTS 文档加载，文件/命令隔离仍保留；它不替代真实创作验收，也不会在生产创作中启用此设置。

## 本地自主选题 MVP（V0.4.2）

保留现有 CPU INT8 向量与视频系统。现在支持 `news select-topic` 完成保守事件关联、真实候选排序、Codex 深度分析、Top 3 / 最佳题及视频策划书；`news rank`、`news heat`、`news memory` 查看本地评分、快照与选题历史。使用方式、数据表、校准边界、安全策略和日志说明见 [选题 MVP 文档](docs/editorial-mvp.md)。本阶段未新增 Web UI、服务器或发布功能。

## 纪录片实战 001（V0.6 Web 暂停）

2026-12-02 按用户指示暂停 Web 工作台开发，先制作巴菲特人物纪录片的研究、完整文案及40秒开场。大型文件存放于 `D:/TrendFlow-Productions/Buffett-001`，仓库索引为 `output/TrendFlow-Documentary-001/current.json`。七幕/70镜头为导演计划，不代表已生成十分钟成片；开场经用户验收后才继续其余章节。

本次为独立作品制作脚本：`tools/buffett_research.py`、`buffett_plan.py` 保存文稿与规划；`buffett_opening_prepare.py` 复用已授权缓存音频准备剪辑素材；`buffett_opening_author.py` 保存原创动画源码；`buffett_render.py` 调用原验证渲染器，`buffett_opening_qa.py` 检查实际MP4。不会因运行这些脚本自动新增TTS调用。重建需保留D盘原始素材、配音缓存和现有运行环境；开场渲染仍要求布局和独立审片结果通过。

人物视频使用原始历史画面并记录年代、来源、原片入出点与SHA256；未取得再利用许可的CNBC材料只列候选。配音使用现有MiniMax安全凭据服务，新增调用须另有预算授权。原创图形与真实影像共用离线受限页面；原WSL隔离及可信Chrome/FFmpeg桥接不变。
