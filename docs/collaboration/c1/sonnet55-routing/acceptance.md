# Sonnet 5.5岗位切换：Windows离线核对，路由缺失停止

2026-12-03（Asia/Shanghai）；准备分支switch-deepseek-roles-to-sonnet-55，基线f57a1f9331ef9c8ef46c5ec8396c202b37d3f4aa。
原master为5b7483c94611c440decd02f05eaed41cd5cf823f，未合并、未改写历史。本轮模型供应商请求为0。

## 本地接入检查

Windows本地Registry中只有五个模型别名：gemini_writer、gemini_media、claude_director、deepseek_reviewer、gpt_planner。
existing_codex继续由原执行器包装层处理，不是新增的网关模型记录。
没有claude_sonnet_55别名，也没有claude-sonnet-5-5实际模型配置；没有本地Sonnet 5.5成功观察。
离线搜索config、reports和原协作工作区的模型ID缓存，仅找到历史Sonnet 4.6相关记录，未找到Sonnet 5.5目录或成功结果。

claude_director现为claude-opus-5-5 / relay_b155e108 / Anthropic Messages，供应商启用且本地凭据存在，有Opus历史文本成功观察。
这只能证明Opus曾经可用，不证明同一中转支持claude-sonnet-5-5；当前Sonnet支持状态为**unknown**，未通过发请求确认。
不从Opus复制配置并假定Sonnet已可用，不把别名或模型名称当成实际服务可用证据；本轮未修改任何本机模型/供应商配置或Credential Manager。

## 分支离线核对结果

| 检查 | 结果 |
| --- | --- |
| fact_checker的分支定义 | model_alias=claude_sonnet_55、model_family=Claude |
| content_reviewer的分支定义 | model_alias=claude_sonnet_55、model_family=Claude |
| 两岗在真实本地Registry的解析 | 均为unconfigured / MODEL_NOT_CONFIGURED；未解析为可用Sonnet 5.5 |
| 其余22岗 | 与master逐字段完全相同 |
| 两岗其余字段 | Schema、权限、预算、限时、工具、提示词路径等全部相同 |
| 原审核实现/提示词 | validation.py、permissions.py、runtime.py、gateway/adapters.py及两岗提示词与master内容一致，文件哈希记录在verification.json |
| Sonnet结构化输出 | 未测试；路由尚缺失，无实际输出或交付物 |
| 原项目与历史DeepSeek | 所有旧任务、产物、尝试、事件、许可、旧工作区哈希均未变；保留deepseek_reviewer和原失败状态 |
| 本机模型配置、供应商配置、网关观察 | SHA256前后一致，包括claude_director配置；无认证修改 |

核对方式为本地加载AgentRegistry、逐字段比对两份agents.yaml、检查原校验文件及调用不联网的AgentRuntime.availability。
没有启动AgentRuntime.run、任务调度或供应商目录/推理请求，没有新增真实模型验收。
本轮未修改业务代码或岗位定义，只补文档和证据；未增加回归测试，既有测试记录不计为本轮新通过。

详细字段差异、22岗名单、校验文件哈希和本机解析结果见[离线证据](verification.json)。

## 决策与后续条件

用户规定“没有可用路由就停，不合并、不偷偷换模型”。本机没有可确认的Sonnet 5.5路由，合并条件未成立，故停止。
仅将本次阻塞证据推送到准备分支；不合入master、不修改共享claude_director、不改模型ID来冒充Sonnet、不复用旧DeepSeek授权。
下一步需提供或在本机配置可确认支持claude-sonnet-5-5的中转/协议和本地凭据，再重新核对专用别名与两岗解析。
任何真实模型请求仍需对应授权，离线准备不能冒充结构化输出成功；本轮请求/媒体/自动重试/付费测试均0，不进入D。
