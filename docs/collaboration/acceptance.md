# V0.5.5-C 验收记录

日期：2026-12-02（Asia/Shanghai）。范围：独立岗位之上的依赖调度、结构化交接及恢复。

## 已交付

- 多岗位调度器、可校验DAG、可追加动态计划、默认25任务/24岗位模板。
- ProductionState与SQLite权威任务状态机，原LangGraph异步SQLite检查点用于游标恢复和人工中断。
- ArtifactStore：实际文件、版本、SHA256、父产物、类型校验、冻结及项目内最小读取。
- 持久中文事件、按位置/任务/角色查询、岗位直接交接。
- 默认远程2/同供应商1、Codex1、渲染1、媒体1的资源预留及互斥。
- 单任务/下游阻塞、独立分支继续、暂停、取消、重启恢复、显式新尝试。
- 精确任务/尝试授权、媒体版本授权、人工版本确认、超额报告预算范围暂停。
- production create/plan/inspect/run/status/events/artifacts/approve/pause/resume/cancel/retry-task/doctor。
- 不替换AgentRuntime、AgentRouter、原24岗位提示词/契约、Codex认证或WSL2沙箱。

生产执行复用AgentRuntime；Mock验收器只产生明确标记的合成岗位响应。
已有原生产pipeline保持原路径；本阶段不会自动调用配音、启动技术执行或完整视频制作。

## 第一组：全团队离线协作

`python -m tools.acceptance_collaboration` 已完成25个逻辑任务，覆盖24个不同岗位；
总导演复用一次用于最终阶段决策。各岗位以固定夹具输出，经原输入/输出Schema及专业规则校验。
下游使用实际登记的上游产物，通过固定字段转换接入原岗位契约。

结果 completed，真实供应商请求0、真实媒体上传0、真实Codex调用0。
本地红色图片、静音音频和带音轨短视频只作为合法离线文件夹具。
技术岗位响应及测量字段均为Mock，不表示新技术岗位实际制作过视频。
离线验收器模拟人工确认，不把这些确认当作用户认可真实作品。

证据：reports/collaboration/mock-report.json 以及 mock-state/ 下SQLite、收据、事件和对象文件。

## 自动化测试

本次完整Python回归 **485 passed in 133.99s**，开启真实Chrome+FFmpeg渲染，未跳过。
日志：logs/collaboration-python-tests.txt。

随后修正缺失文件的阻塞归类、最终确认事件的终态保护和技术文件来源追踪，
并新增三个相关回归。最终协作、原AgentRuntime与用量报告专项 **72 passed in 51.96s**。
日志：logs/collaboration-final-targeted-tests.txt。其中协作专项为38项；
72包含与全量回归重复的测试，不相加冒充557项独立测试，也不宣称最终完整套件已跑488项。

覆盖合法/非法/循环DAG、契约转换、动态追加、权限/预算越界、未授权零请求、
换ID或换模型不能复用授权、故障与下游传播、独立任务继续、超时/截断/Schema错误区分、
显式重试、不可变产物及父版本、哈希篡改/删除、跨项目读取拒绝、事件顺序/位置读取、
远程及供应商并发、Codex/渲染资源互斥、进行中暂停/取消、数据库与检查点重开恢复、
未知收费中断、最终版本确认、必要审核禁止跳过和用量超额暂停。
另有通过既有AgentRuntime及Mock Provider的集成用例，验证调度器实际委托原执行层且保留原收据。

## 第二组：真实跨模型协作

已准备经过来源核对的Ada小规模材料及四项具体任务：

| 顺序 | 岗位 | 实际模型 / 协议 | 输出预算 | 当前验收 |
|---|---|---|---|---|
| 1 | 开场导演 | gpt-5.6-sol / Chat | 1536 | 已真实完成，用户确认开场 |
| 2 | 主编剧 | gemini-4-neon / Gemini Native | 1024 | 首次超时；明确重试后双稿一致性检查失败 |
| 3 | 分镜导演 | gpt-5.6-sol / Chat | 1536 | 等待真实解说稿及冻结确认 |
| 4 | 内容审核 | deepseek-v4.1-flash / Chat | 2048 | 等待真实上游；此前岗位重试曾length截断 |

