# 环境与 ElevenLabs 配置修复（2026-12-01）

## 重启后续装与实测

WSL 3.0.5 已生效，默认版本 2。Ubuntu 24.04 的在线安装入口返回 WININET_E_INVALID_SERVER_RESPONSE，改用微软官方分发清单中的 Canonical `.wsl` 镜像，按清单 SHA-256 校验后本地导入成功。Node LTS 24.23.0、FFmpeg、bubblewrap、Google Chrome 158 已安装。创建无 sudo 组权限的 `trendflow` 用户，在该专用分发配置中关闭 Windows interop 和 Windows PATH 继承；另外实测创作沙箱内 `/init` 及 Windows cmd.exe 均不可见，不依赖配置文字推断隔离生效。

设备码登录页面未能授权，已结束旧请求，改用官方标准浏览器 OAuth。用户完成授权后 Linux `codex login status` 返回 Logged in using ChatGPT。没有读取或复制 Windows Codex 凭据。

Codex 0.169.1 的单个可执行文件不含当前工具执行必需的 code-mode-host。首次真实模型工具测试明确报告该缺项；补充安装同一官方版本的辅助二进制并校验发布页 SHA-256 后，真实工具调用、Skill 读取、文件创建和反馈修改通过。增加运行时预检，缺辅助组件时不再启动模型任务。

实测证据：

- `logs/wsl-sandbox/report.json`：工作区可写、外部 canary 不可读、监督状态文件不可改、命令网络被阻止，全部通过。
- `logs/wsl-sandbox/app-server-handshake.json`：官方 Python SDK 经 stdio 连接 Linux App Server，实际报告 Unix/Linux。
- `logs/wsl-app-probe/report.json`：Skill 读取与文件创建、修改、关闭进程后同线程恢复全部通过。
- `logs/wsl-render-probe/bridge-report.json`：Linux 沙箱发出固定操作请求，Windows 原引擎实际生成测试视频；解码、帧数、尺寸、帧率、时长、音轨全部通过。

原引擎直接嵌套在完全断网的 Linux 命令沙箱内时，Chrome 的内部 setsockopt 被拒绝。没有放开文件读取或命令网络，也没有关闭 Chrome sandbox。新增只允许 stills/final 两个操作的文件队列桥接，由 Windows 监督进程调用固定且受保护的旧渲染引擎；无 shell、无任意命令参数。输出路径拒绝 symlink/junction 越界，旧请求在修改/重启时不重放。浏览器仅从当前项目的 src/assets/audio 加载素材，外部请求继续阻断。

`runtime-settings.json` 将通过验证的 WSL 设为默认环境；任务业务接口和 `trendflow/render.mjs` 保持不变。显式历史 Windows/MCP 任务可指定 `--environment windows`。WSL 不会因握手错误退回 Windows CLI。

新主题“量子点为什么发出不同颜色”实际创建并成功渲染：任务 `f5dba4c4f2524dcaa7ee9c54759ebe48`，1920×1080、30fps、8 秒、240 帧，含本地原创配乐，无新付费语音请求。首版通过全片解码和全部规格检查。此片的首次制作由主题和时长触发，具体视觉与动画源码由 Codex 自行设计、编写和调试。全新口播生产链尚未获得追加语音调用授权，本次不将它标成已经验收。

## 最终交付与验收范围

同一会话已接收清晰度修改反馈，实际生成第二版：能级间隔更早拉开，增加向下跃迁箭头，补齐“发光能量越高、颜色越蓝”的结尾。首版保留在 `out/revisions/revision-1.mp4`；新版为 `out/final.mp4`，文件 SHA-256 不同。监督服务确认 revision=2、state=succeeded。两个版本保留同一原始音轨，无额外 ElevenLabs 请求。

服务独立检查：全片解码、1920×1080、30fps、8.0 秒、240 帧、音轨、无持续黑帧、必备创作文件全部通过。额外技术记录为 −14.46 LUFS、−1.49 dBTP，确定性检查通过。独立审片仅检查抽帧，首轮三项清晰度问题复核均有改善；连续视听仍须用户终审，不声称主观质量等同参考成片。

