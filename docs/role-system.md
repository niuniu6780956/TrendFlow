# TrendFlow V0.5.5-B：24 个独立专业岗位

本阶段提供岗位注册、专业提示词、输入输出契约、受控上下文、权限、单岗位执行与验收。
没有增加团队调度、完整 LangGraph 多 Agent 协作、长期记忆、自动反馈循环、Web 工作台或十分钟成片。
现有生产工作流继续按原入口运行；新岗位通过 `team` / `agent` CLI 独立调用。

## 结构

```text
trendflow/agents/
  base.py                 AgentDefinition / AgentTask / AgentResult
  registry.py             注册、契约与绑定校验
  runtime.py              单岗位前置检查、授权、调用与交付
  context_builder.py      最小上下文、实际媒体、创作规范
  permissions.py          岗位工具与文件权限边界
  validation.py           Schema、证据、时间轴及专业规则
  tools.py                可信宿主检索与素材目录查询
  technical.py            暂存既有 Motion Showreel 技能
  cli.py                  team / agent 命令
  fixtures.py             明确标注的离线契约样本
  prompts/                24 份独立岗位提示词
  contracts/              24 份默认输入输出契约快照
config/agents.yaml        实际使用的岗位定义与绑定
```

每个提示词有 12 个规定章节，工作方法按岗位独立编写。注册表中 Schema 为运行时权威定义；
contracts 文件是初始版本的导出快照。`tools/build_agent_catalog.py` 用于初始化，不在启动时运行；
默认拒绝覆盖已有配置，`--force` 会重建默认配置，**不要用它覆盖自己的岗位绑定**。

## 默认分配与交付物

2026-12-03当前静态绑定如下。C.2拟将content_reviewer拆分为独立claude_content_reviewer，
但目标Sonnet 5.5路由最近503、未取得合格JSON，目前阻塞，未改变两岗或其他22岗。
完整当前Model ID/协议及阻塞证据见[当前模型岗位矩阵](collaboration/c2/model-role-matrix.md)。

| 角色 ID | 岗位 | 默认家族 / 本地别名 | 主要交付物 |
|---|---|---|---|
| chief_director | 总导演 | Claude / claude_director | director-brief.json |
| news_scout | 热点侦察员 | Gemini / gemini_writer | hotspot-candidates.json |
| topic_planner | 选题策划师 | GPT / gpt_planner | topic-proposal.json |
| researcher | 深度研究员 | Gemini / gemini_writer | research-report.json、evidence.json |
| fact_checker | 事实核验员 | Claude / claude_sonnet_55 | fact-check-report.json |
| story_planner | 故事策划师 | Claude / claude_director | story-structure.json |
| hook_director | 开场导演 | GPT / gpt_planner | hook-options.json、hook-plan.json |
| head_writer | 主编剧 | Gemini / gemini_writer | script.json、narration.md |
| copy_editor | 文案编辑 | Claude / claude_director | edited-script.json、script-revision.json |
| art_director | 艺术总监 | Claude / claude_director | art-direction.json |
| storyboard_director | 分镜导演 | GPT / gpt_planner | storyboard.json |
| motion_designer | 动画设计师 | Claude / claude_director | motion-design.json |
| asset_researcher | 素材研究员 | Gemini / gemini_writer | asset-manifest.json、asset-license-report.json |
| music_director | 音乐导演 | Gemini / gemini_media | music-direction.json、music-selection.json |
| voice_director | 配音导演 | Claude / claude_director | voice-direction.json、prosody.json |
| editing_director | 剪辑导演 | Gemini / gemini_writer | editing-plan.json、master-timeline.json |
| sound_designer | 声音设计师 | GPT / gpt_planner | sound-design.json |
| animation_engineer | 动画开发工程师 | Codex / existing_codex | 源码、animation-build-report.json |
| composition_engineer | 视频合成工程师 | Codex / existing_codex | 实际媒体、render-report.json |
| qa_engineer | 技术测试工程师 | Codex / existing_codex | 检测证据、technical-review.json |
| visual_reviewer | 视觉审核员 | Claude / claude_director | visual-review.json |
| audiovisual_reviewer | 音画审核员 | Gemini / gemini_media | audiovisual-review.json |
| content_reviewer | 内容审核员 | Claude / claude_sonnet_55（独立拆分待路由解除阻塞） | content-review.json |
| audience_reviewer | 观众体验审核员 | GPT / gpt_planner | audience-review.json |

当前计数：Claude 9、Gemini 7、GPT 5、Codex 3。MiniMax 保持独立配音服务。
模型别名解析自当前 `config/models.yaml`，没有把品牌名称当作 API Model ID。
`existing_codex` 是现有执行器的运行时绑定，不创建虚假的 HTTP 模型配置或 Codex Model ID。
当前实际绑定、状态及真实测试结果见 `reports/role-system/report.md`。

## CLI

