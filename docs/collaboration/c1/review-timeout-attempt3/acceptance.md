# DeepSeek第3次审核：单次授权执行，截断后停止

2026-12-03（Asia/Shanghai）；基线master `71e4698`；原C阶段项目 `39f058e1af684dc993da664c228b3684`。

## 执行前核对

工作区干净，HEAD为71e46982bf90eda381da00b4648e8af68419322b；原项目总尝试7、内容审核2，无重复尝试。
先重新运行离线准备，再将完整生成的preview.json与仓库docs/collaboration/c1/review-timeout/preview.json逐字段比较，完全一致。
原项目状态证据哈希也与71e4698记录一致；[预检记录](preflight.json)保留原签名及模型/输入绑定。

| 绑定项 | 核对值 |
| --- | --- |
| 执行范围 | 仅content_reviewer，第3次尝试，max_calls=1，single_task |
| 实际模型 / 中转 / 协议 | deepseek-v4.1-flash / relay_5cac7f40 / Chat |
| 输出请求参数 | max_tokens=4096 |
| 单次读取 / 外层模型执行 | 180秒 / 240秒；connect/write/pool仍为原60秒 |
| 输入签名 | 32bc23203690c2643dd8d1344d61ad51653fe0ece21369ad376462a516dc8144 |
| 输入与依赖 | brief、facts、evidence、script.json及narration.md/storyboard.json依赖的版本和哈希均与原预览一致 |

收到用户这次明确授权后，按原流程retry-task登记新尝试意图、导入本次独立许可，随后只运行：

```powershell
.venv\Scripts\python.exe -m trendflow production run 39f058e1af684dc993da664c228b3684 --task content_reviewer --once
```

retry-task只是本次显式授权的状态准备，没有触发模型；retry_transient仅允许这一独立尝试绕过旧瞬态不可用缓存，不会自动重试。
实际执行前再次核对当前预览、未新增尝试、已导入的独立许可以及上游完成状态，全部匹配。

## 唯一真实调用结果

尝试ID `2d68ca3b515f46d89e3c860476b1eb0b`；第3次审核，calls_started=1，约**50.563秒**。
提交前request-parameters.json确认model=deepseek-v4.1-flash、max_tokens=4096、read_timeout=180、task_timeout=240、checked_before_submission=true；attempt.json记录相同参数及失败状态。

已取得HTTP 200响应，但choices[0].finish_reason=**length**。原完整性门禁返回MODEL_REQUEST_FAILED / incomplete_response。
这次没有触发network_timeout或AGENT_TIMEOUT；因为约50.56秒即返回，不足以证明放宽读取限时已解决历史超时，历史具体原因仍按原报告记unknown。

| 验收层 | 结果 |
| --- | --- |
| 供应商响应取得 | 是，HTTP 200；原正文16430字节，已留存本地 |
| 生成完整性 | 失败：finish_reason=length |
| JSON Schema校验 | 未进入；不修补或手工补全文本 |
| 原事实/证据/引用校验 | 未进入，不宣称通过 |
| 正式审核报告 | 未登记，任务failed，artifact_ids为空 |

本轮没有放宽原Schema、内容/引用校验、截断门禁或Token规则；失败后没有重试、增加Token、切换模型或重跑上游。

## 用量、费用与证据

- 本轮仅DeepSeek真实调用1次，其余模型0；媒体上传0、自动重试0、备用切换0、开场/文稿/分镜重跑0。
- 供应商报告输入9143 Token，输出4096，总计13239；缓存命中8960为输入明细，不能另加一次。报告推理Token3560为输出明细，不能另加一次。
- 实际费用、报价及缓存折扣均**unknown**，无外部账单查询；失败可能计费，不按0计。4096只是请求参数，不是金额上限。
- C阶段累计8次真实请求，已报告输入小计38696、输出小计13027；另有2次历史超时Token未知，所有实际金额未知。小计不是完整账单。
- 原始供应商响应、请求参数、attempt/result收据和events均保留原工作区；各文件SHA256及响应正文SHA256见[验收证据摘要](verification.json)。只推送安全元数据，不推送原始响应正文、凭据、运行日志或数据库。
- 完整性门禁在网关解析阶段即拒绝，因此没有生成original-response.json或candidate-output.json；原HTTP响应已由provider-response.json提前保留。此证据缺口不补造为合格候选。

## 保留状态与停止

已离线核对所有旧尝试记录和旧工作区文件哈希均未变；旧事件和许可保留，上游任务及全部既有产物记录完全相同。
冻结script.json/narration.md和正式5镜storyboard.json继续保持原版本1及原哈希，开场完成状态和人工确认未改。
供应商默认60秒、原逻辑任务120秒/2048均未改变；180/240/4096只用于本次独立许可。
本轮没有业务代码修改，未额外运行回归或付费测试；之前离线196项及9项记录保留，不冒充本轮真实审核通过。
内容审核未通过，C整体验收未完成。此次许可已消费，留证后停止，不再调用外部模型、不进入D。
