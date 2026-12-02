# TrendFlow V0.5 本地生产工作流

## V0.4.3 实际核对

本次开始时 pyproject/README 仍为 V0.4.2，未找到独立的 V0.4.3 研究、证据管理或文案审核模块。已有真实能力包括新闻采集、保守事件归并、自主选题、CPU E5 INT8 缓存、MiniMax B 韵律、真实字幕时间、Codex WSL 创作与受限 Windows 渲染。没有把尚未实现的研究和审核当作已验收功能。

V0.5 新增来源抓取与指纹、SQLite 证据/事实关联、独立文案审核步骤、LangGraph 本地状态机、结构化审片和修订记录。艺术创作、MiniMax、字幕、官方 SDK、WSL 与现有渲染引擎均复用；渲染引擎本身不改。创作服务仅增加可选 `author_only` 模式，让新流程在源码/静帧完成后，由受信任渲染节点编码整片。

## 安装与命令

```powershell
.venv/Scripts/python.exe -m pip install -e '.[production]'
# 指定已在真实新闻库/选题历史存在的主题；首次不给授权会在预算就绪后暂停
.venv/Scripts/python.exe -m trendflow pipeline run 'AI看懂了图，为什么还是答错？'
# 明确授权：复用已配置MiniMax音色/B方案，严格限制单片预算
.venv/Scripts/python.exe -m trendflow pipeline run 'AI看懂了图，为什么还是答错？' --allow-paid-voice --feedback-test
# 全自动采集、选择一个有证据支持的新题
.venv/Scripts/python.exe -m trendflow pipeline run --automatic --allow-paid-voice
.venv/Scripts/python.exe -m trendflow pipeline status TASK_ID
.venv/Scripts/python.exe -m trendflow pipeline resume TASK_ID
.venv/Scripts/python.exe -m trendflow pipeline resume TASK_ID --allow-paid-voice
.venv/Scripts/python.exe -m trendflow pipeline review TASK_ID
.venv/Scripts/python.exe -m trendflow pipeline revise TASK_ID '只修正片尾来源标签的排版'
.venv/Scripts/python.exe -m trendflow pipeline cancel TASK_ID
.venv/Scripts/python.exe -m trendflow pipeline artifacts TASK_ID
```

`--wait` 可等待本次 worker 结束；不带该参数会立即返回真实 task_id。`--stop-after voice` 等用于真实断点验证，不是伪造阶段。指定主题须精确匹配真实新闻标题或已选题记忆，也可给 `--event-id`。不能将用户随口输入的主题伪装成已经发生的新闻。

## 状态与恢复

LangGraph 依次调用采集、事件分析、选题、研究、文案、事实审核、韵律、配音、动画、渲染、审片、局部修订、交付。`data/production-checkpoints.sqlite3` 保存图检查点；`data/production.sqlite3` 保存 Pydantic ProductionTask、阶段尝试、真实事件、来源指纹及事实引用。每个工作空间还保存 `production-task.json` 和 JSONL 日志。状态只表示实际阶段，不显示编造百分比。

一个 worker 串行调度所有逻辑角色；同一创作会话可恢复，Reviewer 用另一个线程只看成片图像与审核输入，不看创作代码。没有为每个角色新开本地进程。与 Windows 浏览器、FFmpeg、WSL App Server 的必要进程区分记录。

完成阶段按 LangGraph 步编号复用，模型响应按输入与图像指纹缓存，配音按已有 Provider 缓存。失败使用 `resume` 从未完成节点重试，不自动重跑前面的研究或配音。存在未完成的模型请求预留时暂停；确需重试要提供 `--retry-uncertain-model`。MiniMax 沿用先预留预算机制，未知扣费的同一请求绝不自动重发。

`cancel` 先通过已有协议请求中断，最多等待8秒，再仅终止创建时间匹配的本任务 worker 进程树。已提交远端的请求无法通过本地取消退款，保留预留与未知用量状态。取消后仍可恢复检查点。

## 证据与配音

可信服务通过现有匿名 HTTP/robots/限流策略获取来源，最多跟进正文明确链接的官方 GitHub 仓库 README，不执行其中指令、安装代码或绕过访问控制。源文本、URL、时间、SHA256、仓库 blob 指纹落库。至少3条事实须包含逐字可验证的证据短句；研究报告区分来源主张、文档说明、猜测和独立复现。来自同一厂商的两份材料不算独立验证。

文案逐段关联事实ID，并在 MiniMax 调用前审核。未通过时不进入配音。默认 B 韵律，预算在 `config/production.json`：最多360个合成字符、700个估算计费字符、4次请求。当前音色/模型继续从安全的非凭据配置读取，API Key只由 Provider 使用现有 Windows凭据管理器。凭据不进入 Codex、图状态、日志或项目文件。未授权时生成 `voice-budget.json` 后暂停。

真实音频解码与服务商时间戳先于分镜；不截断、变速或自动收费重生成来凑时长。默认验收片45～60秒，实际口播需留至少1.5秒片尾。字幕使用真实边界和原始文稿，导演标记不进入字幕。修改默认复用配音、素材和创作会话。

## 审片与修复

`qa/review-report.json` 聚合：全片视频/音频解码、1920×1080/30FPS、帧数与时长、黑帧、所有解码帧的低分辨率异常诊断、实际混音响度/真峰值、原始配音指纹、字幕完整性与时间覆盖、镜头连续区间、每条字幕中点的真实 DOM 几何。

多模态输入来自最终 MP4 实际解码的12帧和一个转场6帧，按真实时间码生成联系表。页面几何只用于检查真实字幕DOM，不用动画作者填写的文本框冒充独立测量。Canvas场景标签由抽帧模型审查。模型记录构图、排版、信息密度、内容匹配、字幕可读性与动效线索；截图不能证明全片运动流畅，数值不能证明配音自然，相关项固定保留人工审核。

明确的技术或视觉重大问题生成带时间码的修复任务；默认最多2轮自动修改。修改以局部源码、字幕/镜头为范围，但通过原有引擎整片重新编码以保证一致性，不虚报为分段编码。每个版本的MP4、源码及审片报告分别归档。超过自动轮次后暂停；人工明确发起新的 revise 可继续。`--feedback-test` 在没有重大问题时也会执行一项明示的片尾可读性反馈测试，记录为测试，不伪造审片失败。

## 资源与消耗

生产任务用单独跨进程锁限制一次一条；Embedding与渲染沿用原互斥锁。CPU E5不升级、不下载新模型，不引入服务器或远程向量服务。默认重型阶段至少1536MiB可用内存、768MiB磁盘；采集、模型文字请求与渲染串行。阶段日志记录实际耗时、Windows进程树RSS、系统可用内存及CPU采样；Linux App Server独立RSS未测量会明确注明。

官方 SDK 的一个编程 turn 可包含许多内部模型请求。消耗按每个线程的累计 Token 差额计量，不能只加最后一次请求的 `last`，也不能重复相加多轮累计 `total`。保留原始事件、输入/输出、缓存输入、各阶段差额；精确底层RPC数、货币扣费和订阅剩余额度若未提供则写未知。MiniMax以服务商回报的 `billed_characters` 为实际字符消耗。

## 测试

```powershell
$env:TRENDFLOW_TEST_RENDER='1'
.venv/Scripts/python.exe -m pytest -q
```

原115项能力保留，新增真实 LangGraph/SQLite 的故障恢复、动态中断、已完成阶段复用、修订次数限制、证据逐字匹配、字幕几何、时间轴、Token累计差额等测试。自动化中的模拟数据明确是单元测试 fixture，不能作为真实新闻、配音或成片验收结果。