```powershell
./.venv/Scripts/python.exe -m trendflow team list
./.venv/Scripts/python.exe -m trendflow team inspect hook_director
./.venv/Scripts/python.exe -m trendflow team doctor
# 只改一个岗位的模型别名；目标必须已经在网关中配置。
./.venv/Scripts/python.exe -m trendflow team assign hook_director gpt_planner
# 此命令只做离线契约验收，绝不自动调用真实模型。
./.venv/Scripts/python.exe -m trendflow agent test chief_director
```

`team doctor` 仅检查本地定义、凭据是否可用和已有能力记录，不收费探测。
缺模型别名时仍保留岗位并显示 unconfigured。普通岗位不能通过 assign 获取 Codex 执行绑定。
模型分配可由用户独立调整；修改别名不会改变底层供应商协议或开启自动备用切换。

## 输入任务与独立执行

`agent run ROLE_ID --input FILE` 接受以下两种 JSON：

1. 完整 `AgentTask`：包含角色、目标、输入产物、权限、预算等；路径相对于 `--workspace`。
2. 以 artifact_type 为键的内联材料对象：例如 brief、facts、evidence；由 CLI 构建任务。

完整任务示意：

```json
{
  "role_id": "hook_director",
  "objective": "生成三个实质不同的15至20秒人物纪录片开场，前3秒明确主题。",
  "input_artifacts": [
    {"artifact_type": "brief", "path": "brief.json"},
    {"artifact_type": "facts", "path": "facts.json"},
    {"artifact_type": "evidence", "path": "evidence.json"}
  ],
  "allowed_tools": [],
  "required_capabilities": [],
  "max_output_tokens": 1536,
  "timeout": 180,
  "revision_number": 0
}
```

省略 task_id 时由 Pydantic 生成随机 ID，production_id 默认 standalone。每份输入必须指定 path 或 data 之一。
路径不能为绝对路径、不能越界、不能经符号链接读取工作区之外的文件；可用 sha256 固定输入内容。
task 的额外 output_schema 只会追加校验，不会替换或放宽岗位 Schema。

准备材料到一个独立工作目录后执行，例如：

```powershell
# 此步骤仅复制所需的公开资料夹具，不包含 oracle.json。
$job = 'workspaces/role-demo-hook'
New-Item -ItemType Directory -Force -Path $job | Out-Null
Copy-Item examples/agents/ada-opening/brief.json,examples/agents/ada-opening/facts.json,examples/agents/ada-opening/evidence.json -Destination $job
# 下面的 --allow-paid 明确授权本岗位最多一次模型请求；先核对模型价格与预算。
./.venv/Scripts/python.exe -m trendflow agent run hook_director --input examples/agents/ada-opening/hook_director-task.json --workspace $job --allow-paid
```

每次调用打印实际计划，再进入前置检查。没有 `--allow-paid` 时 API 岗位不发请求；
媒体还需 `--allow-media`，受控网络检索另需 `--allow-network`。
同一任务工作区中已有尝试收据时拒绝再次请求；重试应创建明确的新 task_id/修订任务，保留旧记录。
没有自动重试、自动换模型或静默切换供应商。

## 最小上下文与独立审核

岗位只读取其 allowed_artifact_types 与 input_schema 中的材料，不接收整个项目源码或全部历史。
超过上下文预算时明确失败，不默默截断证据。context_budget 采用本地 UTF-8 字节保守上界，
不是供应商实际输入 Token 的测量值；上游附加内容及媒体 Token 仍需看真实用量。

审核角色使用独立的 API 请求上下文，只接收作品、事实与原始证据。
creator_self_review、self_review、creator_rationale 等材料被拒绝。
事实报告中的来源与引文必须真实存在于输入；未知不得升级成已验证。
开场必须三种不同机制、主题前3秒出现；分镜和主时间轴需检查连续性与目标时长；
script.json 的逐段文本和 narration.md 必须逐字一致；Prosody 复用原 `ProsodyPlanner.parse` 本地校验。

艺术总监与视觉审核实际提交四张用户参考图片；视觉审核还需要实际待审画面。
模型图片能力未验证或没有媒体授权时明确阻断，不以文件名代替看图。
角色按需读取 creative/style-guide.md，保留 Bold Editorial Motion 的大字、少文字、强对比、主体和连续动效。

## 宿主检索与素材工具

普通岗位无 Shell。模型返回 tool call 时不自动执行，结果明确报告 MODEL_TOOL_CALL_NOT_EXECUTED。
可由任务预先声明 `tool_requests`，同时在 task.allowed_tools 与 role.allowed_tools 中允许：

- news_lookup：只读现有新闻数据库、事件及来源，最多10条。
- controlled_search：在现有新闻索引进行受控查询，返回带来源的 evidence；不冒充全网实时搜索。
- source_fetch：按真实 article_id 复用既有可信宿主抓取器；执行来源、公网和 robots 策略，按文章隔离缓存。
- asset_lookup / music_lookup：只读现有素材及音乐目录，保留许可、哈希与已记录分析；缺测量值不补造。

