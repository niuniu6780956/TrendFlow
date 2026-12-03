# V0.5.5-C.1 离线复核与单次重试准备

日期：2026-12-03。基线：master / 8226400。当前阶段仍为C，不进入D。
工作区起点与用户提供的基线一致，无覆盖其他未提交进展。

## 一、历史失败及证据缺口

原production_id为 `39f058e1af684dc993da664c228b3684`，逻辑task_id为 `head_writer`，
失败attempt_id及原AgentRuntime task_id均为 `6a8f629fafa041f49ea4c26250785c95`，主编剧第2次尝试。
实际模型 `gemini-4-neon`，供应商 `relay_ee414b79`，协议Gemini Native，输出参数1024，任务时限120秒。
错误 `NARRATION_SCRIPT_MISMATCH`；报告输入2162、输出1958 Token、74.61秒，实际费用unknown。

现场只有attempt.json、result.json、events.jsonl，没有原响应或candidate-output.json。
从历史代码路径可知曾通过Schema后进入逐字校验，但不能据此重建正文或声称已复现具体差异。
段落ID、JSON原文、Markdown原文、首个差异位置、字符、标点/空格/换行及顺序差异全部unknown。
没有修改旧收据、旧模型响应或数据库任务状态。

安全证据：[历史复盘JSON](writer-c1-replay.json)。旧收据SHA256为
`baee0c9521b3e2d4a5876c52105ec6712cfa8e9f59e0da714d2ee4cdca9c817f`，
结果SHA256为 `659d164c0f73a141e5fb38d13e36a28b0313033a5414486fa9005c671f3f4383`。

## 二、双稿同步与留存修复

- 现有提示明确唯一口播正文、按顺序用单个真实换行同步两份文件，禁止Markdown独自润色或附加标题。
- 正式规则仍是 `"\n".join(segment["text"] for segment in segments).strip() == narration.strip()`。
  原有首尾strip行为保留；没有新增忽略标点、内部空格、换行、字符或顺序的容错。
- 新增只读writer_diff用于定位差异，不改写输入。正反夹具及其内容不被当作真实历史响应。
- 安全候选移到Schema检查前保存；新增供应商原响应的任务局部观察钩子，在网关解析前留存可取得的响应正文及哈希。
  调用者未安装钩子时不采集；普通Result另留原始公共输出，不获取私有推理。
- 秘密检测先于内容落盘。敏感、非UTF-8或超过大小限制的响应仅保存哈希、长度和缺失原因，不冒充完整留存。
  Schema或语义失败都不发布正式产物；候选始终标为unvalidated，不能直接成为交接输入。

没有放宽Schema或交付契约，没有静默修正文稿，也没有改真实任务为completed。

## 三、单次执行及协作安全

新增真实存在的CLI：`production run <ID> --task head_writer --once`，两参数必须成对使用。
此入口复用原AgentRuntime及调度器的事务预留、项目锁、输入检查、授权及产物发布，不执行LangGraph的后续调度。
成功或失败后立即返回；不运行其他已授权任务，不产生自动重试。

单次授权新增execution_scope和inputs_signature，绑定项目、任务、尝试号、模型/供应商/协议指纹、
角色/提示词哈希、实际输入和依赖产物的ID/哈希、输出参数及超时。
普通run不能消费单任务授权，其他岗位不能借用；单次授权占用由原SQLite唯一键和短事务保护。
收据在请求提交前落盘；崩溃后interrupted，不自动重提；旧尝试不覆盖。
单次入口遇超额按本轮标准失败、保留真实用量且不发布产物，即使项目历史政策为record_only。

Mock源产物禁止注册到真实项目；Mock Runtime禁止运行真实项目。所有测试使用临时项目，
原真实生产项目的状态、产物、确认、授权、事件及收据文件在预览前后保持一致。
完整证据摘要见[state-check.json](state-check.json)。

## 四、离线测试

首轮定向范围：主编剧正反例、AgentRuntime、原专业契约、协作调度，120 passed，78.28秒，失败/跳过均0。
中间完整Python回归：508 passed，142.76秒，失败/跳过均0，开启真实Chrome和FFmpeg本地渲染，不调用模型。
随后网关原始响应留存新增用例及网关回归：112 passed，22.00秒，失败/跳过均0。
最终全量：509 passed，142.04秒，0失败、0跳过，覆盖本轮最后代码及原有Python测试，开启本地Chrome/FFmpeg渲染。
日志为logs/writer-c1-final.txt，JUnit为本地.temp/writer-c1-final.xml。
安全测试汇总见[test-results.json](test-results.json)。以上测试有重叠，不能相加。