项目ID：39f058e1af684dc993da664c228b3684。
计划：reports/collaboration/live-plan.json。
精确授权预览草稿：reports/collaboration/live-grants-draft.json。
准备记录：reports/collaboration/live-preparation.json。
当前实际交接/阻塞报告：reports/collaboration/live-handoff-report.json、report.md。

原始计划最多4次/6144输出Token，输入另计、价格未知，不自动重试、不上传媒体。
首次准备及用户暂缓时没有导入授权草稿，真实请求为0；随后恢复记录见下文。
不会复用用户之前A/B阶段已消耗的授权。任务仍按依赖和产物确认执行。
若Gemini仍不可用，则显示真实阻塞，分镜/审核不会拿Mock稿、旧稿或GPT替代稿继续。

真实跨模型协作尚未通过，真实模型恢复后的继续运行亦未声称通过。
用户起初明确选择“等 Gemini Neon 修好后再测”，当时项目保存为paused，授权数量0、实际请求0。
随后模型普通文本连接恢复，用户明确要求继续原计划，并单独确认开场产物及一次Gemini重试。

## 恢复真实验收补录

- GPT开场导演：gpt-5.6-sol，真实完成，约39.5秒；三种开场及选定20秒方案通过原Schema和引用检查。
  用户已明确确认开场，具体产物ID/哈希绑定在research:head_writer确认记录。
- Gemini主编剧首次调用：gemini-4-neon，约61秒network_timeout，无返回Token用量。
- 用户明确要求单次重试后，将此Gemini供应商等待窗口从60秒延长至110秒，岗位总时限仍120秒。
  第二次约74.7秒收到完整响应，通过Schema后因NARRATION_SCRIPT_MISMATCH失败；未登记成可交接产物。
- GPT分镜、DeepSeek内容审核：因缺少通过校验的真实文稿而blocked_input，均未调用。

截至本次补录，C阶段实际请求3次：GPT1次、Gemini2次。报告输入9543、输出3804 Token，
Gemini首次超时用
量未知，全部费用null。授权收据共5个尝试槽位（原4项加用户明确授权的1次Gemini重试），
仍未消耗下游两个槽位。没有自动重试、媒体上传、替代模型或重跑GPT。

GPT报告输出1846超过请求1536，Gemini重试报告1958超过请求1024。用户明确要求“不用管额度限制”，
故本项目budget_policy=record_only，超额实际统计保留，不再因此暂停。此政策不自动批准文稿或新重试。
该政策专项及其相关协作回归40项通过，日志logs/collaboration-user-budget-policy-tests.txt；不与旧测试相加。

已补充主编剧提示词：narration.md须原样等于各段text按单个真实换行连接的结果，不加标题或另行改写。
验收规则没有放松。后续Schema通过但语义失败的安全候选将有限保存于candidate-output.json，
明确标为unvalidated_candidate，不作为产物交接。此次失败前未保存响应全文，不能补造或恢复具体差异。
提示词修正尚未追加真实模型验收；当前仍停在文稿校验失败断点，未声称整条真实协作通过。
文稿运行、契约与安全候选留存专项63项通过，日志logs/collaboration-writer-contract-tests.txt；
与旧测试重叠，不相加，也不宣称已重新运行本轮完整套件。

## 最新模型观察与历史记录

- Claude claude-opus-5-5 已接新站，之前普通文本请求正确返回5；这是连接验证，未验证C阶段导演计划能力。
- Gemini gemini-4-neon 新号池普通文本已恢复，C主编剧最新真实响应为双稿一致性失败，历史404仍保留。
- DeepSeek此前事实核验、内容审核两项重试均2048输出Token、finish_reason=length；不再称根因完全未知。
- GPT此前B阶段开场与分镜夹具通过，部分上游统计超过请求上限；不据此承诺当前专业协作通过。
- Gemini音视频未验证；音乐与音画审核继续受能力和实际媒体授权限制。
- Codex原认证、WSL2、MiniMax及既有渲染路径未变；本阶段三技术岗位只有离线协作证据。

保留Node vendor历史ENAMETOOLONG、symlink EPERM、章节夹具404，
不因Python回归通过就把旧Node记录改称通过，也不修复与本阶段无关的vendor代码。

## 停止边界

代码和必要离线验收完成，真实交接需新增明确授权且受现有模型阻塞限制。
没有实现长期角色记忆、完整智能预算、自动审片修订循环、Web工作台或十分钟纪录片。
停留V0.5.5-C，等待用户确认后才能进入V0.5.5-D。
