# TrendFlow V0.5.5-C 多岗位协作

本阶段在已有 AgentRuntime 外增加任务调度与结构化交接。原生产 pipeline 命令、Codex App Server、
WSL2、MiniMax、Motion Showreel、音乐库及 Bold Editorial Motion 规范继续使用原实现。
不建立第二套模型传输层，不建立24个常驻进程。

## 数据与恢复的权威关系

`trendflow/collaboration` 保存独立的制作项目。默认数据目录为 `data/collaboration`：

- `collaboration.sqlite3` 是唯一业务状态来源。项目、任务、执行收据、授权、确认、产物索引和事件均在此。
- `team-checkpoints.sqlite3` 使用现有 LangGraph AsyncSqliteSaver，保存调度波次和中断位置。
- `objects/<production_id>/` 保存不可变产物副本。读取时再次核对SHA256。
- `workspaces/<production_id>/<attempt_id>/` 是单次岗位工作区；原AgentRuntime仍保存自己的详细请求收据。
- Codex只能写其中的 `technical/`，调度数据库、授权及事件不在其沙箱内。

ProductionState 的 task_ids、dependencies、completed_tasks、blocked_tasks、artifact_ids、approval_state、
usage_summary 是同一数据库的查询投影，不另存一份可被Agent改写的状态。LangGraph节点恢复时重新读取这些表。
节点重放也必须通过唯一的 `(production_id, logical_task_id, attempt_number)` 执行预留，不能重复请求。

SQLite使用WAL、FULL同步和短事务。每项目同一时间仅允许一个调度器，跨进程租约核对PID与进程创建时间。
SQLite持久预留限制同一数据目录下不同项目的远程、供应商、Codex、渲染和媒体任务并发。
多个独立数据目录不共享任务额度；生产运行应统一使用默认目录。

进程异常退出后，正在执行的任务及收据转为 interrupted，费用和结果未知。程序不会自动重新提交。
已完成任务及其校验产物会复用。`retry-task` 只是准备新尝试，仍要单独授权该尝试。

## 任务图与产物

TeamPlan来自 fixed_template、user_approved、director_proposal 或 mock，来源永久记录。
计划只包含角色、目标、依赖、输入产物绑定、预期输出、能力、工具、阶段、预算及确认节点。
它不能直接提供 running/completed 状态、执行器、密钥、Shell、任意函数或代码。

宿主验证角色、DAG、依赖产物、输入类型、角色预算和工具权限。保存后已有任务定义不可覆盖；动态计划只能追加。
追加计划会改变 plan_hash，尚未执行的旧授权失效，需重新查看并授权。
总导演可以把完整 TeamPlan JSON 写入既有 director-brief.json 的一个
`decisions` 字符串，以 `TASK_PLAN_JSON:` 开头。宿主只解析该结构化提案并执行同一校验。
真实导演提案还需要人工plan确认；Mock提案永久标为Mock。原岗位输出契约无须被替换。

产物必须是实际文件，包含版本、哈希、父产物、创建岗位/任务和验证来源。
AgentRuntime完成Schema和专业规则校验后，调度器复制交付物到宿主对象库。
未通过交付或部分文件不会作为完成任务的交接产物；文件名存在不等于验证通过。
下游只能读取其绑定的产物副本，不获得整个项目或上游对话。

输入绑定可以指向具体artifact_id，也可以指向一个直接依赖任务的已登记输出。
类型转换仅支持宿主白名单：字段选择、解说段落合并为script、艺术规则摘要、动效轨迹摘要。
不存在eval、脚本模板执行或模型返回工具调用的自动执行。
任务计划保存时做结构兼容检查，执行前再校验实际输入Schema与哈希。

确认签名绑定任务定义、输入产物和依赖产物的具体ID/哈希。冻结的版本仍可只读共享；
新版本需要新任务/计划和相应确认，不能覆盖已确认文件。独立审核员不接收创作者自评。
总导演最终决策只额外接收已完成的独立审核报告，宿主通过现有brief.preferences字段交接并明确标为不可信审核材料。

