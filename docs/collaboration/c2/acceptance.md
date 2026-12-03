# V0.5.5-C.2 内容审核迁移准备：路由阻塞

2026-12-03（Asia/Shanghai）；master基线0591496a10f903aadcb7135ae8084b6f1a27f533。
本轮只离线检查、测试、准备预览；真实供应商请求/模型调用/媒体/上游执行均0，不进入D。

## 实际状态与迁移决定

content_reviewer在8674cdb已静态改为Claude / claude_sonnet_55，与fact_checker共用该别名。
本轮不把既有静态切换说成新完成的真实迁移。用户本次要求内容审核专用绑定，计划名称为claude_content_reviewer，当前尚未创建或应用。
目标ID严格为**claude-sonnet-5-5**。本机对应claude_sonnet_55 / relay_d067fbed / Anthropic，最近同指纹真实请求503 / upstream_no_available_accounts，未获得真实审核JSON。
兼容别名deepseek_reviewer中的新渠道为claude-sonnet-5.5 / relay_b155e108，实际ID不同且最近520 HTML，不能自动当成目标的等价可用路由。
离线availability=ready只表示配置可解析和凭据可读取，不推翻这些真实失败证据；供应商是否已修复为unknown，本轮没有外部探测。

因此按用户“无可用路由就报告阻塞”要求，不复制失败路由冒充独立接入完成，不改Model ID、不修改claude_director，不修改fact_checker或其他22岗。
全部24岗及本机模型/供应商配置本轮保持不变。独立绑定配置和最终可执行许可仍未完成；所提供的是**阻塞候选预览**，不是执行授权。
包版本仍0.5.5c1；C.2为本轮准备工作，不将未完成的迁移发布为已实现的0.5.5c2功能。

## DeepSeek重试退役与历史保留

原任务content_reviewer当前failed，三次真实DeepSeek失败仍原样存在：

| 次数 | 尝试ID | 原结果 |
| --- | --- | --- |
| 1 | faf8631abf8c4b519285abc1d33a7e97 | incomplete_response / length，2048请求 |
| 2 | 3d848f12690b409db6cc08fa1b664133 | network_timeout，4096请求 |
| 3 | 2d68ca3b515f46d89e3c860476b1eb0b | incomplete_response / length，4096请求 |

完整attempt/result/events存在，各工作区文件哈希记录于preview.blocked.json；第三次为截断，不是Token超额失败。第二次没有取得正文，证据缺口仍保留。
tools.prepare_review_timeout在当前Claude岗位下直接退出，说明DeepSeek重试预览已退役；不再生成旧付费草稿。
原历史草稿和许可不删除、不改写，新增本地DEEPSEEK_REVIEW_RETIRED.json标记“历史证据，不得导入”。旧文档执行示例顶部加退役警示。
原调度器以尝试编号、模型/角色/提示词指纹、输入签名及single_task范围核对许可；旧DeepSeek许可与当前Claude模型绑定不同，无法复用。
本轮不调用retry-task或authorize、不预留第4次尝试，不改原失败任务状态。

## 产物和审核契约

- script.json / narration.md仍版本1且frozen=true，原SHA256分别为dcdc9f4e…23281、e84c0f78…a913。
- 正式5镜storyboard.json仍版本1、SHA256 e931c34f…25c5；实际登记frozen=false，本轮不伪称原先已冻结，也不擅自增加冻结事件。
- 原项目任务/产物/许可/事件/所有历史尝试及工作区文件在离线预览前后一致。开场、两稿和分镜不重跑，生产尝试仍8。
- 原输出Schema哈希c559ca4e1067286354c4da423d6450f4588d80157ba3be1999dfd845045de992，原完整性、Schema、逐字证据、事实恰好一次和source_claim不得升级规则未改。
- Claude使用Anthropic /v1/messages序列化，max_tokens字段；明确提示词JSON模式，输出仍经本地原Schema及证据校验，不宣称原生JSON Schema能力。

## 单次授权预览（不可执行）

[机器可读预览](preview.blocked.json)列明当前实际alias/Model ID/供应商/协议、下一次可能为第4次、所有输入及完成依赖产物版本/哈希、请求/Schema摘要、阻塞原因及原收据哈希。
它区分当前共享alias和计划独立alias，不伪造尚不存在的独立绑定指纹。

候选输出参数2048为既有逻辑任务默认值、且在Claude角色上限4096之内；当前供应商各HTTP限时60秒、原外层任务120秒。
没有盲目继承DeepSeek上次单次4096/读取180/任务240。因路由未就绪，这些是离线候选，不构成Claude真实预算足够或接口限时已实测的结论；最终参数待可用目标路由确认后重生成和授权。
输入Token、报价、金额均unknown；失败也可能收费，输出参数不是账单上限。

本轮唯一可运行的准备命令（不发请求）：

```powershell
.venv\Scripts\python.exe -m tools.prepare_claude_review
```

未来执行入口仅作参考，**当前不可执行、没有新grant文件**：

```powershell
.venv\Scripts\python.exe -m trendflow production run 39f058e1af684dc993da664c228b3684 --task content_reviewer --once
```

先解除确切目标路由阻塞、配置内容审核独立别名（保持fact_checker等不变）、刷新全部预览及参数，再获得用户新授权；之后才可显式retry-task并导入匹配第4次的独立许可。不得复制旧DeepSeek草稿。
单任务入口不运行整图，不自动调度上游/下游。超时、截断、JSON、Schema或证据失败均留响应（若已取得）、候选（若已解析）和收据后停，不自动重试或备用。
若网关在解析/Schema处即拒绝，可能没有candidate-output.json，仍保存原HTTP响应；不补造合格候选。

## 本轮专项及必要回归

相关10组离线测试226通过、0失败、0跳过，121.78秒；结果见[tests.json](tests.json)。
新增8项覆盖成功、坏JSON、Schema缺字段、错误引文、非法verified升级、截断、读取超时，以及旧DeepSeek许可失效。
同时运行既有Sonnet两岗映射、Chat预算/限时、collaboration、usage_recovery、agent_runtime/registry、gateway及downstream_preview。
测试进程禁止外部socket，只用MockTransport和本机延迟服务，不产生模型请求。
开发首跑有1项候选留存断言错误：Schema失败发生在网关校验阶段，只有HTTP响应而无运行时候选。按实际分层修正测试断言后回归全部通过；没有放宽生产校验或伪造候选。
本轮未重跑全量或Node/vendor，历史全量及失败记录保留，不累计为本轮数量。

## 后续阶段门槛

只有未来一次完整Claude响应通过所有原校验，才登记正式content-review.json，并继续核对C阶段剩余验收清单，形成阶段报告。
当前无正式审核报告，C整体验收未完成；历史Node/vendor失败和Codex临时夹具阻塞仍按各自报告保留，不因本轮离线通过而消除。
本轮完成可离线进行的检查及阻塞预览后停止，独立路由迁移未完成，不进入D。
