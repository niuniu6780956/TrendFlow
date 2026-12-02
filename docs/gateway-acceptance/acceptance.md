# V0.5.5-A 验收记录

日期：2026-12-02（Asia/Shanghai）。本次实现新增独立网关，未修改原 Codex 执行器、
WSL2 运行时、MiniMax 和生产工作流。未开发 24 岗位系统、Web UI 或新纪录片。

## 网关模拟验收

`python -m pytest tests/test_gateway.py -q`：**92 passed**。

覆盖 httpx MockTransport 与真实本机 HTTP 模拟服务器；后者经过实际 socket，
服务端仍为测试夹具，绝不是商业供应商真实验收。

| 验收内容 | 结果及边界 |
|---|---|
| Chat / Responses / Anthropic / Gemini / Custom | 五类协议非流式请求与解析通过 |
| GPT / Claude / Gemini / DeepSeek / 未知名称 | 离线验证名称不影响显式协议；非真实模型连接 |
| Codex | 包装器委托原 run/interrupt 通过；原 App Server/WSL 测试随全量回归通过 |
| Bearer / x-api-key / x-goog-api-key / query / custom header / none | 离线通过 |
| YuCloud 根 URL、v1、完整端点及尾斜杠 | 地址构造离线通过，未访问 YuCloud |
| 自定义前缀、Gemini 版本路径、显式 endpoint | 离线通过 |
| 供应商与模型分离、独立协议覆盖、凭据共享 | 离线通过；删模型不删凭据，引用检查通过 |
| CC Switch 非敏感导入、配置导出、CLI CRUD | 离线通过；忽略密钥和私有登录信息 |
| 四类 SSE | 分段传输、结束标志、异常断线、部分输出通过；异常不产生 completed |
| 结构化 Schema / 提示词 JSON | 协议映射与本地校验通过，非法结果失败 |
| 工具请求、参数流、结果回传 | 协议独立解析通过；不执行任何工具 |
| 多模态 | 原生媒体结构、上传授权、图像不能冒充视频、独立夹具校验通过 |
| 安全诊断 | 400/401/403/404/429/500/502/503、上游无账号、DNS/TLS/超时、重定向、请求 ID 密钥回显脱敏通过 |
| 探测与路由 | 显式预算、缓存、配置协议不被改写、无隐式备用切换、取消通过 |

网关测试日志：`logs/gateway-v055-python-tests.txt` 包含全量 Python 结果。

## 原视频生产系统回归

启用真实渲染后运行：

```powershell
$env:TRENDFLOW_TEST_RENDER='1'
./.venv/Scripts/python.exe -m pytest -q --tb=short
```

**284 passed in 37.18s**，无跳过。包含网关 92 项及原 Python 回归 192 项，
真实 Chrome + FFmpeg 渲染使用本地测试场景和合成测试音频，没有付费模型、TTS 或媒体上传。
这验证渲染链路，不表示真实新片生产或创作质量验收。

## 附加旧版 Node 工具检查

广泛运行 `vendor/motion-showreel-audio/scripts/test/*.test.mjs`，未全部通过：

1. 首次默认环境缺少 PATH 中的 ffmpeg、sh 和可解析的 Playwright。
2. 使用项目已有 ffmpeg、Git sh 和运行时 Playwright 重试，编辑器中有两项失败；
   单独运行 `editor-model.test.mjs` 复现为 **2 pass / 2 fail**。
3. 一个测试将约 40 KB 内容直接作为 `node -e` 参数，在 Windows 抛 `ENAMETOOLONG`；
   另一个测试创建目录符号链接，Windows 返回 `EPERM`。
4. 广泛检查随后在章节测试出现页面 404 并持续等待 READY，已终止该测试进程树，
   不将其计为完成或通过，也未修改旧工具代码以掩盖失败。

日志分别为 `logs/gateway-v055-vendor-tests-configured.txt` 和
`logs/gateway-v055-vendor-editor-tests.txt`。本次新增网关与这些 vendor 测试无调用关系。
因此不能宣称所有历史 Node 工具均已回归通过。

## 真实接口验收

当前 `config/providers.yaml` 和 `config/models.yaml` 均为空。
Claude、Gemini、GPT、DeepSeek、YuCloud 均 **未配置**；没有真实模型 ID、凭据或收费测试授权。
外部供应商网络请求、收费推理和媒体上传次数均为 **0**。
当前网关没有读取旧项目、其他应用或历史 Agent Studio 的密钥。

真实连接报告见 `connections.json`，能力矩阵见 `capabilities.md`；均由
`python -m tools.gateway_report` 基于本地配置生成，不用示例模型或模拟响应填充供应商结果。

## 待完成验收与实现边界

- 需用户配置真实供应商与模型，分别授权推理/媒体上传后验证实际兼容性；
  YuCloud 的四个端点是否可用，只能由当前授权实测确定。
- 真实图片、音频、完整视频、时间戳理解均 unknown；已有独立夹具入口，
  不能从 HTTP 成功或文本回答推断媒体理解正确。
- 文件大小、音视频时长上限 unknown，尚未提供自动容量探测器。
- Claude/Gemini SDK/CLI 提供受信宿主注入接口，尚未提供可直接启动其 CLI 的具体执行器；
  不从配置执行命令，也不读取这些应用的私有登录凭据。
- Custom 当前限非流式文本和受控映射；不支持的能力明确报错。
- 结构化流式模式明确拒绝，使用非流式 Schema 校验入口。
- 费用若供应商未返回则为 unknown/null；不依据模型名称猜测价格。
- 本次未进行真实 Codex 会话或 MiniMax 付费配音调用。

以上边界不应被解释为完整真实接口验收已经完成。
