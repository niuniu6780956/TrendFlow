# C.3 Codex技术执行专项：挂载修复，真实回合仍阻塞

2026-12-03（Asia/Shanghai）；基线c73849e，仍C阶段。Sonnet排查暂停，模型绑定、原生产任务/产物/收据不变。

## 诊断与修复

之前临时工作区缺少narration目录，而现有Settings.policy把narration/script.json等映射为只读，bwrap创建挂载失败，线程未创建。
现有生产脚手架会创建该路径；上次证据不足以推断生产执行器已损坏。
新增prepare_technical_workspace，由原stage_existing_skill入口调用：补齐narration/audio/requirements、受保护技能、日志、out版本/渲染结果及隔离缓存父目录，拒绝逃逸链接/交接点。
只建合法目录，不伪造音频、报告或检查结果；不改Settings.policy、App Server认证、WSL权限、deny_all许可、只读技能路径、网络或模型配置。
本地6项测试通过（2.96秒）：合法父目录、原文件保留、逃逸junction拒绝、沙箱策略前后一致及原WSL启动参数。

## 真实授权与一次执行

用户已单独授权：gpt-6.1-sol / 现有WSL2 App Server，动画开发、合成、技术测试三岗各最多一回合；每岗600秒、4096请求输出Token（SDK仅建议值），合计最多3回合；6秒640×360@15fps，原Chrome/FFmpeg，仅本地合成测试音，不上传媒体、不跑生产。
[原授权计划](codex-authorization-plan.json)与任务哈希保留。前置失败跳过依赖，不重试或换执行器。

实际只执行animation_engineer一次，约241.890秒：

- 独立工作区、原技能和必要输入已暂存；WSL2内核6.18.58.1、官方Codex 0.169.1、原ChatGPT登录检查正常。
- 已创建真实线程01a23a97-172a-7753-ba02-ca04783ee32f，并开始单回合01a23a97-61bc-7653-87f8-e653cfde588d。这证明已越过之前的挂载/线程创建阻塞。
- 最终宿主收据HOST_EXECUTION_FAILED。只读检查这一个自有会话的task_complete事件得到实际错误：**workspace routing discovery timed out**。
- 没有生成动画源码、真实渲染或可验收回传；不能凭线程/登录认定Codex恢复。
- 原SDK在这一回合中发出10条error元数据；未启动新的宿主回合或显式重试。SDK内部路由重试细节及实际计费请求数unknown，不伪称网络请求只有一次；可确认一个执行器回合。
- 用量和费用unknown，配置模型gpt-6.1-sol，未取得供应商回报模型ID。合成、技术测试两岗按计划跳过，无真实调用，不能写成这三岗已验收通过。

原始会话/工作区留本地，[脱敏证据及哈希](codex-verification.json)保留错误、执行状态和失败收据。没有改认证/权限来规避路由错误。

## 当前结论

临时夹具目录缺陷已修复并真实越过；实际源码制作、合成及QA恢复**未完成**，当前阻塞为该回合的路由发现超时，其内部根因unknown。
剩余两个依赖任务不继续消耗许可，不自动补跑。后续须对当前路由/执行错误定向诊断并重新确认真实调用范围。
另行授权的Gemini与Node专项继续独立进行，不等Claude恢复，不进入D。
