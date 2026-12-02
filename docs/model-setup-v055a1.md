# V0.5.5-A.1 中文模型配置与真实联调

本阶段只配置真实供应商、模型和能力验收，不进入 V0.5.5-B。
现有 Codex、认证、WSL2、MiniMax 与生产工作流保留。

## 一键启动

双击项目根目录的 **配置AI模型.bat**。脚本自动进入项目目录、启用 UTF-8 并使用已有 `.venv`。
也可在项目终端运行：

```powershell
./.venv/Scripts/python.exe -m trendflow model-setup
```

缺依赖时使用 `pip install -e '.[gateway,production]'`；本次没有下载其他应用的登录信息。
密钥必须在向导调用的隐藏提示中输入，只写入 Windows Credential Manager。
禁止将密钥发到聊天、放进 Base URL、JSON/YAML 或截图。
终端无法隐藏输入时会拒绝录入，不会降级为明文回显。

Windows 隐藏输入已显式支持 Ctrl+V 粘贴，粘贴内容不回显。
如果旧版出现 `invalid_stored_credential_reenter` 或输入密钥后模型目录返回纯文本 400，
请关闭旧窗口，重新运行带 `Paste Fix` 标题的向导，进入“修改或删除配置 → 供应商 → 更新隐藏凭据”重填。
旧版标准 getpass 在部分 Windows 控制台会把 Ctrl+V 本身保存为控制字符；新版在写入与发送前均拒绝控制字符。

