# V0.5.5-B 验收记录

日期：2026-12-02（Asia/Shanghai）。范围：24 个独立专业逻辑岗位；未进入 V0.5.5-C。

## 交付清单

- 24 岗位 AgentDefinition、24 份独立专业提示词、24 套输入输出契约、config/agents.yaml。
- AgentTask / AgentResult、AgentRegistry、AgentRuntime、最小上下文和权限管理。
- team list/inspect/assign/doctor，agent run/test；工具请求只由受控宿主处理。
- 角色执行日志、持久尝试收据、Schema与专业规则校验、模型状态及媒体能力门禁。
- 原网关 AgentRouter 增量请求入口；不改变既有生产工作流、Codex执行器、认证或WSL2策略。
- 实际与模拟记录分离的岗位矩阵、真实用量与未知费用报告。

默认分配严格为 Claude 7、Gemini 7、GPT 5、DeepSeek 2、Codex 3，与正式需求逐项一致。
Claude 当前仍为用户指定的 claude-opus-5-5，Gemini 为 gemini-4-neon；本阶段没有改供应商、密钥或模型ID。

## 离线与原系统回归

全量 Python 回归（开启真实 Chrome + FFmpeg 渲染）首轮 **442 passed in 228.21s，无跳过**。
其中包含原 332 项、新增 108 项岗位测试，以及 2 项网关不完整响应/安全用量诊断回归。
随后补充了既有技能暂存、用量超出请求参数等测试，最终结果见文档末尾及对应日志。

24 个 `agent test` 均 contract_passed，明确 evidence_source=mock，模型请求数均为0。
各岗位分别验证其输入、输出、提示词与专业规则，不把模拟验收算作真实专业能力通过。
Codex 三岗位以显式 Mock 绑定验证独立入口，宿主实物检查在这些契约测试中同样明确标为 Mock；
已有真实渲染回归独立证明原渲染链路可用，不冒充新增岗位已执行真实 Codex 任务。

覆盖：角色完整性与唯一性、固定模型分配、单岗绑定、未配置状态、12节提示词及不同方法、
输入输出Schema、三种开场差异、精确引文、事实状态、时间轴、许可来源、原稿保持、
原Prosody Planner校验、越权/路径/无关上下文拒绝、媒体实物与音轨、无授权零请求、
Claude不可用不影响其他岗位、无自动备用、重复任务与并发独占、日志脱敏、返回工具不自动执行、
宿主与Codex沙箱分离，以及实际交付物校验。

## 五项已授权真实岗位测试

用户明确授权每项1次，总计最多5次、8192输出Token，不重试、不上传媒体，不执行真实Codex任务。
使用已核对来源的 Ada Lovelace 小规模材料，而非复用未经核验的巴菲特历史文案。

| 岗位 | 实际模型 / 协议 | 结果 | 独立核对 |
|---|---|---|---|
| Gemini 主编剧 | gemini-4-neon / Gemini Native | 网络超时，MODEL_UNAVAILABLE | 未获得完整交付，未通过 |
| GPT 开场导演 | gpt-5.6-sol / Chat | completed | 三种不同机制、15–20秒、前3秒主题与Schema/引用检查通过 |
| GPT 分镜导演 | gpt-5.6-sol / Chat | completed | 固定文案0–20秒、5个镜头、连续时间轴及引用检查通过 |
| DeepSeek 事实核验员 | deepseek-v4.1-flash / Chat | incomplete_response | 未完整返回，未通过 |
| DeepSeek 内容审核员 | deepseek-v4.1-flash / Chat | incomplete_response | 未完整返回，未通过 |

两项通过是固定夹具及本地验证通过，不代表真实观众反馈或用户最终创作认可。
首轮其余三项没有自动重试、换模型、猜测补全或把部分回答当作成功。后续用户授权重试见补录。
实际岗位记录在 `reports/role-system/live/`，请求与角色预算在 live-plan.json，
完整任务收据与交付物在各条记录的 workspace 中。

