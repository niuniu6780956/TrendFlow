# V0.5.5-C.4 路由与 Gemini 多模态验收

## 2026-12-03 真实重测

基线 `45998d2`。本轮实际完成三次独立尝试。下表仅列本轮真实执行。基线的图片与视频画面回放仍单列为历史离线证据。[脱敏收据、响应和素材哈希](live-retest-results.json)

| 测试 | 耗时 | 真实结果 | 供应商回报用量 | 费用 |
| --- | ---: | --- | --- | --- |
| Codex 单文件，`gpt-6.1-sol` | 90.109 秒 | 创建 1 线程、1 回合。外层 90 秒到期，隔离工作区中未找到 `proof.json`，验收失败。 | 未回报 | 未知 |
| 独立音频，256 输出参数 | 22.812 秒 | HTTP 502，`INTERNAL / Upstream service temporarily unavailable`。无答案可执行 Schema、固定数字或时间戳校验。 | 未回报 | 未知 |
| 音画联合，512 输出参数 | 21.610 秒 | HTTP 200、STOP。返回模型 ID 为 `gemini-4-neon`，原 Schema 与全部固定答案通过。 | 输入 2,067，候选输出 74，思考 10，合计 2,151 | 未知 |

**Codex。** 重新生成的文件探针预览与基线一致。本机配置文件及 WSL2 沙箱策略哈希匹配，工作区、旁白目录、只读技能路径检查通过。沿用原 App Server 和认证。该线程的本地会话记录为 `turn_aborted / interrupted`，本次收据记录 `TimeoutError`。超时前的内部路由原因未知。文件专项到此停止。

**Gemini。** 重新生成的预览与基线逐字段比较，唯一差异为读取限时从 110 秒改为 60 秒。两次请求各自启用 90 秒外层限时，在发送前检查 HTTP 客户端的实际读取限时和序列化请求体哈希。保留 `gemini_media`、`gemini-4-neon`、`relay_ee414b79` 和 Gemini Native。完整 WAV 为 192,044 字节，带音轨完整 MP4 为 21,648 字节。两个 POST 均观察到请求体发送完成，合计 2 次上传。独立音频的 HTTP 502 出现在读取限时之前。中转站内部原因和该笔账单均未知。[修正后的调用预览](media-retest-preview.json)

音频固定答案为口播 7、高音 3.0 秒、两次低音 4.0 和 4.2 秒、连续静音起点 4.3 秒，各时间允许偏差 ±0.5 秒。音画联合的固定答案为口播 7，口播时左侧红圆，单响时右侧蓝方块，双响时中央绿三角，实答全部匹配。联合项的原 Schema 校验事件对应关系，未要求数值时间戳。

原始媒体响应和执行凭据留在本机，仓库收录脱敏收据。生产项目快照、模型配置、能力门禁和 C.3 原始媒体响应哈希核对一致。离线运行 `test_codex_routing_c4.py` 和 `test_gemini_structured_c4.py`，28 项通过（17.55 秒）。本轮没有重试或后续模型任务。

## 基线前的离线诊断与预览

2026-12-03（Asia/Shanghai），master基线9cc8cee9dc6fa58a85bdee63b4f94d137db53d2d。
本轮新增模型请求0、媒体上传0、新Codex线程0；Sonnet排查仍暂停，不跑上游、内容审核或D阶段。

## Codex路由专项

读取C.3自有App Server会话与20条宿主事件，原线程/回合已创建，10条error元数据及最终task_complete均保留；最终错误为workspace routing discovery timed out。
这发生在挂载/线程创建之后，不能再归因于原缺少narration目录；也不能仅凭错误文字断言远程服务一定故障。

离线核对现有官方SDK0.169.1：WSL启动--cd与thread_start.cwd均为同一linux_path映射，模型仍gpt-6.1-sol。
SDK线程创建传入原deny_all许可及同一沙箱策略，turn沿用线程模型；测试确认失败时只发一次start/turn，不自动重试。
当前只读WSL检查确认原cwd、narration父目录、只读技能文件存在；:root deny、工作区write、skill read和网络disabled保持原状，认证和App Server启动代码未改。

一次后续只读WSL检查曾超过20秒，最后再次检查通过；没有用修改权限或拉长等待规避。目录/映射检查不等于完整路由复现。

| 可能来源 | 结论 |
| --- | --- |
| 原临时夹具挂载缺陷 | C.3已修复并真实越过线程创建，原证据保留 |
| 当前本地工作区/启动环境 | 静态参数和最终路径检查通过，但发生过一次只读检查超时；是否影响路由为unknown |
| SDK问题 | 未发现离线参数序列化错误；服务端会话也记录相同超时，不能据此证明或排除SDK缺陷，根因unknown |
| 远程服务/工作区路由 | 没有远程跟踪或本轮真实请求，内部根因unknown |

最小修复是可观测性：新增明确workspace_routing错误类别，并在新的HOST_EXECUTION_FAILED收据保留安全类别，不抛出包含路径/密钥的完整异常文本；不回写旧收据，也没有改认证、模型、网络或WSL策略。
[路由诊断证据](codex-diagnosis.json)记录SDK/路径检查、原会话哈希及unknown边界。

### 最小文件任务预览：未授权

[完整预览](codex-file-preview.json)：现有gpt-6.1-sol、官方App Server/ChatGPT登录/WSL2；新隔离工作区最多1线程、1回合。
仅生成proof.json，精确内容`{"acceptance":"C4_FILE_ONLY","sum":5}`，读取并返回C4_FILE_ONLY_OK，宿主核对文件和文本。
建议输出1024 Token，现有SDK不能硬限制；外层90秒、原握手45秒，费用unknown。预览中的本地路径检查通过只表示可准备试验，不证明远程路由已恢复。
超时先中断仍活动的回合再取消本地等待，离线验证该顺序；不自动重试，不启动6秒动画、合成或QA。
只有实际文件生成通过后，才单独准备并授权后续6秒动画和两岗任务，不复用C.3未使用次数。

