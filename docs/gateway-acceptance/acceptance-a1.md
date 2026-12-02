# V0.5.5-A.1 联调准备与验收状态

日期：2026-12-02（Asia/Shanghai）。状态：**配置工具与本地验证完成，真实联调等待用户本地配置和逐项授权**。

## 交互式配置工具

- 新增根目录 `配置AI模型.bat`，UTF-8、CRLF、项目内 Python 环境，一键启动中文终端向导。
- 等效命令：`python -m trendflow model-setup`。
- 复用 `gateway.cli.run` 的 provider/model 配置、发现、修改、删除、凭据管理和能力查询。
- 可添加多个中转站，同一中转站下模型协议独立覆盖；发现失败可手动填写实际 Model ID。
- 稳定别名在实际模型配置后建立，不预填示例 ID。`existing_codex` 为受信原执行器的运行时绑定。
- 每个真实测试独立显示 1 次调用、输出 Token 上限、端点、实际 Model ID 与是否上传具体媒体；
  精确输入“同意”才调用。未启用自动协议探测或重试。

## 自动化回归

命令：

```powershell
$env:PYTHONUTF8='1'
$env:TRENDFLOW_TEST_RENDER='1'
./.venv/Scripts/python.exe -m pytest -q --tb=short
```

**313 passed in 38.21s，无跳过**。
其中原网关 92 项与新增向导/真实测试编排 29 项合计 121 项，全部为离线测试。
包含真实 Chrome + FFmpeg 渲染；没有真实供应商推理、付费 TTS 或媒体上传。
日志：`logs/gateway-v055a1-python-tests.txt`。

新增测试覆盖逐项授权、拒绝后零发送、准确调用次数、实际请求结构、响应独立核对、
流式完成、上游无账号与零自动重试、凭据回显脱敏、原生媒体结构、哈希变化拒绝、
不支持协议不上传、时间戳与音频同时核对、配置指纹变化后不复用旧验收、模拟证据不进入真实报告、
CLI 复用、共享凭据保护和 existing_codex 原执行器绑定。

## 真实本机媒体夹具

已使用 Windows 本地 SAPI、Pillow、FFmpeg 生成，不使用 MiniMax：

| 夹具 | 实际本机检查 |
|---|---|
| red.png | 256×256 红色 PNG，757 字节 |
| number-seven.wav | 约 1.879 秒，本地合成 “The number is seven.” |
| red-blue-with-speech.mp4 | 4 秒、320×240、10fps，含可解码且非空的实际音轨 |
| 画面位置核验 | 第 1 秒像素 RGB [255,0,0]；第 3 秒 [0,0,255] |

生成结果、哈希和本地检查保存在 `reports/model-gateway-v055a1/fixtures/`。
本机媒体核验不代表模型理解通过；上传前还应由用户查看和试听。

## 真实供应商验收

此记录生成时：供应商 **0**，实际模型 **0**，真实推理调用 **0**，媒体上传 **0**。
没有读取其他应用或历史 Agent Studio 的凭据。没有向用户聊天窗口索取 API Key。
已打开本地中文向导，密钥由用户隐藏输入 Windows Credential Manager。

动态报告：`reports/model-gateway-v055a1/report.md` / `report.json`。
其内容包括供应商、实际模型 ID、协议、文本与媒体矩阵、脱敏响应记录、Token/耗时、未知费用与已知问题。
claude_director、gemini_writer、gpt_planner、deepseek_reviewer 与可选 gemini_media
当前均未配置，不能被本记录标为验收通过。未来实际结果以本地动态报告为准。

## 原有能力与已知问题

- Codex App Server、WSL2、MiniMax 源文件及现有生产工作流未修改。
- 检查并测试原包装器 run/interrupt 委托，新增 existing_codex 运行时绑定；未进行真实新 Codex 任务。
- 历史 Node vendor 的 Windows ENAMETOOLONG、symlink EPERM 和章节夹具 404
  记录保留在 [上阶段记录](acceptance.md)，本次没有修改这些代码或将其重新标为通过。
- 供应商未返回的 Token、费用维持 unknown/null；中断请求可能已计费。
- 结构化结果区分提示词 JSON 与原生 Schema；短夹具通过不等于全面媒体质量评估。
- 真实联调完成前不得宣称 A.1 整体完成；完成后停止，V0.5.5-B 需另行确认。

[中文配置与联调教程](../model-setup-v055a1.md)
