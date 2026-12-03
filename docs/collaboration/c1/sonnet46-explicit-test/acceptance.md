# 用户明确指定Sonnet 4.6的单次隔离验收

2026-12-03（Asia/Shanghai）；基线55bf218。用户在5.5请求结束后明确指令“直接请求4.6”，据此仅对4.6新增一次授权测试，不是自动重试。

- 使用用户本机已有deepseek_reviewer兼容别名：**claude-sonnet-4-6 / relay_d067fbed / Anthropic Messages**，Credential Manager原认证不变，无fallback。
- 仅在内存中的隔离content_reviewer夹具上选择该现有路由，正式agents.yaml和claude_sonnet_55绑定未改；没有把4.6冒充5.5或将新调用记为原Ada生产审核。
- 请求参数收据明确记录model=**claude-sonnet-4-6**、max_tokens=4096、checked_before_submission=true；读取限时60秒，独立任务120秒。
- 唯一请求约**1.344秒**返回HTTP **503 / upstream_no_available_accounts**，请求ID `3f840f8d-b97e-4d0a-ad62-1f37b042b84f`。
- 无供应商回报执行模型ID、无审核JSON，完整性/Schema/证据验收未完成；未发布正式报告。请求用量及金额unknown，不记0。
- 本次没有自动重试、备用、媒体、其他模型调用。旧5.5失败原样保留；本次明确授权的4.6请求与之前5.5请求分别计数，不混淆为一项或隐藏重复。
- 响应、参数和收据保留本地；[脱敏结果与哈希](verification.json)证明请求模型、失败原因及不变性。
- 配置和原生产证据哈希前后一致，生产尝试仍8；没有永久改角色、网关观察或生产任务。无业务代码修改及新增回归，停止等待后续指令，不进入D。
