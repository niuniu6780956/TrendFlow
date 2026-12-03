# C.5 Codex 执行器分层验收

## WSL 虚拟交换端口与 HNS 复核

**结论。** 在 Ubuntu 活跃期间，管理员只读查询找到了 WSL 的 ICS 网络和一个已挂接端点。来宾 IPv4 与端点一致，宿主 vEthernet 的 IPv4 与 HNS 子网网关一致。按 MAC 在本机匹配到宿主和来宾两个交换端口。已有证据将下一次检查集中在宿主端口的出口过滤及 PVLAN 设置。该端口有累计丢弃记录，仍缺少能将其归到上次 TCP 握手的事件。

| 观测 | 脱敏结果 | 解释 |
| --- | --- | --- |
| HNS 对照 | 初次查询见 0 端点；保持 Ubuntu 活跃后查到 1 个匹配端点。网络策略列表和该端点策略类型列表为空 | 初次快照不足以判断端口缺失。HNS 列表不能覆盖所有底层过滤规则 |
| vfpctrl 端口清单 | 宿主端口累计 Egress VFP Drops 为 93333；清单列出 Failed PVLAN Setting 93308、Not Accepted 25。来宾端口同一 VFP 总数为 0 | 属于端口生存期计数，探针前缺少基线，不能作为这一次 SYN 的丢弃原因 |
| 交换机操作日志 | 以旧实验的一次性标记与结果文件写入时间为界，前后各扩 30 秒查到 128 个事件。17 个 WSL 的 220 号网卡状态事件中，11 个 Status 为 0xc00000a3，6 个为 0；均早于标记写入，最近约提前 2.10 秒。标记至结果窗口内查到 0 条 | 交换机曾发生状态变化，未建立与连接的因果关系 |
| 可见性 | 宿主 IPv4、WFP 上下层绑定均启用。管理员能枚举交换端口，但针对两个端口查询 VFP 状态/层均返回 2，Hyper-V CIM 命名空间返回 0x8004100e | 当前仍缺端口实际隔离设置和具体规则。不能据绑定是否启用推断过滤判决 |

**下一步。** 在能读取这些 WSL 端口 VLAN/PVLAN 隔离设置的管理接口核对宿主与来宾配置。若需新的动态证据，应为一次本机无凭据连接同步记录两个已识别端口的丢弃原因前后差值，并保留同期背景计数；目前未发起该连接。找到可归因的配置差异后，再提出限定端口、带回滚的修复并取得授权。

[只读清单脚本](../../../scripts/inspect-wsl-switch.ps1)输出汇总信息，地址和 MAC 仅在内存中用于关联。原日志及组件清单保留在忽略目录。这轮新增模型调用、媒体上传、网络配置变更均为 0。

## 单次本机 TCP 对照

2026-12-03 18:17:22 至 18:17:29（北京时间），基线 `8cd3e04`。使用执行器的 WSL 启动用户、工作目录及环境，只启动本地 TCP 客户端。Windows 临时监听器独占绑定经核对的 vEthernet (WSL) IPv4 地址与随机端口；应用仅允许当前 WSL 源地址，识别标记限 16 字节，没有转发逻辑。此次对照只有一个客户端 socket、一次 connect，无认证或外部请求。

| 同一次连接的观测点 | 脱敏结果 |
| --- | --- |
| Ubuntu TCP | connect 进入 EINPROGRESS，6.031 秒内采到的状态均为 SYN_SENT。Linux TCP_INFO 报告累计 5 次重传，截止观察结束没有连接成功。 |
| Windows 虚拟网卡入站 SYN | 未取得接口级包记录，是否到达未知。客户端的重传计数只反映发送端 TCP 栈。 |
| Windows 回应 / 可见丢弃 | SYN-ACK、RST 和丢弃事件均无可核实的包级记录。非提升会话未取得可用的 PktMon 状态，未启动特权跟踪；按本次时间窗口查询 Security 5152/5157 返回 LogInfoUnavailable。 |
| Windows TCP 表 | 同时采样 51 次，按源地址、源端口、宿主网卡地址和目标端口匹配，命中 0。离散采样有可能错过短暂状态。 |
| 应用 accept 和过滤 | 过滤前 accept 0。来源拒绝 0、标记拒绝 0、通过 0，即连接没有进入应用过滤。 |
| 清理 | 客户端退出，监听 socket 关闭，采样任务结束。用 Windows TCP 表再查本次端口，监听数 0。 |

