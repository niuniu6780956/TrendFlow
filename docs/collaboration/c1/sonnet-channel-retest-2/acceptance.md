# Sonnet再次获授权后的单次复测：503

2026-12-03（Asia/Shanghai）；基线master 55bf218cf3551aa9ee5ab475c5820df7220816b8。
用户再次完成配置并要求请求，本轮获得新的单次授权；只请求claude_sonnet_55一次，不自动连续重试。

- 当前请求模型claude-sonnet-5-5，供应商relay_d067fbed，Anthropic Messages；原Windows Credential Manager认证、prompt_json=true，无备用。
- 非密钥配置指纹与上次完全相同。密钥内容不在指纹中，不能据此确定密钥分组/后台号池是否改变；不把用户表示改好渠道写成已验证的配置变更。
- 请求结束后的离线别名比较发现：用户改动的是兼容别名deepseek_reviewer，其模型现在为claude-sonnet-4-6；两个岗位使用的专用claude_sonnet_55仍为claude-sonnet-5-5。没有将4.6当成5.5请求，也没有擅自改变岗位绑定或再次发请求。此兼容别名是用户本轮开始前的已有配置，本轮未修改。
- 独立合成Alpha资料及原content_reviewer审核契约，与上一轮一致；max_tokens=4096、原读取60秒、隔离任务120秒。不操作Ada生产任务。
- 实际请求1次，约**1.297秒**，HTTP **503 / upstream_no_available_accounts**。请求ID `4eeb5732-59b2-4d5e-a0ca-733a64d490ee`。
- 无供应商回报的实际执行模型ID，无审核JSON或完整可验证输出；完整性、Schema及事实/证据验收未完成，未登记正式生产报告。
- Token实际用量及金额**unknown**，不按零计。失败响应、参数证明、收据和事件留本地，[脱敏证据](verification.json)仅记录结果、哈希与别名配置检查。
- 其他模型0、媒体0、备用0、自动重试0。原配置、网关历史观察、生产任务/许可/事件/旧收据和全部旧工作区哈希前后一致，生产尝试仍8。
- 本轮无业务代码修改、无新增回归；旧全量测试及历史503记录保留。本次请求结束后停止，不进入D。
