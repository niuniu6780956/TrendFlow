# DeepSeek超时专项：离线诊断与待授权预览

> 2026-12-03 C.2更新：本页是历史证据，以下DeepSeek预览、授权草稿及执行命令已退役，不得再用于content_reviewer。旧收据保留，不代表可重试许可。当前仅使用[Claude阻塞预览](../../c2/preview.blocked.json)，未获新授权且路由未就绪，禁止执行。

2026-12-03（Asia/Shanghai）；基线master `474cee3`；原项目 `39f058e1af684dc993da664c228b3684`。
本轮外部模型调用、付费请求、媒体上传、上游重跑、自动重试均为0。没有新尝试、没有导入授权、没有发布审核报告，仍为C.1。

## 历史诊断

读取原验收、任务配置及尝试 `3d848f12690b409db6cc08fa1b664133` 的attempt/result/events/request-parameters四份原文件。
原文件哈希见[诊断证据](diagnosis.json)，未覆盖失败收据。

| 来源 | 证据与结论 |
| --- | --- |
| 客户端 | ProviderConfig.timeout=60；旧HTTPX标量限时同时用于connect/read/write/pool。60秒读取限时确实存在。 |
| 历史具体阶段 | 收据约61.14秒，MODEL_UNAVAILABLE / network_timeout，无HTTP状态或请求ID。旧network_error丢弃异常子类和链，因此read/connect/write/pool具体类型为**unknown**；耗时吻合60秒不能单独证明是ReadTimeout。 |
| 外层任务 | 原任务及原授权120秒，角色上限300秒。原错误不是AGENT_TIMEOUT，耗时也未达到120秒，不支持“正常触发外层120秒限时”的解释。 |
| 中转站硬超时 | **unknown**。没有取得HTTP响应或中转站日志，不知道其硬限时，也不能用本机测试推定。 |
| 原响应及账单 | 没有可保留的响应正文/候选；原参数证明和错误收据存在。max_tokens=4096，实际Token及费用unknown，不按0计。 |

离线阅读本地HTTPX/httpcore实现：read限时约束每次等待数据的间隔；外层asyncio.timeout约束模型执行窗口，包含HTTP执行/客户端构造，不等同于整个CLI从启动到退出的墙钟限时。
新增诊断只保留HTTPX超时阶段和异常链**类型名**，不保存异常消息、鉴权Header或密钥。AGENT_TIMEOUT单独标记task_deadline。

## 最小、未启用的候选

历史read子类无法证实，因此没有把“读取超时是上次唯一根因”写为定论，也没有修改任何当前Provider、全局、角色或逻辑任务默认配置。
新增可选的单次审核传输覆盖，经独立许可才使用；未提供覆盖时行为保持原样。调度覆盖只允许single_task的content_reviewer，并校验读取限时小于外层限时、外层不超过原角色上限。

候选值：read=180秒、外层模型执行=240秒；connect/write/pool仍各60秒。
180/240是已验证传参机制的客户端候选，**不是180秒真实中转站等待已验证，也不保证解决其硬超时**。
原供应商默认60、逻辑任务120/2048、角色300/4096不变；4096仍需这一次的独立输出覆盖，不自动继承到后续尝试。
原Schema、事实逐字证据、引用、完整性、source_claim不得升级等审核校验均未修改；项目record_only用量规则保持不变。

## 离线验证

- 相关回归196通过、0失败、0跳过（80.68秒）：review_timeouts、review_attempt_budget、writer_c1、gateway、agent_runtime、collaboration六组。仅MockTransport、fixture和127.0.0.1本机服务，不是实际模型验收。
- 最后补充授权审计字段及预览一致性断言后，超时专项9通过、0失败、0跳过（7.52秒）。与196有重叠，不累加；没有重跑全量或Node vendor测试，旧已知问题记录保留。
- 本机延迟0.25秒，在默认read=0.12秒下取得ReadTimeout及安全异常链；单次read=0.5秒时成功；外层0.05秒则独立TimeoutError。AgentRuntime另测AGENT_TIMEOUT，HTTP504另测http_status=504且不冒充客户端读取超时。连接/写入/池超时分类也分别测试。
- MockTransport实际检查request.extensions：connect60/read180/write60/pool60，线上的JSON只有max_tokens=4096且没有read_timeout；重复run_once不新增请求，收据记录180/240，旧默认不变，错误范围与不一致预览被拒绝。
- 开发中曾因Windows客户端构造开销使缩放测试的0.8秒外层限时失败，修正测试等待余量；新增审计断言也经修正后通过。没有通过放宽生产审核规则消除失败。
- 离线预览生成前后，原项目任务、产物、尝试、授权、事件和全部旧工作区文件哈希一致；总尝试7→7、审核2→2。见[状态不变证明](verification.json)。

