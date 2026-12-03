# DeepSeek精简JSON与本次4096参数单次执行

2026-12-03；基线b0de7a9；仅处理content_reviewer。

## 先前失败离线核对

先前尝试faf8631abf8c4b519285abc1d33a7e97的原始供应商响应中finish_reason=length；持久收据请求参数2048，报告输出2048。
先前请求未留HTTP请求正文，参数依据为原收据和匹配的适配器配置；旧响应、收据及用量均未改。

## 本次最小修复与参数证明

只收紧输出形式：直接精简JSON、无推理前言、每条fact_id恰好一次；所有顶层/报告/claims/issues字段及逐字证据要求不变。
输出Schema及引用/事实验证规则与b0de7a9完全一致，未减少审核项或把source_claim升级为verified。
通过一次性授权的attempt_output_budget=4096覆盖本次请求；角色和任务默认参数均未提高，原任务output_budget仍2048。
离线序列化演练及MockTransport验证max_tokens=4096；真实提交前参数钩子再次校验并保存request-parameters.json，
其中model=deepseek-v4.1-flash、max_tokens=4096且checked_before_submission=true。不保存密钥或提示正文。
实际执行收据max_output_tokens也为4096。参数不是账单金额上限。

## 单次真实结果

尝试ID：3d848f12690b409db6cc08fa1b664133，主任务第2次尝试，本轮仅1次。

模型deepseek-v4.1-flash、供应商relay_5cac7f40、Chat协议均保持不变。
约61.14秒network_timeout，任务blocked_model。供应商等待仍为60秒、任务上限120秒，未擅自更改超时配置。
没有取得响应，因而无可验证的原始响应或候选、无完整Schema/证据验收结论，不登记正式审核报告。
参数证明、独立尝试收据、事件和结果保留本地。Token用量及实际费用均unknown，不按0计，也不补造响应。

## 测试、保留与停止

相关离线回归93通过、0失败、0跳过（165.04秒），包含单次覆盖不改默认值、真实序列化字段检查、角色上限及禁止重复消费。
没有再跑完整套件，不与历史数量相加。日志logs/review-4096-offline.txt仅在本地。
本轮DeepSeek1次，其余模型/开场/文稿/分镜重跑0、媒体0、自动重试0。
冻结文稿、已恢复的正式分镜、用户确认和旧失败收据均未改；这些既有产物继续通过，审核本次未通过。
失败后停止，不调整其他项目，不换模型，不进入D。STATUS和本记录随提交推送。
