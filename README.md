# TrendFlow — 多模型协作的 AI Agent 视频生产系统

**V0.6.0-E.2.1 Segment Studio**：可编辑语义计划、批量片段队列、制作中独立人工审核、局部返工及相邻衔接管理已接入现有引擎。Agent返工与逐段专业审片复用原Scheduler的精确许可，不自动收费。三段真实工程渲染、有效V3返工及36秒合成候选已有证据；隔离认可不是用户认可，新增专业审片未执行，不宣称完整生产通过。E.1收费生产暂停，原确认输入保留，新分段预览超过旧预算并明确阻断。[使用教程](docs/studio/E2.1-guide.md) · [架构](docs/studio/E2.1-architecture.md) · [验收与限制](docs/studio/E2.1-acceptance.md)

[![离线岗位契约 CI](https://github.com/niuniu6780956/TrendFlow/actions/workflows/offline.yml/badge.svg?branch=master)](https://github.com/niuniu6780956/TrendFlow/actions/workflows/offline.yml)

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![LangGraph](https://img.shields.io/badge/Workflow-LangGraph-254441) ![SQLite](https://img.shields.io/badge/State-SQLite-315A73) ![FFmpeg](https://img.shields.io/badge/Render-FFmpeg-496A35)

TrendFlow 把视频制作拆成有输入、交付物和验收条件的专业岗位。一次制作可以停在一份待确认的稿件上，之后从同一版本继续。开发者能沿产物哈希查到上游输入、实际使用的模型、校验结果和失败收据。

**F.4：Creative Intelligence 工程基线已保留。** 在原工作台上增加有来源的创作上下文、参考作品本地分析、候选/确认技法、分辨率相关设计规则、八类叙事策略与组件组合建议、实际版本问题和局部修订经验。已完成隔离库上的真实参考导入与24秒双章节V1/V2工程、缓存复用；本轮新增付费模型/TTS/媒体上传均0。参考语义理解与模型规划只准备接口、隔离测试及独立授权预览，不宣称审美提升或新主题完整多Agent作品。[当前状态](STATUS.md) · [F.4使用/API/架构](docs/studio/F4.md) · [F.4验收](docs/studio/F4-acceptance.md) · [30秒新主题预览](docs/studio/f4-production-preview.json)

F.3的范围授权、实际版本时间轴、受控局部修改和任务控制继续保留：[F.3教程](docs/studio/F3.md)。参考视频分析不自动取得复制许可；技法需用户确认后进入相关岗位的有界上下文。当前要求优先于历史偏好，技术QA和模型pass不等于用户满意。

**E.1正式生产准备**已建立缓存主题项目：复核官方来源和可执行示例，生成待确认双稿、具体视觉方案及原路由独立预览。用户选择A路线，保留模型绑定；稿件确认和收费授权分开，未确认不能调用。准备阶段无新模型/TTS/媒体上传、无新成片。[E.1验收与操作](docs/production/E1.md) · [创作方案与旁白](docs/production/E1-creative-plan.md) · [调用预览](docs/production/e1-preview.json)。

双击根目录 **启动创作工作台.bat**，浏览器访问 **http://127.0.0.1:8855**。用 **停止创作工作台.bat** 停止Web服务；后台本地编码单独保留。工作台只监听本机，支持七个页面、实际视频版本播放与Range拖动、SSE恢复、素材及偏好写入、章节局部修改。暂停在操作边界生效，取消仅针对已登记任务；正式生产需独立范围授权，模型绑定仍只读，凭据继续由原CLI和Windows Credential Manager管理。

```powershell
# 首次安装需现有Python虚拟环境、Node.js 22+及pnpm 11
.venv/Scripts/python.exe -m trendflow.workbench.setup --install
.venv/Scripts/python.exe -m trendflow.workbench.server start
```


统一入口（默认预览不收费）：

```powershell
.venv/Scripts/python.exe -m trendflow produce preview --config config/production-examples/30s.json
```

`produce run/resume/status`复用现有LangGraph、DAG调度、精确单次许可和ArtifactStore。显式精简团队保留不可用岗位记录，宿主风格/混音不冒充Agent产物；制作前审核通过后才允许真实配音。D.4支持多阶段产物导入与本地章节执行；缺少真实内容审核、语音或安全认可时明确阻塞。真实调用、TTS和完整视频上传分别需要执行开关，详见[D.1教程](docs/production/D1.md)。

**D.3 Creative Memory本地MVP已实现**：六类创作资产、来源/授权过滤、版本与哈希去重、用户偏好及真实视频反馈、本地E5/关键词检索、有限岗位记忆和候选沉淀。生产可用`--creative-root data/creative`显式接入，快照绑定原任务许可；未确认的模型产物不会自动投产，模型pass不等于用户喜欢。原`trendflow.creative`导演模块保持不变。

```powershell
.venv/Scripts/python.exe -m trendflow creative init
.venv/Scripts/python.exe -m trendflow creative search '自然动画与专业音乐' --mode hybrid --gallery
.venv/Scripts/python.exe -m trendflow creative preferences list
```

本轮使用C.12/C.13实际文件与本地E5验收，未新增付费调用或媒体上传。初始化16条用户明确偏好，个人数据库/素材不上传。D.4进一步完成真实章节合成、局部缓存、素材反馈排序验证；长期偏好与模型候选依然分别管理。[架构与CLI/API](docs/creative-memory/architecture.md) · [真实本地验收与限制](docs/creative-memory/acceptance.md)

## 先看实际效果

[![AutoFA 历史知识解说视频的 3–7 秒无声画面](docs/demo/autofa-visual.gif)](docs/demo/README.md)

**AutoFA 知识解说（V0.5）**　从 47.1 秒原片截取的 4 秒画面。下方金色圆样片单独验证渲染管线。

[![本地渲染样片，金色圆向右移动](docs/demo/render-preview.gif)](docs/demo/README.md)

[播放或下载带声原片](docs/demo/trusted-render.mp4) · [跟随真实交接与路由演示](docs/demo/README.md)

| 可以查看的结果 | 它验证了什么 |
| --- | --- |
| [Ada 五镜交接记录](docs/collaboration/c1/usage-recovery/acceptance.md) | Gemini 双稿冻结后，GPT 分镜按引用与 0–20 秒时间轴校验，登记正式版本。原失败收据和恢复原因可追溯 |
| [Gemini 完整视频实验](docs/collaboration/c5/gemini.md) | 用带音轨的合成视频核对颜色、位置、声音和事件时间。单独画面项另列离线回放结果 |
| [宿主渲染记录](docs/collaboration/c3/trusted-render.json) | Chrome、Playwright、FFmpeg 产出并解码 2 秒、640×360、15 fps 测试短片；来源为本地渲染夹具 |

## 系统如何交接工作

```mermaid
flowchart TD
  CLI[命令行与中文模型向导] --> G[LangGraph 工作流]
  N[新闻库与本地语义检索] --> P[选题与研究]
  P --> G
  G <--> S[(SQLite 任务状态与检查点)]
  G --> R[24 岗注册表与任务调度器]
  R --> W[多协议网关]
  R --> C[WSL2 Codex App Server]
  W --> V[Schema 与专业校验]
  C --> T[Chrome / Playwright / FFmpeg]
  T --> V
  V --> A[版本化产物与收据]
  A --> H[冻结或人工确认]
  H --> G
```

- **任务交接。** 调度器依据 DAG 和依赖版本派工。LangGraph 与 SQLite 保存执行游标和人工中断位置。正式交付记录文件、SHA-256、父产物及版本，失败的尝试保留自己的收据。[协作验收](docs/collaboration/acceptance.md)
- **网关路由。** 岗位引用稳定别名，由本机注册表解析到供应商、实际模型 ID、协议和认证方式。适配器覆盖 OpenAI Chat Completions、OpenAI Responses、Anthropic Messages、Gemini Native 和 Custom Endpoint。Windows 凭据管理器保存密钥。技术岗另经 App Server 执行。[网关设计](docs/model-gateway.md)
- **本地语义向量。** 新闻文本使用 CPU 上的 multilingual-e5-small ONNX INT8 编码。SQLite 缓存让重复运行复用已有向量，仅对有效内容变化的文章重新计算。聚类输出待核实的相关候选，事实核验独立进行。[语义配置与增量策略](docs/semantic-cpu.md)

## 24 个岗位与模型分工

| 模型绑定 | 岗位 |
| --- | --- |
| `claude_director` | 总导演、故事策划师、文案编辑、艺术总监、动画设计师、配音导演、视觉审核员 |
| `gemini_writer` | 热点侦察员、深度研究员、主编剧、素材研究员、剪辑导演 |
| `gpt_planner` | 选题策划师、开场导演、分镜导演、声音设计师、观众体验审核员 |
| `claude_sonnet_55` | 事实核验员 |
| `gpt_content_reviewer` | 内容审核员（C.6迁移后独立绑定） |
| `gemini_media` | 音乐导演、音画审核员 |
| `existing_codex` | 动画开发工程师、视频合成工程师、技术测试工程师 |

岗位清单来自 [注册表](config/agents.yaml)。[模型岗位矩阵](docs/collaboration/c2/model-role-matrix.md)记录了本项目的模型 ID 与协议。绑定存在、供应商连通、通过特定任务验收是三个分别记录的状态。

## 本地快速开始

在仓库根目录使用 Windows PowerShell 和 Python 3.11。安装依赖需要联网，以下测试使用临时注册表和本地夹具。

```powershell
.\scripts\bootstrap.ps1
.\scripts\check-offline.ps1
```

上述两条命令与 Windows CI 使用同一入口。测试脚本禁用 Python socket，执行岗位注册和契约测试，并加载示例供应商与模型配置；范围不含全量 Python、Node 或真实推理。

需要配置自己的模型时，双击根目录的 **配置AI模型.bat**。添加供应商、选择协议，隐藏输入 Key 后把岗位别名绑定到服务商提供的完整模型 ID。模型目录与推理能力分别验证，真实请求前核对次数、费用与上传范围。[中文配置教程](docs/model-setup-v055a1.md)

## 源码导航

| 目录 | 技术与职责 |
| --- | --- |
| `trendflow/gateway/`、`trendflow/agents/` | Python、Pydantic、JSON Schema，模型适配、岗位契约与权限 |
| `trendflow/collaboration/` | LangGraph、SQLite，依赖调度、版本、冻结、恢复与审计 |
| `trendflow/studio/`、`trendflow/creative_memory/` | 多阶段生产、章节缓存、组件、素材检索与本地用户反馈 |
| `trendflow/news/` | 新闻采集、ONNX Runtime、向量缓存及候选主题 |
| `trendflow/app_server.py`、`trendflow/wsl_runtime.py` | 受隔离的 Codex 技术执行入口 |
| `vendor/motion-showreel-audio/`、`tests/` | Node 工具、渲染与音频检测、离线回归及显式启用的集成测试 |
| `config/`、`examples/`、`docs/collaboration/` | 项目策略、示例输入、分阶段验收证据 |

## 测试与 Roadmap

| 里程碑 | 证据及剩余工作 |
| --- | --- |
| A / B 网关与岗位 | 五类协议及 24 岗契约已实现。离线夹具覆盖 Schema、语义约束及权限，不能据此推断实际供应商可用 |
| C 多模型交接 | C.12真实旁白和10秒视频、C.13新版动画及完整视频审片有实际证据；部分失效岗位和正式合成/QA交接仍未齐。[C.13验收](docs/collaboration/c13/acceptance.md) |
| C.3–C.5 技术验收 | C.3 完整 Node 106 通过，含真实宿主渲染的 Python 551 通过；C.5 默认 Python 583 通过、1 项显式渲染跳过。各数字对应各自基线。[历史测试](docs/collaboration/c3/acceptance.md) |
| D.1 / D.3 / D.4 | 统一入口、独立创作记忆、多章节本地工程链路已实现；新主题完整Agent生产、长片全局专业审核及用户美学认可仍分别验收。[D.4证据](docs/production/D4-acceptance.md) |

[参与开发](CONTRIBUTING.md) · [安全报告](SECURITY.md) · [许可与素材](docs/public/licensing.md)

公开源码的许可范围待维护者确认。第三方工具和素材应分别核对来源及再分发权。
