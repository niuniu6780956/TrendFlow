# C.6 内容审核恢复

基线 9af9f28。用户选择 GPT 后，仅内容审核员切换为 GPT 家族、独立别名 gpt_content_reviewer；本机模型配置复制既有 gpt_planner 的完整路由、认证引用及参数。fact_checker 保留 claude_sonnet_55，其余 22 岗和 gpt_planner 共享配置不变。审核 Schema、提示词、证据和完整性规则未变。

## 本次唯一真实检查

原 Sonnet 路由为 claude-sonnet-5-5 / relay_d067fbed / Anthropic Messages。本地配置启用，凭据可读取。按新授权请求一次最小 JSON，输出参数 128，读取 60 秒、外层 120 秒。返回 HTTP503 / upstream_no_available_accounts，耗时 3.375 秒。实际用量未返回，金额未知。未重试，未执行生产审核、上传媒体或调用其他模型。原始响应仅保留本地 reports/collaboration/c6。

## 候选证据和选择

| 候选 | 配置及历史证据 | 本次状态 |
| --- | --- | --- |
| gpt-5.6-sol | relay_08f53a09 / Chat，当前指纹有文本、JSON Schema 历史成功 | 用户选择用于审核；尚未发起本轮请求 |
| gemini-4-neon | relay_ee414b79 / Native，文本、JSON 历史成功 | 未选择，未新测 |
| claude-opus-5-5 | relay_b155e108 / Anthropic，文本历史成功 | 未选择，未新测 |
| claude-sonnet-5.5 | 兼容别名 deepseek_reviewer，Anthropic，缺少成功状态 | 不等同于目标 ID，未选择 |

历史成功不保证当前渠道可用。

## GPT 单次生产审核预览

[机器可读预览](gpt-review-preview.json)。这是新授权候选，尚未创建执行许可。

- 原 Ada 项目，content_reviewer 第 4 次尝试；历史三次 DeepSeek 失败保留。仅执行此任务，最多一次，无重试或备用。
- gpt_content_reviewer → gpt-5.6-sol / relay_08f53a09 / OpenAI Chat Completions；实际出站 max_tokens=2048、response_format=json_schema；供应商读取60秒、任务120秒。
- 输入为正式 brief、facts、evidence、冻结 script.json 和 narration.md，以及正式五镜 storyboard.json，均 v1。版本、哈希、依赖、角色和模型指纹见 JSON。原正式双稿与五镜重新验证，Schema 哈希与 C.2 一致。
- 输入 Token 和费用未知。输出参数不是账单上限，失败或超时也可能计费。
- 授权后重新比对完整预览，先显式 retry-task，再导入只绑定第4次尝试的一次性许可，最后使用 preview 中的单任务 --once 命令。不得先重置任务或复用旧许可。
- 完整响应通过原 JSON、Schema、事实、证据引用及完整性校验后方可登记正式报告。失败保留候选与收据，停止。正式报告产生前不准备可执行的下游许可。

当前本机独立别名未提交，其他开发者需通过本地向导配置该别名对应路由。公开注册表只提交岗位别名，不提交真实供应商配置或凭据。

Codex 网络恢复暂停，桥接和历史证据保留，未进入 D。

## 相关回归

本轮岗位配置变更后检查注册表、契约、下游预览及历史 Anthropic 证据门禁。首次当前配置子集 59通过、1项旧默认家族断言失败；调整夹具和历史协议显式绑定后扩展集合71通过、1项仍旧的角色家族映射失败。将默认映射同步为用户选择的GPT后，该项单独1通过。所有原断言保留，历史Anthropic契约仍通过临时Sonnet绑定验证。

## 获准后的第4次审核结果

用户新授权后，重新生成预览并逐字节比对一致；原任务仍3次尝试。显式 retry-task 后预览与许可一致，经现有 production run --task content_reviewer --once 执行。只调用1次。gpt-5.6-sol / relay_08f53a09 / Chat，max_tokens=2048，耗时58.297秒，输入5189、输出845 Token，金额未知。

结果 failed，原语义校验报 CLAIMS_NOT_REVIEWED_EXACTLY_ONCE。输入事实ID为 F1、F2，模型返回 C-F2、C-F1，与登记事实不匹配。未修改候选ID、降低校验或登记正式报告。正式审核产物数0；原始响应、请求参数、候选、事件和失败收据保留本机，其哈希见 [脱敏结果](gpt-review-result.json)。上游双稿与五镜哈希仍一致。

停止本次授权。后续若修订提示以强调原 claim_id 必须逐字沿用，需离线核对原契约并另获一次授权；本轮没有自动重试或下游执行。机器预览是执行前的历史快照，不是可复用许可。
