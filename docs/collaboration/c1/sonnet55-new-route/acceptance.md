# 用户新配Sonnet 5.5路由：一次请求返回HTTP520

2026-12-03（Asia/Shanghai）；基线master d0e7b5e。用户表示已换Sonnet 5.5并授权再请求一次。

本地新增改动仍位于兼容别名deepseek_reviewer：实际Model ID为**claude-sonnet-5.5**（小数点形式），供应商**relay_b155e108**，Anthropic Messages，Windows Credential Manager凭据存在、prompt_json=true、无备用。
专用别名claude_sonnet_55仍指向原claude-sonnet-5-5 / relay_d067fbed，本次没有调用旧专用路由。
按用户选择的新模型ID原样出站，没有把5.5改写成5-5，也没有擅自改变正式两岗绑定。请求前已向用户说明本次使用的新配置。

## 单次结果

- 只在内存中的隔离content_reviewer合成Alpha夹具选择兼容别名，沿用原Schema/事实及逐字证据校验，不读取Ada生产稿作为输入。
- 参数收据确认model=**claude-sonnet-5.5**、max_tokens=4096、checked_before_submission=true；原默认读取限时60秒，独立任务120秒。
- calls_started=1，约**10.953秒**，HTTP **520 / http_error**。不是先前503，不武断归因于具体模型或供应商内部环节。
- 响应为7364字节HTML页，标题“teamsoclo.site | 520: Web server is returning an unknown error”；无供应商回报模型ID，无审核JSON，Schema/证据校验未进入，无正式报告。
- 实际Token与费用unknown，失败可能计费，不记0。没有自动重试、换模型、备用、媒体或其他模型调用。
- 原始响应、参数、收据和事件留本地，[脱敏证据](verification.json)只记录哈希和错误元数据。整理助手曾假定正文为JSON，因实际HTML抛解析错误；随后仅离线读取已留存证据补全报告，没有第二次请求，也没有将此报告错误替代真实HTTP520。

## 保留与停止

本机模型/供应商配置与请求前复制到隔离Registry的快照逐字段一致；原网关历史观察、agents、生产/WSL配置哈希均与之前记录一致。
原项目证据哈希保持不变，生产尝试仍8。正式claude_sonnet_55、两岗绑定和claude_director未被本轮修改。
旧5.5及4.6的503记录保留。本轮无业务代码修改和新增回归，失败后停止，不进入D。