已实现有授权校验的一次性入口（本轮仅运行--help和离线拒绝授权测试）：

```powershell
.venv\Scripts\python.exe -m tools.run_c4_codex_probe --authorization-file reports/c4/codex-file-authorization.NEW.json
```

授权文件本轮不生成；新授权须包含authorized=true、精确本地预览SHA256及max_turns=1，模型/配置或路径预检有变即停止，reservation防重复启动。

## Gemini受控结构化输出兼容

新增gemini_json，仅用于Gemini协议且请求本就带Schema的响应路径；不改变Claude/Chat等协议，不修改原响应text。
允许单一完整JSON，或仅一个完整json/JSON围栏（前后可为空白）。不拼接正文、不搜取“看起来像JSON”的片段。
拒绝围栏外额外文字、多重JSON/多个块、非法语言围栏、缺失闭合、重复键、NaN/Infinity及数值溢出；有1MB边界。
协议终止状态检查仍先执行，MAX_TOKENS等截断即拒绝；解包后继续原jsonschema.validate，根结构和字段仍由原Schema约束。
原AgentRuntime事实、引用、专业校验继续执行，测试中错误引文、非法verified升级和缺失字段仍失败，无产物发布；原审核Schema及validation.py未改。

### 历史真实响应的离线回放

| C.3原响应 | 原结果 | 新解析链离线回放 | 真实请求 |
| --- | --- | --- | ---: |
| 图片位置图 | HTTP200/STOP，围栏JSON触发原严格映射失败 | 同一原HTTP正文经MockTransport进入新网关，原Schema和固定图形答案均通过，原text不变 | 0 |
| 完整视频画面 | HTTP200/STOP，围栏JSON触发原严格映射失败 | 同一原HTTP正文，原Schema及颜色/形状/位置/文字顺序均通过，原text不变 | 0 |

[回放记录](gemini-replay.json)分别保存原失败、旧收据哈希和新离线结果；旧响应、失败收据及生产状态未改。回放的Token来自C.3历史响应，不计为本轮新增用量；本地回放耗时另列，不冒充供应商耗时。
这是历史回放，不是新增严格端到端真实验收，也没有自动解除生产音频/视频能力门禁。

## 音频与音画联合诊断及最小预览

旧独立音频HTTP502正文为Upstream service temporarily unavailable / INTERNAL，只有上游失败证据，不能证明MIME错误或永久不支持。
原WAV为6秒、16kHz、单声道、16位PCM，audio/wav；检查文件头/帧数和实际样本，inlineData base64逐字节等于完整原文件。
实际最后非零样本约4.3秒，修正原5秒“静音起点”描述；5—6秒确实静音，旧502不补判通过。[音频诊断](audio-diagnosis.json)保留原错误与文件哈希。

旧联合回答对上circle/square/triangle的声音关系，但漏掉颜色；新提示和Schema将speech/single_beep/double_beep分别改为必填color、shape、position对象，保留spoken_number，不接受只写形状字符串。
已知答案仍来自原红圆左/蓝方右/绿三角中和固定声音时间线，原素材不重生成、不抽帧。

[最小媒体重测预览](media-retest-preview.json)，未授权：

| 项目 | 次数 | 请求输出参数 | 上传 |
| --- | ---: | ---: | --- |
| 独立音频 | 最多1 | 256 Token | 原6秒WAV，192044字节 |
| 音画联合 | 最多1 | 512 Token | 原6秒完整H264+AAC MP4，21648字节 |

仍为gemini_media / gemini-4-neon / relay_ee414b79 / Gemini Native，max2次/合计768输出参数，当前读取60秒、候选单项总限时90秒；费用和输入/媒体Tokenunknown，参数不是账单上限。
使用原完整文件inlineData，不切模型/供应商，无重试/备用；一项失败不自动重复。完整响应须经过新围栏边界、原Schema和固定答案/0.5秒容差检查。
两项优先于再测图片/视频；本轮不将图片/视频新增真实调用夹带进授权范围。如需全新严格端到端图片/视频复验，另列次数和预算再授权。
请求JSON仅写入忽略的本地reports/c4，不含可直接执行的许可。预览不构成授权；生产门禁、音乐导演/剪辑导演/音画审核员的原绑定及状态保持不变。

## 专项测试、环境事件与停止

- 相关回归最终209通过、0失败、0跳过，167.14秒。网关、岗位运行时/契约、旧审核停止机制、SDK/WSL及媒体答案覆盖；测试进程禁止外部socket，仅Mock/本机服务。
- 最终解析/最小探针专项37通过、0失败、0跳过，17.49秒，含新增的超时中断顺序和只读WSL超时unknown处理；与209重叠，不相加。
- 首轮208通过、1项夹具复制ENOSPC失败，如实保留。后续有约13GB空闲且同样复制成功，失败项单独1通过4.81秒；具体原因unknown，没有删除目录或放宽断言。[环境事件](environment-events.json)记录该事件及一次WSL只读检查超时。
- 未重跑已通过的C.3 Node106/Python551完整套件，它们是9cc8cee历史基线，不是本轮新增结果。Node/vendor无改动，无无关重构。
- 全部绑定/配置、原生产任务/许可/事件/冻结文稿/正式五镜/DeepSeek与Claude历史失败及C.3媒体/Codex原收据哈希保持一致，生产尝试仍8；见[不变性证明](preservation.json)。

以上离线诊断截至 `45998d2`，当时两项媒体测试及文件探针均待授权。本文首节记录了随后获得授权的三项真实结果。
