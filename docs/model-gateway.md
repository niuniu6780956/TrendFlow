# TrendFlow V0.5.5-A 通用模型网关

本阶段新增 `trendflow/gateway`，业务层使用 `AgentRouter.provider(本地别名)`。
原生产工作流继续使用现有 Codex 执行器；MiniMax、App Server、SDK 启动、认证和 WSL2 权限策略均未改写。
不包含 24 岗位、协作工作流或 Web UI。

## 安装和配置

```powershell
./.venv/Scripts/python.exe -m pip install -e '.[gateway]'
./.venv/Scripts/python.exe -m trendflow provider list
./.venv/Scripts/python.exe -m trendflow model list
```

供应商和模型分别存放在 `config/providers.yaml`、`config/models.yaml`，初始均为空。
保存格式为 JSON（合法 YAML 子集），导入采用 `yaml.safe_load`；禁止代码、秘密字段和静态认证头。
配置单写者管理；两个文件各自原子替换，不承诺多进程事务。

供应商示意文件 `relay.json`（这里没有真实模型或密钥）：

```json
{
  "id": "yucloud",
  "alias": "我的 YuCloud",
  "base_url": "https://yucloud.zhixu-ai.cn/v1",
  "protocol": "chat",
  "auth": {"mode": "bearer"},
  "timeout": 60
}
```

```powershell
./.venv/Scripts/python.exe -m trendflow provider add relay.json
./.venv/Scripts/python.exe -m trendflow provider credential yucloud
./.venv/Scripts/python.exe -m trendflow provider discover yucloud
```

`credential` 使用隐藏输入，写入 Windows Credential Manager 的 `TrendFlow/Gateway/<provider-id>`。
发现接口是 GET，不进行推理；其结果始终标记 `untested`，不会自动添加收费模型。
发现不成功时可手动添加用户确认的真实模型 ID。不要把下面的占位符当作可调用模型：

```json
{
  "alias": "gemini_text",
  "model_id": "REPLACE_WITH_USER_CONFIRMED_REAL_ID",
  "provider": "yucloud",
  "protocol": "chat",
  "chat_token_field": "max_tokens",
  "declared": {"text": true, "video": false}
}
```

```powershell
./.venv/Scripts/python.exe -m trendflow model add model.json
./.venv/Scripts/python.exe -m trendflow model doctor gemini_text
# 以下显式授权一次付费推理；须先确认服务商价格。
./.venv/Scripts/python.exe -m trendflow model test gemini_text --allow-paid
./.venv/Scripts/python.exe -m trendflow model test gemini_text --stream --allow-paid
./.venv/Scripts/python.exe -m trendflow provider test yucloud --model-alias gemini_text --allow-paid
```

模型可覆盖 `protocol`、`auth`、`endpoint`、`stream_endpoint` 和 `credential_ref`。
`model credential <alias>` 写入其覆盖凭据引用；未配置引用时使用共享供应商凭据。
同一实际模型 ID 可创建多个本地别名，例如文本走 Chat、媒体走 Gemini Native。
协议永远不由模型名推断；`fallback` 只保存意向，本阶段不执行备用切换。

`provider/model edit FILE` 使用完整非敏感对象替换；`remove ID` 删除配置并保留凭据。
删除仍被模型引用的供应商会失败。`export DIRECTORY` 导出两份非敏感配置，不导出凭据或连接历史。
`provider import-cc-switch FILE` 支持 JSON 的 `providers` 映射/数组，以及常见
`settingsConfig.env` 中的 BASE_URL，只投影 ID、别名、URL 和显式协议。
其中的任何密钥、登录状态和其他设置均忽略；导入后需通过 `credential` 重新授权。
不声称支持 CC Switch 所有版本的内部存储格式。

## 协议与安全边界