可确认的边界是客户端进入 SYN_SENT，宿主应用没有接收连接。现有数据不能区分 SYN 未到网卡、宿主入站链路丢弃、回应未回到客户端等情况。未开启代理或修改网络、认证及安全策略。没有发现经 WSL 验证的出口，未执行 HTTPS 或模型测试。

**下一步需要的管理员授权**仅涉及一次新的包级诊断：在测试前为该 WSL 虚拟网卡和临时连接端口设置窄范围的短时包头跟踪，记录方向、TCP 标志和工具可见的丢弃事件，同时复用过滤前 accept 计数。核对四元组及时间窗口后立即停止此次跟踪、撤销临时筛选和监听。只提交脱敏统计。此次连接已经关闭，不能通过事后提升权限补回当时未采集的包。

## 迁移与直连分层复核

2026-12-03，仓库基线 `54a93fd`。本轮沿用既有初始化、系统代理和临时网络对照的证据，只补查活动配置和直连握手阶段。没有启动 App Server 或模型回合。

**迁移和身份。** 当前用户的 Lxss 注册表只有 Ubuntu-24.04 一项，也是默认发行版，WSL 2，注册目录 `D:\WSL\Ubuntu-24.04` 中存在 ext4.vhdx。WSL 软件版本 3.0.5.0 沿用上轮实测。注册表 DefaultUid 为 0，但 /etc/wsl.conf 的 user.default 与不指定用户时实际启动的用户均为 trendflow。TrendFlow 显式指定同一用户，实测 UID 1000。HOME 与该账户的 passwd 主目录匹配，Codex 配置目录为其下的 .codex。

项目检出在 Windows C 盘，映射到 /mnt/c 下的仓库，已核对 .git 和隔离工作目录。Linux 执行器的实际路径 /opt/trendflow/codex/codex 可执行，解析后仍在 /opt 下。在 8 份宿主启动相关文件及 16 份可读 Linux 配置中，按旧 C 盘发行版目录、LocalState 和 ext4.vhdx 路径模式检查，未命中。没有迁移前快照；5 个 root 配置候选路径因权限不可读，其历史内容未知。

**代理继承。** 使用生产代码生成的 WSL 前缀、相同 --cd 和 SDK 合并后的环境，仅将尾部程序替换为只读环境检查。SDK 宿主和 WSL 子进程均无有效 HTTP_PROXY、HTTPS_PROXY、ALL_PROXY（含小写）；WSLENV 未列出这些变量。trendflow 的 Bash 登录及交互模式结果一致，16 份可读配置未命中常见代理赋值，没有发现第二个普通登录用户。没有证据表明代理仅在当前用户的交互终端生效。没有读取认证存储或输出环境变量值。

| 路径 | DNS | TCP | TLS | HTTP |
| --- | --- | --- | --- | --- |
| Windows 系统代理（引用既有无凭据 HEAD） | 客户端使用回环代理，目标名解析位置未单独观测 | 到代理成功 | HTTPS 请求成功 | 405，约 0.98 秒 |
| Windows IPv4 直连（本轮） | 0.916 秒完成 | 443 握手未完成，6.002 秒超时 | 未到达 | 无响应 |
| WSL IPv4 直连（本轮） | 0.003 秒完成 | 443 握手未完成，6.003 秒超时 | 未到达 | 无响应 |