本轮供应商已报告输入 **10483**、输出 **3424 Token**；3次请求缺失用量，金额 unknown/null。
开场导演请求上限1536、返回统计1871；分镜导演请求上限1536、返回统计1553。
这些差异已记录，不能承诺请求参数是账单硬上限，也不能擅自修改参数、增加预算后重试。

为以后诊断补充了网关的不完整响应元数据：有限枚举的 finish_reason 与安全数值用量可以保留。
该改进不追溯伪造本轮失败请求的未知用量或截断原因。

## 当前阻断与暂缓

- Claude 7岗位开发、契约和Mock均完成；当前上游无可用账号，真实岗位调用暂缓。
- Gemini 主编剧本轮超时，相关文本岗位就绪状态按最新连接记录显示 unavailable，
  不抹去之前基础文本成功记录，也不据此断言长期不可用。
- 音乐导演、音画审核员缺少已验证音频/视频能力，明确 capability_missing；本阶段媒体上传0次。
- Codex三岗位需单独 --allow-codex 和现有WSL2环境；本次按授权保持离线包装测试。
- 首轮 DeepSeek 输出不完整的原因未返回；后续重试已保留 length 截断信号，见补录。

## 历史问题保留

旧 Node vendor 测试中的 Windows ENAMETOOLONG、创建符号链接 EPERM、章节夹具页面404
保留原始记录，不重写旧工具或隐瞒失败。见 [V0.5.5-A记录](../gateway-acceptance/acceptance.md)。
本次全量 Python 及真实渲染通过不表示所有历史 Node vendor 用例均通过。

## 停止边界

角色系统代码和必要离线测试完成，真实岗位验收如上分项列明，未宣称全部24岗真实通过。
本阶段不实现协作调度、长期记忆、自动反馈循环、Web工作台或长片。
保持 V0.5.5-B，等待用户确认后再进入 V0.5.5-C。

## 最终回归补录

最终完整 Python 回归 **444 passed in 229.29s，无跳过**，已开启真实 Chrome + FFmpeg 渲染。
日志：`logs/role-system-python-tests-final.txt`。

最后核对新闻读取时，补齐了按真实 event_memberships 关联聚类的读取逻辑，
无聚类时明确返回 unclustered 前缀，不将文章ID冒充已核实事件ID。
该补丁的新闻、权限及读取专项 **26 passed in 19.62s**（其中2项新增），
日志：`logs/role-system-final-news-tests.txt`。这里的26项与全量回归有重复，不把两次运行相加当成470项独立测试。

最终核对：24份提示词、24份契约、固定家族分配及用户指定的实际模型ID均保持正确；
Claude仍为 claude-opus-5-5，Gemini两个别名均为 gemini-4-neon。

## 用户授权重试补录

2026-12-02 用户要求重试 DeepSeek 和 Gemini，并指定 Neon4。
实际模型保持 gemini-4-neon / Gemini Native、deepseek-v4.1-flash / Chat。
本轮三项各1次，输出请求上限合计5120 Token（1024 + 2048 + 2048），无媒体上传，无自动重试。

| 岗位 | 结果 | 耗时 | 返回用量 |
|---|---|---|---|
| Gemini 主编剧 | network_timeout，未通过 | 63.625秒 | 未返回 |
| DeepSeek 事实核验员 | incomplete_response，finish_reason=length，未通过 | 38.859秒 | 输入9204 / 输出2048 |
| DeepSeek 内容审核员 | incomplete_response，finish_reason=length，未通过 | 15.828秒 | 输入9027 / 输出2048 |

DeepSeek 本轮两项均报告达到2048输出Token并因长度结束，不能将不完整交付算通过；
这也不能单独证明提高预算就一定能通过。Gemini 超时没有返回足够信息定位具体上游原因。
本轮已报告输入18231、输出4096 Token，Gemini用量及全部金额未知。
累计首轮与重试为8次请求，已报告输入28714、输出7520 Token，4次缺失用量；金额unknown/null。
原始首轮与重试记录均保留在 history，最新岗位记录在 live，retry-plan.json 保留本轮预算。
报告生成不调用模型。未扩大预算继续付费调用。