| 协议配置值 | 文本/流式 | 结构化 | 工具 | 原生媒体请求格式 |
|---|---|---|---|---|
| chat | Chat Completions 独立 SSE | JSON Schema | 增量参数、完成、结果回传 | image_url、input_audio |
| responses | Responses 独立 SSE | text.format JSON Schema | 增量参数、完成、function_call_output | input_image、input_file |
| anthropic | Messages 原生 blocks/SSE/system | 显式 prompt_json + 本地校验 | tool_use/tool_result、增量 JSON | image、document |
| gemini | contents/parts、原生 SSE | responseJsonSchema | functionCall/functionResponse | inlineData、fileData，含真实音视频 |
| custom | 非流式受控字段映射 | 不声明原生支持 | 不支持 | 不支持 |

这些是适配器可表达的能力，不是供应商能力承诺。请求中的媒体块使用所选协议的原生格式；
不将其他协议的媒体块静默透传，不把图片抽帧当成完整音视频理解。
Gemini 当前接收完整 functionCall，不伪造该接口未提供的工具参数 delta。
普通文本接口没有 Shell、文件访问和工具执行权限；网关只解析工具调用，由宿主明确选择是否执行。

`Request` 支持多轮 messages、system、tools、schema、max_tokens、temperature 和受控 parameters。
供应商专用参数白名单见 `adapters.PARAMETERS`，未知参数明确失败。
Chat 默认发送 `max_completion_tokens`，旧兼容接口可显式选择 `chat_token_field: max_tokens`。
不支持原生结构化输出时，显式设置 `prompt_json: true`，返回内容必须通过本地 JSON Schema 校验。
流式 Schema 验证目前明确拒绝，请使用非流式 `generate_structured`。

支持认证模式 `bearer`、`x-api-key`、`x-goog-api-key`、`query`、`header`、`none`。
`header` 模式用 `header` 设置安全认证头名、`prefix` 设置前缀，头值只从凭据库读取。
`query` 模式默认查询名 `key`。Anthropic 可使用 Bearer，必要版本头默认 `2023-06-01`，
可在供应商 headers 明确覆盖。禁止在 URL、配置和静态 headers 存密钥。
HTTPS 为默认要求，本机模拟服务可用 HTTP。所有重定向均拒绝，避免泄露认证。
默认不使用系统代理环境变量；需要代理的宿主应显式提供受信任 transport。

根地址、版本地址、完整已知端点均会规范化，并保留自定义前缀。
原生 Gemini 默认 `/v1beta/models/{id}:generateContent`，流式使用 `streamGenerateContent?alt=sse`。
可用 `endpoint`、`stream_endpoint`、`discovery_endpoint` 覆盖完整地址；流式自定义覆盖必须明确填写正确路径。
配置 URL 不允许查询参数；认证查询参数由 transport 安全添加。

Custom 必须指定 endpoint；custom 对象仅允许：

```json
{
  "request_fields": {"model": "engine", "messages": "conversation", "max_tokens": "limit"},
  "response_text_path": "answer.text",
  "discovery_list_path": "data",
  "discovery_id_field": "id"
}
```

映射来源限于 model/messages/max_tokens/system，目标为简单字段名，读取路径为点路径。
没有 eval、模板求值、脚本、任意参数透传或自定义流式解析。

## 协议与能力专项验证

Manual 是正常模式。Auto 只能通过显式候选列表和最多 5 次请求预算启动：

```powershell
./.venv/Scripts/python.exe -m trendflow model detect-protocol gemini_text --candidates gemini chat --max-requests 2 --allow-paid
```

候选顺序由用户指定，可参考 GPT responses/chat、Claude anthropic/chat、Gemini gemini/chat、DeepSeek chat。
每协议最多一次请求，没有隐式重试。结果按完整供应商/模型配置及协议缓存，不改变模型协议。
配置完整 endpoint 时拒绝 Auto，避免对同一强制端点假探测；手动创建不同接入实例。
更改凭据会使观察与探测缓存失效。配置更改通过指纹自动失效。

```powershell
./.venv/Scripts/python.exe -m trendflow model capabilities gemini_text
./.venv/Scripts/python.exe -m trendflow model verify-capability gemini_media fixture.json --allow-paid --allow-media
```