两项直连均用 curl 禁用配置文件和代理，向相同官方路径发起不带凭据的 HEAD，以 time_namelookup、time_connect、time_appconnect、HTTP 状态及退出码分层。两次退出码均为 28。DNS 返回地址本身不能证明地址正确。当前 vEthernet (WSL) 的 IPv4 地址与 Ubuntu 默认网关匹配；Windows 代理实际只监听 IPv4 回环地址，没有监听该网关。上轮临时转发未收到**匹配条件**的 CONNECT，未分别记录原始 TCP accept 和应用层拒绝，不能由此确定防火墙丢包。

**修复边界和下一步。** 所需的最小改动范围是为专用 WSL 控制进程提供可达的代理出口。现有证据不支持改盘位、默认用户或全局代理。若继续调查 NAT 入站，区分度最高的是对同一次 WSL TCP 连接关联观察虚拟网卡入站 SYN、宿主回复或丢弃事件、以及监听器在来源和请求头过滤前的 accept 计数。它需要新的受控监听器及相应的宿主跟踪权限，本轮停在实施前。当前无已验证的 WSL 出口，既有 L1 文本预览仍未执行。

基线 `fe55639`。本轮只做本地初始化、日志核对和无认证 HTTPS HEAD 对照，新增模型回合为 0。当前阻塞在 WSL 控制进程到服务端的网络路径。真实文本、文件、源码、MP4 和三岗交接仍待验收。

| 链路 | 本机证据 |
| --- | --- |
| Windows CLI | PATH 命中用户目录下 `AppData/Local/OpenAI/Codex/bin/05cc0fd428644ef6/codex.exe`，版本 0.171.0-alpha.13.2，官方登录状态为 ChatGPT，配置模型 gpt-6.1-sol / openai。当前进程没有 HOME、CODEX_HOME 或代理环境变量。Codex 使用用户主目录下的 .codex，Windows 系统已配置代理。 |
| WSL CLI | Ubuntu-24.04 的 trendflow 用户，HOME 为 /home/trendflow，配置目录为其下的 .codex。PATH 未命中 codex，项目实际用绝对路径 /opt/trendflow/codex/codex，版本 0.169.1，ChatGPT 登录有效。Linux 配置文件未指定模型，项目创建线程时显式指定 gpt-6.1-sol。代理环境变量为空。 |
| WSL 独立 App Server | 在同一个映射后的隔离目录直接启动 Linux 二进制，以 stdio 发送 initialize。8.875 秒收到 Linux 平台响应，关闭 stdin 后退出码 0。 |
| TrendFlow 封装 | Windows Python SDK openai-codex 0.169.1 与 Linux CLI 版本一致。相同工作目录，经 wsl.exe --distribution / --user / --cd 和原安全覆盖参数启动。2.437 秒完成 initialize，随后正常关闭，未新建线程。两次历史会话均已收到 thread 和 turn ID。 |

WSL 可用内存采样约 5.3 GiB，诊断前采样运行中的 Linux codex 进程为 0。这些数据不足以还原历史峰值。原始会话保留本地。

### 故障证据

