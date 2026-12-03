# Sonnet用户换渠道后的单次复测：仍503，停止

2026-12-03（Asia/Shanghai）；基线master b6c2a808544b89b40e4dae427d0f7b3a7c8671a1。
用户表示已改渠道并要求“请求sonnet试试”，本轮仅重新授权并执行claude_sonnet_55一次，其余模型、生产任务均未调用。

## 配置与隔离夹具

实际请求claude-sonnet-5-5 / relay_d067fbed / Anthropic Messages，供应商启用、本地凭据存在、prompt_json=true、无fallback。
与上一轮全量复验相比，非密钥模型/供应商配置指纹完全相同；不能据此证明渠道已发生可见配置变化，也不能排除密钥分组或服务端号池改变。未读取、导出或记录密钥值。
沿用上一轮独立合成Alpha内容审核夹具及原content_reviewer Schema、提示词和事实/逐字证据校验，不读取Ada生产任务作为输入。
请求max_tokens=4096、供应商原读取限时60秒、独立任务120秒；仅一次、不自动重试、不换模型、不切备用、不上传媒体。
使用原Windows网关和Credential Manager，观察写隔离Registry，不修改生产模型状态、配置或认证。

## 实际结果

- calls_started=1，约4.422秒，HTTP **503** / **upstream_no_available_accounts**，宿主状态unavailable。
- 请求ID `15cd9f96-6628-4454-b279-736539c00d10`；供应商没有回报实际执行模型ID，没有审核JSON或可验证完整文本。
- 请求参数收据确认model=claude-sonnet-5-5、max_tokens=4096；未在传输错误后补造输出。
- Schema及事实/证据校验未进入，无合格审核产物、无正式生产报告。旧503和DeepSeek失败记录均保留。
- 实际输入/输出Token及费用**unknown**，不记0；没有查询账单，输出参数不是费用上限。
- 原始HTTP响应、参数、失败收据与事件保留本地；[脱敏证据](verification.json)记录哈希、请求ID、配置指纹和不变性断言，不推送原始响应正文或凭据。

## 保留及停止

模型、供应商、网关观察、agents、生产配置、WSL设置的文件哈希在本次测试前后一致；原项目任务、产物、许可、事件和旧工作区哈希完全相同，生产尝试仍8。
本轮其他模型0、媒体0、自动重试0、备用0；没有业务代码变更或新增回归测试，上一轮Python/Node结果仍按原报告保留。
单次失败后停止，未启动原生产审核、不进入D；后续再次请求需要新的明确指令。
