# C 阶段剩余验收与外部环境阻塞

2026-12-04，基线 e1b31d3。执行器恢复标记为外部环境阻塞。

## 当前权限申请边界

本会话配置为 danger-full-access、approval_policy=never，且当前执行约束禁止提出 require_escalated 请求。该组合不覆盖工具外部的自动审批，管理员 UAC 成功也不能覆盖该裁决。用户对临时规则和脚本的授权已记录，当前工具没有向用户展示并批准这条被拒命令的交互入口。磁盘用户配置未显式设置 approval_policy 或 sandbox_mode，不能据此反推运行会话的最终策略；也没有证据说明本次拒绝来自某个具体组织规则。

已按 openai-docs 指引核对本地配置及官方设置文档。用户可在 Windows 按 Ctrl+, 打开客户端设置核对可用权限项；文档未说明有一个可解除本次 blocked by policy 的按钮。此处不能承诺切换普通权限、管理员运行客户端或编辑 config.toml 能解除裁决。若需申诉，应向客户端支持或环境策略维护者提供被拒操作的目的、限制范围和原始拒绝信息，请其确认受支持的审批路径。是否能为此动作开放入口仍待对方确认。当前会话无法完成该类管理员操作及脚本交付，停止重试。[官方设置说明](https://learn.chatgpt.com/docs/reference/settings)

现有桥接源码、编译文件、离线测试和 preview.ps1 保留。完整手动验收脚本仍未创建；不得用现有预览工具代替异常清理与完整实测。此阻塞不构成真实桥接失败结论。

## 可独立检查的交接

| 项目 | 本轮结果 |
| --- | --- |
| Gemini script.json、narration.md | 以 SQLite 只读连接核对 v1，均 frozen=true、validated、real；文件 SHA256 与登记值一致 |
| GPT storyboard.json | 正式 v1、validated、real，文件 SHA256 与登记值一致；frozen=false 如实保留，未擅自冻结 |
| 父产物引用 | 三份产物的全部父 ID 都存在于同一项目正式索引 |
| 原任务状态 | hook_director、head_writer、storyboard_director completed；content_reviewer failed。没有修改数据库或新增尝试 |

调度离线检查覆盖 DAG、失效授权、版本依赖、失败传播、并发和租约、冻结及恢复。测试使用 Mock/本地夹具，阻断外部 socket，允许 Windows asyncio 本机回环唤醒，不代表新增真实岗位成功。

## 剩余任务分组

| 工作 | 依赖与下一步 |
| --- | --- |
| TCP、CONNECT、官方 TLS/HTTP | 依赖外部环境支持已获准的管理员规则事务和清理流程 |
| Codex 文本、文件、动画、渲染、三技术岗交接 | 依赖上项通过，并按范围取得各级真实模型授权；单连接桥接的实际连接需求还需核对 |
| 内容审核正式交付 | 独立于 Codex，但依赖 Sonnet 渠道和新的任务授权。按既定约束继续暂缓，旧授权不得复用 |
| 调度、幂等、恢复、权限、产物版本与哈希 | 可继续在临时目录离线验证，本轮先完成已有契约和恢复机制复验 |
| C 阶段最终验收 | 依赖真实内容审核与技术岗交付，当前保持未完成。D 阶段未启动 |

首次隔离包装器误拦 asyncio 本机唤醒，44 failed、25 passed、8 errors，130.12 秒。该轮属于测试运行环境错误。修正仅允许回环后重跑，首轮记录保留在本机。

第二、三轮包装器仍有环境错误，分别为 44 failed、25 passed、8 errors（132.47 秒和 131.68 秒）。复核发现该 Windows Python 没有 AF_UNIX 常量，包装器需用可选常量判定。上述均未修改生产代码或测试断言。

已核对的正式产物哈希如下。

- head_writer/narration.md v1 SHA256 `e84c0f7892f7603771a76c726669d753489f816d7112d22824c618ddbbb0a913`
- head_writer/script.json v1 SHA256 `dcdc9f4ed89b507e38f69e96fa0d7cb374479a62addb7a24c68e3919c0223281`
- storyboard_director/storyboard.json v1 SHA256 `e931c34f6036085a666a7edaa6c79c8d51ce172c1c7b8df20da9699988f325c5`

最终复验 77 passed、0 failed、0 skipped，154.80 秒。外部 socket 阻断、回环仅供测试运行时使用；五组用例均使用临时夹具。该结果证明离线契约，真实全链路仍待验收。