从 WSL 本地日志库以 C.3 和 C.4 **各自的线程与进程 ID** 限定查询。两次均有 `codex_core::responses_retry` 的流中断与 `workspace routing discovery timed out`。C.4 最终记录的是外层中断，C.3 最终返回路由超时。没有观察到成功的文件操作。线程及回合由本地服务创建，启动成功仍可能在请求模型时遇到网络阻塞。[官方 App Server 协议](https://developers.openai.com/codex/app-server/)

对同一 `https://chatgpt.com/backend-api/codex/responses` 进行无凭据 HEAD 对照，不发送提示词、Cookie 或媒体。Windows 采用系统代理时 0.98 秒收到 HTTP 405，直连超时；WSL 默认路径 DNS 返回地址，但 curl 在 6 秒内未收到 HTTP 响应（退出 28）。WSL 网络模式为 NAT。Windows 代理只监听 127.0.0.1:7890，WSL 自身同一地址拒绝连接，使用 NAT 宿主地址测试该端口也超时。新的文本探针在相同 WSL 启动环境复核得到退出 28，未预留回合。

这些对照证实了当前 WSL 与 Windows 代理的可达性差异，并把历史失败定位到开始文件操作前的模型流路由阶段。官方内部路由发现使用的具体地址、历史故障是否完全由这一个网络因素造成、真实模型能否在路径恢复后正常执行，仍为 unknown。

### Windows 10 专项网络对照

本机 Windows 10 build 19045，WSL 3.0.5.0，用户目录没有 .wslconfig。微软文档将镜像网络与自动代理列为 Windows 11 功能。[WSL 网络说明](https://learn.microsoft.com/en-us/windows/wsl/networking)

用户另行授权一次无凭据 HEAD。临时监听绑定 **vEthernet (WSL) 的具体地址**，限制当前 Ubuntu 源 IP、一次性标记及 chatgpt.com:443 目标，计划经 Windows 现有回环代理转发。WSL curl 在 8 秒后退出 28，监听器未收到符合条件的 CONNECT，未连接上游，HTTP 状态未知。退出时已核对监听器关闭。零模型回合、零防火墙和认证变更，原 WSL2 沙箱策略继续生效。当前进程没有管理员权限。

下一步需要在具备网络诊断权限的 Windows 会话中确认 WSL 虚拟网卡流量在哪一层被丢弃，或接入已批准且 WSL 可达的出口。有明确拦截证据后，才能确定是否需要仅限该接口、源地址及端口的规则。此次失败不能归因为某一条防火墙规则，也不足以支持迁移官方执行器。

对探针执行时间窗口的只读复核显示，当前进程查询 Security 日志返回 LogInfoUnavailable，三个防火墙配置文件的 LogBlocked 均为关闭。现有日志未能提供匹配该次请求的丢包或规则证据。

### 本轮代码修复

- SDK 本地源码 `openai_codex/client.py` 在提供 `launch_args_override` 时直接运行该参数。封装此前仍提前解析无关的 Windows codex.exe。现在 WSL 启动只依赖已配置的 Linux 二进制，Windows 原生模式继续使用其原查找逻辑。此前环境能找到 Windows CLI，这项缺陷不是两笔既有超时的证据。
- 技术岗位事件现可保留 SDK 流错误类别及可用的 willRetry 布尔值。原先只有 method，调查人员需要再查会话库。持久化元数据不包含原始错误正文。
- 新增专项文本入口。默认只检查 WSL 控制进程的 HTTPS 可达性。无 HTTP 响应就在创建线程之前停止；一次性预留、原沙箱和超时中断用于获准后的唯一回合。未改变生产请求、权限、认证或网络。相关离线测试 9 项通过。

### L1 授权预览

前置条件为 WSL 经用户认可的出口能收到目标 HTTPS 响应。目前不满足。下一步是确定该专用 WSL 控制进程可使用的现有出口，并先以无凭据 HEAD 验证。仅有 Windows 回环代理时，涉及宿主或 WSL 网络设置的变更需另行确认影响范围。暂不迁移执行器。

| 范围 | 固定值 |
| --- | --- |
| 路由 | 现有 WSL2、官方 App Server、ChatGPT 登录、gpt-6.1-sol |
| 输入 | `Do not use tools or read or write files. Reply exactly C5_TEXT_OK.` |
| 上限 | 最多 1 个线程、1 个回合，90 秒，包括握手。SDK 未提供硬输出上限，仅需一个标记。实际 Token 和费用未知。 |
| 判定 | turn/completed 成功、回复精确匹配，无工具事件。超时中断，保留收据，停止。 |
| 命令 | 默认预检 `.venv\Scripts\python.exe -m tools.c5_codex_text`。仅在获得 L1 授权后可追加 `--authorize-one-text-turn`。 |

L1 通过后才能预览 L2 在新目录创建、读取并修改文件，核对两次内容及最终哈希。L3 由 Codex 交付可执行 HTML/CSS/JS，记录源码来源和哈希。L4 用该源码通过真实 Chrome/Playwright 和 FFmpeg 渲染 6 秒视频，核对时长、尺寸、帧率、完整解码和文件哈希。L5 按三个岗位各自真实入口核对输入输出哈希和交接记录。每级单独授权；本轮没有产生这些交付物。