## 默认制作计划

标准模板有25个逻辑任务，覆盖原24岗位；总导演在创作阶段与最终决策阶段各执行一次。

1. 研究：热点、选题、研究、事实核验。指定主题时可明确跳过热点和选题，保存原因。
2. 创作：故事结构、总导演、开场、主编剧、编辑；必要事实核验及research确认后继续。
3. 视觉声音：艺术、分镜、动效、素材许可、音乐、配音、剪辑、声音设计。文案冻结使用script确认。
4. 技术：动画、合成、技术测试。production确认绑定实际素材、音乐分析及配音时间轴等版本。
5. 独立审核：视觉、音画、内容、观众体验。
6. 总导演阶段决策，随后final人工确认具体全部产物版本。

模板不会自动合成付费配音或捏造素材准备状态。真实素材、音乐分析、实测配音时间轴及technical_spec
由宿主预先登记；尚未准备就不应提供通过的版本。音乐分析继续使用原音乐库工具。
前述实际准备产物更新后，应建立新计划/修订任务，不能偷偷替换正在使用的artifact_id。

技术岗位文件只从已完成技术依赖的登记附件复制到允许的src/assets/audio/out/qa/narration/storyboard目录。
合成实际输出的视频、图片登记为媒体产物；审核任务绑定 `@video` / `@image`，不从模型声称的路径取文件。
未生成审核图片时视觉审核显示blocked_input，不拿不存在的截图算通过。
Mock模板使用明确标为Mock的本地小媒体，不把它们说成真实Codex生成的视频。

## 状态与资源限制

任务状态：pending、waiting_dependencies、ready、running、awaiting_authorization、blocked_model、
blocked_capability、blocked_input、completed、failed、cancelled、interrupted。
只有依赖完成、实际产物有效、权限/授权/能力/确认全部满足时才能ready。
超时、incomplete_response、Schema错误各自保留，不能变成completed。
故障阻断其下游，独立任务继续；必要事实核验、独立审核和素材许可检查禁止skip。
普通skip也保存原因及受影响下游，并不把被跳过任务当作已完成。

默认远程并发2、同供应商1、Codex1、渲染1、媒体分析1，媒体任务要求至少1024MiB可用内存。
可用 `--limits` JSON调整remote/per_provider/media/min_available_memory_mib；Codex和渲染保持1。
这是有限波次调度，不启动24进程。当前波次结束后重新查依赖，等待人工时使用LangGraph interrupt。
pause阻止新任务，允许已在运行任务完成。cancel会取消进行中的异步任务，保留可能已计费的收据。
同一项目的技术任务还使用单独的跨进程Codex资源锁；实际渲染继续使用既有RenderBridge/HeavyWorkGate。

## 付费、媒体与重试

每项授权绑定项目、任务、尝试序号、plan_hash、任务哈希、实际模型/供应商/协议配置指纹、
角色和提示词哈希、单次调用及输出预算。改task_id、改模型、追加计划或改提示词都不能复用旧授权。
修改模型或服务商仍由用户配置；调度器没有自动备用或协议探测。

媒体授权必须列具体已登记artifact_id；艺术总监和视觉审核的四张固定参考图另列reference_hashes。
新媒体版本不会继承旧版本上传许可。Codex和宿主网络授权也分别授予，普通岗位不能获得Shell权限。
请求输出上限不是账单保证。供应商报告超额时持久化budget_anomaly，并暂停该authorization_scope的新请求。
已经发出的并发请求无法收回；不会把统计裁剪到请求上限。金额未知保留null。
核查账单后可显式review-budget解除指定范围暂停。

用户也可明确要求本项目不因额度暂停：`production review-budget <项目ID> default --reason "用户要求只记录超额" --record-only`。
此选项仅对该项目持久生效，超额事件、实际Token及未知金额继续保留；单任务授权、人工产物确认、
媒体上传及禁止自动重试仍各自生效。其他项目默认继续在超额时暂停。请求中的输出Token参数仍用于约束回答长度。