覆盖逐字相同、多段顺序、单字/标点/内部空格/换行差异、遗漏/倒序/额外润色、空文稿、非法事实引用、
Schema缺字段、失败不发布、Schema失败时原响应/候选留存、单次成功后下游仍不调用、
普通run无法消费单次授权、崩溃后不重提、无授权零请求、输入篡改、预览不改状态、Mock与真实隔离、超额不发布。
精确20秒采用原任务brief和现有契约夹具；预估口播长度并非实测配音时长。
历史Node vendor的ENAMETOOLONG、EPERM及章节夹具404仍保留，不称为已修复。

## 五、当前真实状态

| 岗位 | 状态 | 本轮调用 |
|---|---|---|
| GPT开场 | completed且用户已确认，版本及哈希保持 | 0 |
| Gemini主编剧 | failed，NARRATION_SCRIPT_MISMATCH，无正式文稿 | 0 |
| GPT分镜 | blocked_input，等待真实合格文稿及冻结确认 | 0 |
| DeepSeek审核 | blocked_input，等待真实合格文稿与依赖 | 0 |

已确认hook-plan.json：artifact_id `6df64086d02d482cb2588643ccc786e5`，版本1，
SHA256 `e3211d7ff33ed828901ce3058ed99722f9cae241c71dbed95e3a712a4cf40ffb`。
hook-options.json为版本1，SHA256 `d598a95cfd6f95df309e3b572bebd1c8ee2480dca28c60627d87a4e1966ebe37`。
没有重新生成、解冻或覆盖开场。

## 六、下一次授权预览（不是授权）

本地完整文件：reports/collaboration/gemini-writer-retry-preview.json、同名.md，
及gemini-writer-single-grant.draft.json。仓库安全副本：[完整预览](gemini-writer-retry-preview.json)。

原项目/原逻辑任务，第3次尝试；实际执行UUID由宿主在事务预留时独立生成，预览不预留或消费它。
实际模型gemini-4-neon、原供应商与Gemini Native不变；输入产物ID、版本和哈希均在预览列明。
提示词哈希 `75a192d3edeeed17d4f46fc6680a50bcc690f3e4b626d8ca53133c7dd881f608`。
最多1次、输出参数1024、供应商等待110秒、任务120秒；输入Token估计unknown，另列本地上下文UTF-8字节界限供检查，非计费估算。
输出预估0至请求参数1024；供应商可能报告超额，参数不是绝对费用上限。
价格、价格依据、预计费用及上次实际费用均unknown；没有外查价格。
超时或校验失败仍可能收费。媒体、GPT、DeepSeek、Claude、MiniMax、新Codex子执行器调用均0，自动重试/备用切换均0。

**仅供下一轮获得明确授权后执行，本轮未执行：**

```powershell
.venv\Scripts\python.exe -m tools.prepare_writer_retry
.venv\Scripts\python.exe -m trendflow production retry-task 39f058e1af684dc993da664c228b3684 head_writer --reason "用户新授权：仅主编剧单次真实重试"
.venv\Scripts\python.exe -m trendflow production approve 39f058e1af684dc993da664c228b3684 --grant-file reports/collaboration/gemini-writer-single-grant.draft.json
.venv\Scripts\python.exe -m trendflow production run 39f058e1af684dc993da664c228b3684 --task head_writer --once
```

执行前预览及配置有变化须重新核对；不要使用普通production run继续整图。
本轮没有写新授权，没有准备重试状态，没有调用approve、retry-task或run。

## 七、未来真实通过与失败标准

只有真实完整Gemini响应、实际模型匹配、两稿Schema及原逐字校验通过、主题与20秒任务专业要求符合、
事实/数字/证据一致且无未经核实的新事实，实际文件与哈希有效、完整登记且任务completed、请求最多1次、
无切换及下游自动执行，才算本次真实文稿通过。不能仅凭自动引用检查证明没有新增事实，仍需核对正文及必要审核。

网络、供应商、完整性、Schema、双稿一致性、证据、任务约束、模型匹配、用量、发布或计费不明确任一异常即停止。
保留可取得的安全原响应、候选、独立收据、实际错误、用量与unknown费用；不改写失败文本，不自动重试或切换。

## 八、门槛与停止点

Gate 1离线验证 → Gate 2用户新授权 → Gate 3真实合格文稿 → Gate 4下游输入/版本/预算预览 →
Gate 5另行授权GPT分镜及DeepSeek审核（不擅改原DAG强行并行） → Gate 6 C真实协作验收。
本轮只完成Gate 1和Gate 2的预览，不执行Gate 2授权或任何真实重试。
Gemini一次成功也不代表整个C完成。后续必要验收与用户确认后才能考虑D。

## 九、本轮统计与同步

外部模型调用0、付费调用/重试0、媒体上传0、MiniMax0、新Codex子执行器0。
GitHub网络操作只用于按用户要求推送代码与核对私有仓库，不是模型调用。
更新根STATUS.md，提交本轮相关代码、测试和本目录安全摘要；原始候选、运行日志、数据库与本机配置仅留本地。
最终提交及远端核对结果由完成后的回复提供。