YuCloud 的 [官方模型目录文档](https://yucloud.zhixu-ai.cn/api-docs#models)
指定 `GET https://yucloud.zhixu-ai.cn/v1/models` 和 Bearer 认证。
可用模型依赖密钥所属分组；选择 Gemini 模型本身不代表应选 Gemini Native 协议。
模型列表读取不调用推理，获取成功仍不能证明模型推理可用。

## 推荐操作顺序

1. 选“添加中转站”，输入服务商名称、Base URL，逐项选择协议、认证方式。
   供应商内部 ID 自动生成，可添加多个中转站。已有 YuCloud 可填用户确认的实际地址；
   不假设任何历史中转站现在仍可调用。
2. 选择隐藏输入 API Key。凭据属于本供应商，模型默认共享；更新或删除模型不会删除凭据。
3. 可获取模型列表。这里只请求模型列表，不做收费推理或协议探测。
   获取失败可返回主菜单选“选择/手动添加实际模型”，直接输入用户确认的真实 Model ID。
4. 分别为 Claude、Gemini、GPT、DeepSeek 配置以下别名。
   发现列表中的模型名只供选择，用户必须结合供应商说明核对其真实身份。
   选择正确协议；同中转站不同模型可以使用不同协议。

| 稳定别名 | 用途 | 配置方式 |
|---|---|---|
| claude_director | Claude 导演 | 选择实际 Claude Model ID 与协议 |
| gemini_writer | Gemini 文本 | 选择实际 Gemini Model ID 与协议 |
| gpt_planner | GPT 规划 | 选择实际 GPT Model ID 与协议 |
| deepseek_reviewer | DeepSeek 审核 | 选择实际 DeepSeek Model ID 与协议 |
| gemini_media | 可选 Gemini 媒体 | 可以选择独立官方供应商或真实支持媒体的中转站 |
| existing_codex | 保留现有 Codex | 内置的现有执行器绑定；不要添加 HTTP 模型或编造 Model ID |

`existing_codex` 由可信宿主在已有连接后传入 `AgentRouter(registry, existing_executor=原执行器)`。
包装层只委托原有 run/interrupt，不启动新登录流程、不调整权限或改生产系统的默认路由。
没有运行时信息时实际 Codex Model ID 保持 unknown，不猜测其默认模型。

5. 选“单项连接及文本测试”，选一个模型和一个能力。也可选“依次测试”，
   此时依然会在每一项前单独询问，没有“一次确认测试所有模型”的隐式授权。
6. 查看结果与报告；失败时先检查供应商、协议、最终端点、实际模型 ID，
   不会自动更换模型/中转站或自动重试。

“修改或删除配置”可更新服务商名称、Base URL、认证协议、模型 ID、协议及完整端点；
可启停供应商、更新隐藏凭据。供应商仍被模型引用时拒绝删除。删除配置保留共享凭据。
更复杂的自定义映射、模型级凭据覆盖仍可复用原 `provider/model add/edit` 命令，
参见 [通用网关教程](model-gateway.md)。

## 文本真实测试与授权

每一项均展示：供应商、实际模型 ID、协议、最终地址、预计 **1 次**推理、输出 Token 上限、
是否上传媒体和预期结果。只有精确输入 **同意** 才发送本项请求。
回车、其他文字或取消均不发送请求。费用未知时明确说明，输入与媒体 Token 也计费。

| 测试 | 验证内容 | 输出 Token 上限 |
|---|---|---|
| 普通文本 | 小算术，独立核对预期答案 | 64 |
| 多轮 | 随机代码在三条对话中保留 | 64 |
| System Prompt | 服从 system 中的随机代码指令 | 64 |
| 结构化 JSON | 必须符合 Schema，answer 为整数 7 | 128 |
| 流式 | 文本答案正确且收到完整流式结束 | 64 |

结构化模式区分原生 Schema 与显式配置的提示词 JSON 加本地校验，报告 `schema_mode/json_mode`。
不会用提示词 JSON 通过冒充原生 Schema 通过。
较强推理模型可能因为这个最小预算无法完成，此时记录失败而非自动增加预算或重试。
超时、断线或取消后即使没有完整结果，也可能已消耗供应商额度，必须核查后再自行重测。

## 短媒体专项测试

选择“生成合法短媒体夹具”，全部在本地生成，没有付费 TTS、模型请求或上传：

- 图片：256×256 纯红色 PNG，预期识别 red。
- 音频：Windows 本地 SAPI 合成 “The number is seven.”，预期听到 7。
- 完整视频：320×240、10fps、4 秒 MP4，前 2 秒红色、后 2 秒蓝色，
  **含上述实际语音音轨**。视频理解要同时识别颜色顺序与录音中的数字。
- 时间戳测试：完整 MP4 输入，蓝色事件时间约 2 秒（容差 0.75 秒），同时必须识别语音数字。

媒体路径：`reports/model-gateway-v055a1/fixtures/`。先查看图片、试听 WAV、播放 MP4，
确认夹具实际内容与预期相符后再授权。每份夹具有 SHA-256，内容变更后拒绝沿用原预期。
本地语音 API 按 [Microsoft SAPI 文档](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ms722562%28v%3Dvs.85%29) 使用。

在“多模态专项测试”选实际模型接入实例，逐项确认。每次计划展示要上传的本地路径、MIME、
字节数与哈希；输入“同意”同时授权这份具体媒体的上传与一次推理。
测试不抽帧替代完整视频，不用纯色图片推断录音内容，不在提示词中提供答案。

Gemini Native 使用 inlineData 上传完整文件。其他协议按已实现原生能力构造输入；
文本中转站若只有 Chat 而无完整视频结构，会直接标记 unsupported，不上传、不收费。
音频接口能否真实接受 WAV，以授权实测为准；模型名字叫 Gemini 不代表具备该能力。
需要独立媒体供应商时重复“添加中转站”，将 `gemini_media` 绑定到其实际 Model ID。
尚未测试的能力保持未测试；服务商错误与答案不符分别保留诊断，不能笼统当作通过。

## 报告与状态

每项先保存 in_progress 再发送请求，结束后立即保存脱敏响应、Token、耗时、验证结论和诊断。
报告位于 `reports/model-gateway-v055a1/report.md` 与 `report.json`，原始分项记录在 `runs/`。
生成的媒体和联调报告默认被 Git 忽略；不会改变之前的 V0.5.5-A 模拟验收记录。

| 状态 | 含义 |
|---|---|
| not_configured | 没有实际接入配置，或缺凭据 |
| configured_untested / not_tested | 已配置但没有该项授权实测 |
| unauthorized | 用户未授权此项，未发送请求 |
| unsupported | 适配器、显式能力配置或供应商明确报告不支持 |
| disabled | 供应商已禁用 |
| passed | 本次真实请求完成且独立预期核对通过 |
| failed_expectation | 请求完成，内容未通过预期核对 |
| failed | 网络、上游、流式或响应结构错误 |
| interrupted / in_progress | 已发出但结果中断或未知，可能已计费 |

报告仅用当前供应商/模型配置指纹匹配的真实记录填写矩阵；历史记录保留但不认证新配置。
模拟测试记录不进入真实矩阵。所有响应在显示/保存前清除当前凭据和常见密钥格式。
供应商不返回 Token 或金额时为 unknown/null；Token 汇总只累计已报告值，另列缺失用量的调用数。
费用无法从供应商账单获得时保持 unknown，不按模型名称猜测单价。

查看状态不会做推理。也可仅生成报告：

```powershell
./.venv/Scripts/python.exe -c "from trendflow.gateway import Registry; from trendflow.gateway.live import generate_report; generate_report(Registry('config'),'reports/model-gateway-v055a1')"
```

## 本阶段边界

历史 Node vendor 的 ENAMETOOLONG、符号链接 EPERM、章节夹具页面 404 记录保留在
[V0.5.5-A 验收记录](gateway-acceptance/acceptance.md)，本次不修改旧工具测试以隐藏问题。
不运行新的 Codex 任务或 MiniMax 付费配音来冒充网关连接验证。
实际供应商尚未配置/逐项授权时，本阶段真实验收仍待用户本地操作，不能宣称完成。
真实验收完成后停留在 A.1，V0.5.5-B 需要用户另外确认。