fixture 包含 `capability`、`request`、`expected_contains`。媒体必须是真实媒体块，
工具测试必须含 tools，多轮必须有至少三条消息，system 和 Schema 也必须有对应实际输入。
示意（`data` 必须替换为真实已授权的音频 Base64；期望词应来自人工已知的夹具内容）：

```json
{
  "capability": "audio",
  "request": {
    "messages": [{"role": "user", "content": [
      {"text": "转录这段录音"},
      {"inlineData": {"mimeType": "audio/wav", "data": "REPLACE_WITH_ACTUAL_BASE64"}}
    ]}]
  },
  "expected_contains": ["人工已知的录音内容"]
}
```

分别为 images/audio/video/video_timestamps 建立独立真实夹具；时间戳测试同时核对时间与事件。
专项校验采用已知内容包含匹配，记录夹具哈希和验证方法；它不等于全面感知质量评估。
仅收到 HTTP 成功、文本回答或发现模型，不会将媒体理解标为通过。
文件大小上限、音视频时长上限仍为 unknown，当前没有自动容量探测器；
需要真实凭据、授权上传及逐次有界样本验证后才能报告，不能从模型名称或声明推断。

所有普通推理需 `allow_paid=True`，媒体还需 `allow_media=True`。
timeout 必须大于 0 且不超过 600 秒，默认 60 秒；自动重试次数为 0。
usage 含输入/输出/缓存 token、耗时；未返回 token 和费用记 null（unknown），不推算虚假费用。
错误诊断区分状态码并结合响应识别 quota、model missing 和 No available accounts，
DNS/TLS/超时/流式中断单独分类。保存固定脱敏摘要、状态码、安全请求 ID 和建议，不保存响应正文。
流式必须有协议成功结束信号且正常读到 EOF 才发 completed；中断只保留部分事件并发 error。

## 现有执行器与 SDK/CLI 扩展

`CodexProvider(existing_executor)` 包装已由宿主连接并授权的现有执行器，
仅委托 run/interrupt，不改登录、不启动其他执行器、不修改 WSL2 和文件权限。
`AgentRouter(bindings={"codex": wrapper})` 可注入这类实例。
`AuthorizedSDKProvider` 是合法 SDK/CLI 的宿主注入接口；宿主提供实现 ModelProvider 的适配对象，
网关不读取其他应用私有凭据，不接受配置文件中的程序路径或 Shell 命令。
本次没有新增可直接启动 Claude/Gemini CLI 的执行器，也没有将它们标为真实验收通过。

## 验收与报告

```powershell
./.venv/Scripts/python.exe -m pytest tests/test_gateway.py -q
$env:TRENDFLOW_TEST_RENDER='1'
./.venv/Scripts/python.exe -m pytest -q
./.venv/Scripts/python.exe -m tools.gateway_report
```

报告生成器只读本地配置/历史，不调用供应商。输出 `docs/gateway-acceptance/connections.json`
和 `capabilities.md`。默认空配置，所有外部供应商均未配置，真实推理验收未执行。
模拟服务器、真实本机 HTTP 连接和真实商业服务必须分别报告。
验收记录及已知边界见 `gateway-acceptance/acceptance.md`。

## 官方协议核验来源

实现时查阅（2026-12-02）：

- [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
- [OpenAI Responses 创建](https://developers.openai.com/api/reference/python/resources/responses/methods/create)
- [OpenAI Responses 流事件](https://developers.openai.com/api/reference/resources/responses/streaming-events)
- [Anthropic Messages](https://platform.claude.com/docs/en/api/messages) 和 [流事件](https://platform.claude.com/docs/en/build-with-claude/streaming)
- [Gemini generateContent](https://ai.google.dev/api/generate-content) 和 [模型列表](https://ai.google.dev/api/models)

中转站实际协议以授权实测为准；本次未对 YuCloud 发起任何网络请求。
