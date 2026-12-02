# TrendFlow 当前状态

更新时间：2026-12-02（Asia/Shanghai）。当前版本：**V0.5.5-C**，包版本 `0.5.5c0`。

## 仓库同步约定

私有仓库：[niuniu6780956/TrendFlow](https://github.com/niuniu6780956/TrendFlow)，当前分支 `master`，跟踪 `origin/master`。
首次上传已完成并核对远端提交，初始提交为 `761432c`。
用户要求后续每轮实质进展随提交推送，并同步更新本文件；该约定已写入根目录 `AGENTS.md`。
本轮仅保存此协作约定和仓库状态，业务进度仍停在下述 Gemini 文稿校验卡点，没有新增模型调用或业务测试。
推送失败时必须明确标注未同步，不将仅在本地的修改视为仓库可见进度。

此文件按本地代码、验收报告、执行收据及测试日志整理。模拟通过、基础连接成功、真实岗位交付和人工验收分别记录。

## 已实现

- V0.5.5-A：通用模型网关，支持 Chat Completions、Responses、Anthropic Messages、Gemini Native、受控 Custom Endpoint。
- A.1：中文模型配置向导和 Windows 启动脚本；密钥通过本机隐藏输入并保存 Windows Credential Manager。
- B：24 个专业岗位、独立提示词与输入输出契约、AgentRegistry、AgentRuntime、权限和能力检查。
- C：围绕原 AgentRuntime 的 DAG 调度、SQLite 状态与版本产物、LangGraph 检查点、持久事件、有限并发、阶段确认、暂停恢复及显式重试。
- 原 Codex App Server、WSL2、MiniMax、Motion Showreel、专业音乐库和 Bold Editorial Motion 路径保留。

未提前开发长期角色记忆、完整智能预算、自动审片修订循环、Web 工作台或十分钟纪录片；未进入 V0.5.5-D。

## 离线及回归证据

| 验证 | 已记录结果 | 边界 |
|---|---|---|
| C 阶段完整 Python 回归 | 485 passed，133.99 秒 | 当次开启真实 Chrome + FFmpeg 渲染；不等于新增岗位真实模型验收 |
| 后续协作、AgentRuntime、报告专项 | 72 passed，51.96 秒 | 与全量测试重叠，不相加 |
| 用户额度策略及协作专项 | 40 passed，36.88 秒 | 项目可明确选择仅记录超额、不暂停；仍保留产物确认与调用授权 |
| 文稿契约与候选诊断专项 | 63 passed，36.92 秒 | 双稿同步提示及安全候选留存修改后的离线测试；尚未追加真实重测 |
| 全团队模拟协作 | 25 个逻辑任务覆盖 24 岗位，completed | 总导演在最后复用一次；全部为 Mock，真实模型请求、媒体上传、真实 Codex 调用均为 0 |

日志来源为本机 `logs/collaboration-*.txt`，原始报告和数据库位于 `reports/collaboration/`、`data/collaboration/`。
这些运行文件不随源码上传；可版本化验收说明见 [C 阶段验收](docs/collaboration/acceptance.md)。
本次 GitHub 上传没有重新运行上述测试，也没有新增付费模型调用；这些数字属于已保存的历史运行结果。

## 真实模型及协作进度

- Claude：用户指定 `claude-opus-5-5`，新中转站基础文本返回预期答案；不代表 C 阶段真实总导演计划验收通过。
- Gemini：用户指定 `gemini-4-neon`。新号池基础文本连接成功；完整主编剧任务首次约 61 秒超时。
  经用户明确授权重试并将供应商等待窗口从 60 秒调至 110 秒后，约 75 秒返回完整响应，
  但 `script.json` 与 `narration.md` 未通过逐字一致性检查，错误为 `NARRATION_SCRIPT_MISMATCH`，未发布交付物。
- GPT：`gpt-5.6-sol`。C 阶段开场导演真实交付完成，原 Schema/引用检查通过，用户已确认选定的 20 秒开场。
- DeepSeek：`deepseek-v4.1-flash` 基础文本连接成功；模型目录曾为空，目录与推理能力不混同。
  B 阶段两项审核任务曾因 `length` 截断失败。C 阶段审核尚未调用。
- Gemini 音视频能力尚未验证；Codex 三个新增岗位只有模拟包装及原渲染链路回归证据，不能宣称新增岗位已真实制作成片。

当前 C 真实链路：**GPT 开场完成并确认 → Gemini 文稿校验失败 → GPT 分镜、DeepSeek 审核等待真实合格文稿**。
没有使用 Mock 稿或其他模型替代缺失的 Gemini 交付。

C 阶段实际请求共 3 次：GPT 1 次、Gemini 2 次。供应商已报告输入 9543、输出 3804 Token；
首次 Gemini 超时用量未知，费用均未知。供应商报告曾超过请求输出上限，原始统计保留。
用户明确要求本项目不因额度暂停，因此该项目为 `record_only`；不因此自动授予重试、媒体上传或产物确认。

## 卡点与下一步

1. 已补充主编剧双稿同步要求，验收规则没有放松。后续 Schema 合格但语义失败的安全候选有限保存在
   `candidate-output.json`，明确为未验证材料，不能自动交接。本次历史失败前未保存响应全文，不能补造具体差异。
2. 下一次需明确重试 Gemini 主编剧，验证同步提示修正；不重跑已完成的 GPT 开场。
3. 合格文稿经人工冻结后，再继续 GPT 分镜、DeepSeek 内容审核，最后做版本绑定的人工验收。
4. 完成必要真实协作验收并取得用户确认后，再考虑 D 阶段；不自动进入下一阶段。

历史 Node vendor 的 Windows `ENAMETOOLONG`、符号链接 `EPERM`、章节夹具页面 404 记录继续保留；
Python 回归通过不代表这些历史 Node 用例已修复。

## 源码上传范围与本地恢复

- 上传当前源码、测试、配置结构、文档和小型参考图。业务代码没有为本次上传改动。
- 不上传 `.env`、实际凭据、本机供应商/模型配置、连接缓存、运行日志、SQLite 状态、工作区、成片、音频、依赖和缓存。
- `config/providers.yaml`、`config/models.yaml`、`config/gateway-state.json` 仅在本机保留。
  新机器需安装依赖，并运行中文向导重新配置实际供应商、模型与本机凭据；私有仓库不是凭据或运行状态备份。
- 原有运行报告、成片、音乐素材及重复的旧版本目录 `trendflow-v02/` 保留本地，不包含在首次源码快照中。
- 本地仓库上传准备时没有任何提交或远端，当前分支为 `master`；本次保持分支名，不强推、不替换原有远端。
- 首次上传前已检查待提交文件与可达 Git 历史，当时没有既有提交。扫描命中一个 vendor 假凭据测试值，已人工核实，未发现真实密钥。

操作入口：[协作教程](docs/collaboration.md)、[岗位教程](docs/role-system.md)、[模型配置教程](docs/model-setup-v055a1.md)。