## 中文CLI示例

在项目目录的PowerShell执行，`<项目ID>`等占位符要替换为实际值：

```powershell
.venv\Scripts\python.exe -m trendflow production create "Ada Lovelace 20秒说明片"
.venv\Scripts\python.exe -m trendflow production artifacts <项目ID> --register brief.json --type brief
.venv\Scripts\python.exe -m trendflow production plan <项目ID> --file team-plan.json
.venv\Scripts\python.exe -m trendflow production plan <项目ID>
.venv\Scripts\python.exe -m trendflow production doctor <项目ID>
.venv\Scripts\python.exe -m trendflow production approve <项目ID> --preview-task hook_director
```

plan命令返回任务图和每项完整授权preview。审核后创建grant JSON数组，逐项填入原样expected和明确paid/codex/media许可。
已有可查看的Ada草稿在reports/collaboration/live-grants-draft.json；草稿不是授权，准备工具没有导入它。

```json
[
  {"expected": {"这里": "替换为approve --preview-task返回的完整expected对象"}, "paid": true}
]
```

```powershell
.venv\Scripts\python.exe -m trendflow production approve <项目ID> --grant-file reviewed-grants.json
.venv\Scripts\python.exe -m trendflow production run <项目ID>
.venv\Scripts\python.exe -m trendflow production status <项目ID>
.venv\Scripts\python.exe -m trendflow production events <项目ID> --after 0 --role head_writer
.venv\Scripts\python.exe -m trendflow production inspect <项目ID> --task head_writer
.venv\Scripts\python.exe -m trendflow production artifacts <项目ID>
```

人工阶段确认需先查看对应签名及实际文件；依赖尚未完成时无法给出通过签名。

```powershell
.venv\Scripts\python.exe -m trendflow production approve <项目ID> --preview-task head_writer --gate research
.venv\Scripts\python.exe -m trendflow production approve <项目ID> --gate research --task head_writer --signature <已核对签名>
.venv\Scripts\python.exe -m trendflow production pause <项目ID>
.venv\Scripts\python.exe -m trendflow production resume <项目ID>
.venv\Scripts\python.exe -m trendflow production cancel <项目ID> --task head_writer
.venv\Scripts\python.exe -m trendflow production retry-task <项目ID> head_writer --reason "已核查原调用可能收费，明确要求新尝试"
```

retry-task返回新的preview，仍需单独grant，再resume。已有成功任务不重跑。
`doctor`只读取本地状态，resume重新检查未请求的阻塞任务；这些操作不会自动做付费连接探测。
明确的临时故障重试可在新grant加retry_transient=true，仍复用AgentRuntime的故障白名单，不能绕过认证或媒体门禁。
解除用量暂停：`production review-budget <项目ID> default --reason "已核查账单，确认继续"`。
最终确认用 `--preview-task '*' --gate final` 查看签名，再 `approve --gate final --task '*' --signature ...`。

离线验收：

```powershell
.venv\Scripts\python.exe -m tools.acceptance_collaboration
.venv\Scripts\python.exe -m tools.prepare_collaboration_live
```

第一条仅Mock协作；第二条仅准备Ada计划和授权草稿。均不会发模型请求。
普通 `production run` 默认不授权，Mock项目必须显式 `--mock`，真实与Mock不能混用授权。

## 事件与后续边界

事件有稳定单调position、唯一event_id、项目/任务/角色、事件类型、UTC时间及中文工作摘要。
通过events(after, task, role, limit)读取历史；未来SSE可从最后position继续，不需要当前开发服务器或前端。
消息是宿主记录的实际开始、阻塞、提交和交接，不模拟私有推理、Agent聊天或进度百分比。

本阶段没有长期角色记忆、完整智能预算系统、自动审片修订循环、Web UI或十分钟成片。
真实跨模型验收仍需新授权与真实上游交付；基础连接成功及Mock全链通过都不等于真实团队验收通过。