完整回归：`TRENDFLOW_TEST_RENDER=1 python -m pytest -q`，37 passed。原渲染引擎 SHA-256 仍为 `C928F4B44A9913643BF2999A80DF07B484E4E28E19C39EA9A015C83245DF1F94`。实际验收证据在 `logs/wsl-acceptance.json`，含两个文件摘要、规格检查、线程 ID 和用量范围。

模型调用：gpt-6.1-sol，经官方 Python SDK / Linux App Server 0.169.1，使用用户官方登录的 ChatGPT 订阅。此次 WSL 修复诊断及视频任务已记录输入 2,555,011 tokens（其中缓存输入 2,434,176）、输出 11,787；一个被中断的线程没有回报用量，因此这不是所有调用的完整账单。未包含先前 Windows 测试或独立审片 Agent；没有据 token 推算货币金额。ElevenLabs 本阶段新增请求为 0，之前试听的额度消耗为 15。

便于打开的交付副本：`output/TrendFlow-Quantum-Dots-v2.mp4`、`output/TrendFlow-Quantum-Dots-v1.mp4`、`output/TrendFlow-Quantum-Dots-poster.png`。完整分镜、源码、素材、配乐和日志仍在原任务目录。

当前未解决/未验收范围：新口播与新视频的完整一键生成尚未获得追加付费调用授权；实际声音/运动观感未由用户终审；此处数据不构成科学内容的全部物理推导或商业发布许可判断。此前两项阻碍（原生 Windows 读取隔离、ElevenLabs Key/Voice ID 缺失）已分别以严格 WSL 执行环境和安全配置及真实试听解决。

## 重启前的配置与安装记录

ElevenLabs 配置已完成。API Key 保存在当前 Windows 用户的 Credential Manager `TrendFlow/ElevenLabs/API-Key`，不存入源码、工作空间或聊天。Voice ID 等非敏感参数保存在被 Git 忽略的 voice-settings.json。服务优先读取环境变量，缺失时由监督进程读取 Windows 安全凭据；Key 不传给 Codex。

首次保存失败来自 pywin32 接口的类型要求：CredWrite 在本机要求 CredentialBlob 为 Unicode 字符串，已修复原来的 bytes 参数，并以非敏感值实际验证了写入、读回和删除。新增回归测试覆盖这个错误。

账号免费额度 10,000。原 Lily Xu 音色属于 Voice Library，免费档 API 首次生成返回 HTTP 402，查询显示未使用额度。经用户明确授权后改为官方内置 Sarah（EXAVITQu4vr4xnSDxMaL），使用 eleven_multilingual_v2 成功合成用户授权的 19 字试听。没有升级套餐，没有自动重试失败请求。

实际音频：output/voice-preview/audio/narration.wav，实测 4.41179 秒。音频与时间戳检查：output/voice-preview/report.json、narration/timeline.json。该次 normalized alignment 是拼音字符时间戳，不能冒称是 19 个汉字逐字对齐。生产接口已改为优先保留原始 alignment，并同时保留 normalized_alignment 和来源标记。试听后复查，官方 character_count 从 0 增至 15，剩余额度计数 9,985 / 10,000；未报告货币金额。首次被拒绝的请求未扣额度。

这次授权仅覆盖试听，不代表批准后续无限制合成；allow_paid_voice 默认仍为 False。用户后续可通过命令行显式限定生成预算。含真实渲染回归在内的 30 项测试通过。

WSL：已下载微软官方 3.0.5 x64 MSI，校验发布方 SHA-256 和有效 Microsoft Corporation Authenticode 签名。管理员已批准安装，MSI 退出码 0。Microsoft-Windows-Subsystem-Linux 已从 Disabled 启用，VirtualMachinePlatform 原已启用。安装结果：logs/environment-setup/wsl-install.json。

历史节点：当时需要 Windows 重启；用户随后已经完成重启，后续结果见本文件开头。Windows Codex 登录凭据没有复制到 Linux。

参考：[微软 WSL 安装](https://learn.microsoft.com/en-us/windows/wsl/install)、[WSL 官方发布](https://github.com/microsoft/WSL/releases/tag/3.0.5)、[ElevenLabs 音色使用限制](https://elevenlabs.io/docs/overview/capabilities/text-to-speech)。
