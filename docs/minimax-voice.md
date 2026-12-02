# MiniMax 国内站配音接入

MiniMax 是新增的独立配音提供方。业务接口、WSL2 文件隔离、Codex App Server 和原视频渲染器保持不变。旧视频不会因默认提供方切换被修改。

## 本机配置

运行 `.venv/Scripts/python.exe -m trendflow minimax-setup`，在本机遮蔽输入国内站 API Key，点击“验证并加载音色”，自行选择音色或填写 Voice ID，再点击“保存并切换”。验证只调用音色查询接口，没有语音合成。Key 保存到 Windows 凭据管理器独立条目 `TrendFlow/MiniMax/API-Key`，不进入聊天、项目 JSON、任务文件或 Codex 沙箱。

非交互环境可通过 `MINIMAX_API_KEY` 注入密钥；不要把它写进命令行或版本库。音色与模型可用 `MINIMAX_VOICE_ID`、`MINIMAX_MODEL`；非秘密本地配置是已忽略的 `minimax-settings.json`。系统 Voice ID 包含空格/括号时必须完整保留。

配置窗口保存后，新 `Settings()` 和 CLI 默认选 MiniMax。已有任务采用原保存设置；不会偷偷替换历史音频。模型初始为 `speech-2.8-hd`，也可在窗口或 `--voice-model` 选择支持的模型。是否享有免费额度由用户账户决定，不能把内置音色等同免费API；自定义音色可能有首次使用费用。

## 有界试听和生产

```powershell
$env:PYTHONPATH=(Get-Location).Path
# 只查看非秘密配置，不生成、不扣额度：
.venv/Scripts/python.exe tools/verify_minimax.py
# 明确执行一次不超过100字符的试听；不自动重试，原音频缓存复用：
.venv/Scripts/python.exe tools/verify_minimax.py --synthesize
# 正式任务，默认最多2000输入字符；可自行收紧：
.venv/Scripts/python.exe -m trendflow --voice minimax --allow-paid-voice --voice-character-budget 300 create '为什么 GPU 比 CPU 更适合训练 AI？' --duration 45 --wait
```

`--allow-paid-voice` 是允许语音API消耗的本地开关，包括可能消耗免费额度的请求，不代表购买套餐。没有 Key、音色或消耗授权时明确失败，不自动切换 ElevenLabs/Edge。

## 真实时间轴、缓存和预算

使用官方国内站 `https://api.minimax.cn/v1/t2a_v2`，Bearer 鉴权，非流式 hex 音频，`subtitle_enable=true`、`subtitle_type=word`。取回服务端 JSON 字幕，只使用实际词/句边界（毫秒换秒），不按字符数估时。若词级数据缺标点则保留真实句级时间戳并标明粒度，不伪造逐字时间。

音频解码为48kHz PCM测量实际时长后才排分镜。返回字幕文本与原稿不一致时停止字幕生成；口播过长时明确失败，不截断、加速或付费重生。

缓存键包含提供方、地区、模型、音色、文本和语速。计费POST前以目录锁串行预留字符预算；失败预留仍计入本地预算，禁止盲目重试。若音频成功但字幕下载失败，保留原音频，下次仅尝试取回字幕，不再请求合成。字幕下载只允许官方HTTPS域名，不携带API Key、不跟随重定向。

记录 MiniMax `extra_info.usage_characters`、可能的 `usage_voice_count`、trace ID和缓存命中。没有假设不存在的余额接口，也不伪造金额或免费额度；实际余额变化需在控制台核对。调用异常仅返回安全分类/状态码，不输出服务端错误体或鉴权头。

## 官方依据

- [同步语音合成](https://platform.minimax.cn/docs/api-reference/speech-t2a-http)
- [查询可用音色](https://platform.minimax.cn/docs/api-reference/voice-management-get)
- [系统音色列表](https://platform.minimax.cn/docs/faq/system-voice-id)

协议、缓存、预算、鉴权隔离、错误处理与时间轴有离线模拟测试；模拟测试不等同真实API验收。真实试听以 `output/MiniMax-试听/` 下的音频和实测报告为准。配置缺失时不得声称已合成成功。

## 本机真实验收（2026-12-01）

用户在本机输入国内站Key并自行保存 `male-qn-jingying`（精英青年男声）/ `speech-2.8-hd`。官方音色查询成功，返回327个音色；新任务默认提供方已切为MiniMax。

实际提交22字符“CPU 负责组织流程，GPU 并行推进计算。”一次，官方 `usage_characters=34`，返回语音4.086729秒及真实词级时间戳。音频完整解码、组装统一时间轴、两段字幕全文及边界检查通过。未进行人工耳机听感验收。

首次字幕下载因官方响应返回阿里云存储地址而被拦截。仅加入响应中这个精确bucket `minimax-algeng-chat-tts.oss-cn-wulanchabu.aliyuncs.com`，未开放其它阿里云bucket，也未改变Codex沙箱。保留原音频后只下载字幕，没有再次合成。恢复步骤命中缓存，不能把它的“本次新请求0”误写成整轮无消费：本轮总合成请求1、官方计费字符34，金额未通过接口获取。

证据：`logs/minimax-setup/live-acceptance.json`；试听及时间轴/字幕在 `output/MiniMax-试听/854b53f9b24a/`。旧39秒成片未换音重渲；本次验收范围是MiniMax接入和短试听。