本地日志为logs/deepseek-timeout-regression.txt、logs/deepseek-timeout-final.txt，不上传运行日志。现有冻结两稿及正式5镜分镜的版本/哈希保持不变；content_reviewer仍blocked_model，无正式审核报告。

## 待授权的一次调用

详细版本绑定、输入和依赖哈希见[完整预览](preview.json)。调用前必须重生成并比对本预览，发现新尝试或绑定变化即停。

| 项目 | 候选出站值 |
| --- | --- |
| 任务 / 次数 | content_reviewer；下一次审核尝试3；最多1次 |
| 模型 / 供应商 / 协议 | deepseek-v4.1-flash / relay_5cac7f40（原中转站）/ OpenAI Chat Completions |
| HTTP | POST https://yucloud.zhixu-ai.cn/v1/chat/completions |
| 输出请求参数 | max_tokens=4096，不增加Token预算 |
| 格式 | 非流式；response_format=json_schema；name=result，strict=true；原Schema哈希c559ca4e1067286354c4da423d6450f4588d80157ba3be1999dfd845045de992 |
| 消息 | system + user，实际序列化消息5366 UTF-8字节；仅文本。消息哈希及全部输入/依赖版本见preview.json；不上传提示全文。 |
| 其他生成参数 | 无额外参数；鉴权继续本地Credential Manager，不导出 |
| 传输 / 外层 | read180；connect/write/pool各60；外层模型执行240秒。它们不是HTTP JSON字段。 |
| 费用 | 输入Token、实际输出、报价、总额均unknown；没有外部查价。超时、截断和校验失败也可能计费；4096不是账单上限。 |

直接输入仍为brief/facts/evidence及冻结script派生内容；narration和已登记storyboard作为完成依赖绑定版本，没有擅自新增分镜正文到原审核提示中。开场/主编剧/分镜都不执行。

**以下只在用户另行授权后执行，本轮未执行后面三条：**

```powershell
.venv\Scripts\python.exe -m tools.prepare_review_timeout
.venv\Scripts\python.exe -m trendflow production retry-task 39f058e1af684dc993da664c228b3684 content_reviewer --reason "用户新授权：仅审核一次，读取180/外层240，4096输出参数"
.venv\Scripts\python.exe -m trendflow production approve 39f058e1af684dc993da664c228b3684 --grant-file reports/collaboration/review-timeout/grant.draft.json
.venv\Scripts\python.exe -m trendflow production run 39f058e1af684dc993da664c228b3684 --task content_reviewer --once
```

准备命令只读原项目并生成本地草稿，不授权、不retry-task、不执行模型。草稿不提交仓库，不可将存在草稿视为已授权。
未来授权中的retry_transient仅允许这次显式尝试绕过上次缓存的瞬态不可用，不会自动重试或清除旧失败。
使用原单任务入口、原子预留及唯一尝试编号；不跑整图、不切模型、不启动下游。

## 停止和登记规则

未来仅一次请求若network/outer超时、finish_reason=length、格式/Schema/证据等任一原校验失败，即停止，不发布正式报告。
已经取得的原始响应及候选按原流程保留本地，连同请求参数和失败收据；没有收到响应时如实记录证据缺口，不伪造正文。
只有完整响应通过全部原校验，才能登记正式审核产物。费用unknown及Token超请求参数异常均如实记录，后者按用户原项目record_only规则处理。
本轮只提交离线代码/证据/预览，推送后停止等待新授权，不进入D。