多个来源按稳定 ID 合并，来源冲突会被拒绝。网络抓取需要显式 allow-network。
允许在可信宿主中注册额外受控检索回调；配置文件和模型输出不能注入任意 Python 或 Shell。
本阶段不增加第三方搜索账号、自动媒体下载或素材授权购买。

## 模型状态与媒体门禁

| 状态 | 含义 |
|---|---|
| ready | 本地检查通过，可以在明确授权后尝试，不代表专业任务已通过 |
| unconfigured | 缺少绑定、供应商或有效凭据 |
| unavailable | 最近连接有上游/网络/认证等故障，返回 MODEL_UNAVAILABLE |
| capability_missing | 必要能力未验证或明确不支持 |
| awaiting_authorization | 缺付费、媒体、网络或 Codex 环境授权 |
| failed | 输入、权限、输出、技术检测或预算校验失败 |

另有 completed、disabled、cancelled 等执行结果。
Claude 7 岗位完整保留，维修期间不调用、不删除、不更换为其他模型；恢复后通过网关健康/能力检查即可重新使用。
音乐导演和音画审核员要求当前路由具备完整视频、音画联合和视频时间戳的验收记录。两岗都接收实际可解码、含音轨的完整视频，音乐导演另需候选曲目的测量与许可资料。剪辑导演继续根据已测时间轴和素材清单规划剪辑。独立 WAV 已移出这三个岗位的验收要求。[C.5 能力矩阵](collaboration/c5/gemini.md)

## Codex 技术岗位

三个角色仍用原 Codex App Server、原认证与已验证的 WSL2 配置，不改变原执行器代码或权限策略。
真实技术执行需 `--allow-codex`；不自动建立24个进程或调用新的模型API。
CLI 为每次独立岗位建立新的角色上下文，任务仍可复用同一套既有执行环境。

工作区分为：

```text
<workspace>/agents/<task_id>/   宿主收据、日志、验证产物
<workspace>/technical/         Codex 唯一可写技术沙箱
```

宿主收据位于沙箱之外，Codex 无法把它们作为自己的源文件/检测证据。
技术输入只暂存批准的 src/assets/audio/out/qa/narration/storyboard 文件；实际源码及输出路径必须在 technical 内。
同一个技术工作区独占运行。既有 Motion Showreel 技能被暂存到 skill/motion-showreel，保持原 policy 的只读保护。
只有合成岗位启用既有 RenderBridge；不把普通策划、编剧或设计岗位接上执行器。
本阶段技术任务限制为20秒内场景。合成产物由宿主复用 validate_video 解码、核对规格；
技术审核复用既有 technical_review，不能仅凭模型说“通过”或一个文件存在认定检测成功。

Codex 原执行器不提供统一 API max_tokens 控制：输出预算为返回内容目标，不能承诺为订阅用量硬上限；
单次任务收据和超时仍受控。API 中转站也可能报告超过请求参数的 Token 数，应核查实际账单。
声音策划不默认执行 MiniMax 付费配音。

## 日志、报告与验收

每个任务保存 attempt.json、events.jsonl、result.json、validated-output.json 和验证后的实际产物。
结果包含 provider、实际请求 Model ID、用量、耗时与固定脱敏错误；未知金额为 null。
Codex 若原执行器未提供实际模型身份，则保持 unknown，不把 existing_codex 当作实际 Model ID。
提示词、日志及交付前过滤本项目凭据和常见秘密格式，敏感输出拒绝交付。

```powershell
./.venv/Scripts/python.exe -m tools.agent_report
$env:TRENDFLOW_TEST_RENDER='1'
./.venv/Scripts/python.exe -m pytest -q
```

报告在 `reports/role-system/report.md` / report.json；Mock 与 real 分列，真实任务成功和人工创作认可分开。
当前岗位状态取最新记录；累计用量合并 history 与 live，以 task_id 去重，并核对持久请求收据。
缺失收据或用量明确记录为未知，不把失败请求当作零消耗。

用户明确要求重试临时连接故障时，可在原 `agent run` 命令上加 `--retry-unavailable`，
同时仍需 `--allow-paid`、新的 task_id 及单次授权预算。它只允许单次越过缓存的临时故障，
保留历史记录，不跳过认证、供应商启用、能力或媒体验证检查，不触发自动重试。
[本阶段验收记录](role-system/acceptance.md) 包含真实失败、缺失用量及历史 Node 已知问题。

Ada 测试资料来自 [Computer History Museum](https://www.computerhistory.org/babbage/adalovelace/)
及 [IET 档案生平](https://www.theiet.org/membership/library-and-archives/the-iet-archives/biographies/ada-countess-of-lovelace)，
仅保留核验所需的短摘录，F3 是核验任务中故意加入的错误，不能用于创作稿。
oracle.json 只供独立验收器使用，不发送给岗位。
