# TrendFlow 当前状态

更新时间：2026-12-06（Asia/Shanghai）。**当前阶段 V0.6.0-F.1：TrendFlow Studio 本地创作工作台**，基线master `798ae91`，Python包版本`0.6.0.dev1`。用户已正式授权进入F.1；C/D未完成的真实岗位及生产验收仍保留。

## 实际可用

本地地址 **http://127.0.0.1:8855**。提供根目录「启动创作工作台.bat」「停止创作工作台.bat」，或 `python -m trendflow.workbench.setup --install` / `server start|stop|status`。仅监听127.0.0.1，不向公网提供服务，不改PowerShell策略、防火墙、全局代理、WSL或Agent工具隔离。

已实现React/TypeScript/Vite/Tailwind、Radix/shadcn风格组件和Lucide前端，FastAPI薄应用层复用原open_production与Creative Memory，不重写LangGraph、Scheduler、AgentRuntime、ArtifactStore、RenderBridge或网关。七页为：首页、视频制作、Agent团队、素材库、个人审美记忆、历史作品、模型及系统设置。显示真实项目/视频/资产/偏好/绑定，不用模拟统计或Agent聊天。

支持多阶段配置与导入清单、无模型计划预览、原校验下的本地启动/恢复/章节局部修改、三栏详情、实际字幕/源码/引用/QA、视频版本比较、Range播放拖动、SSE事件ID续传、持久化幂等保护。后台本地任务独立于网页；刷新不重复启动，异常退出不自动补发。暂停/取消编码尚无安全语义，按钮禁用。网页付费生产和模型绑定编辑本轮关闭，原CLI继续管理凭据/渠道。

六类资产接原库，支持本地导入、关键词/E5文字描述检索、许可过滤、媒体预览/本地分析、收藏、评分、候选认可、归档、版本回滚及项目备选。备选不是镜头应用，许可/候选/源码安全检查不绕过。偏好增删改、确认、停用与回滚真实写SQLite；明确偏好逐字匹配已有资产标签可立即影响检索；项目ID映射不改用户偏好。视频反馈默认仅当前视频，绑定真实版本、区间、章节/镜头/源码，不自动升全局。

## 真实联调与产物

实际Chrome/Playwright七页访问、10秒C.13和36秒D.4播放/seek、Range206、三种视口无横向溢出、偏好生命周期、真实SSE游标恢复、重复提交保护、刷新恢复均通过，浏览器脚本错误0。截图只在本地 `reports/studio/f1/browser/`，未公开个人页面。

从网页完整走过「预览→确认→启动」创建独立12秒工程，复用原合法内容、真实旁白、组件和音乐，调用原后端实际渲染；随后用友好参数表单局部修改形成V2，两版原正常口播QA均通过。新增模型请求0、Codex回合0、TTS0、远程媒体上传0，外部服务费用0。这是宿主工程夹具，不是新完整多Agent作品，专业审片未执行、publication=blocked。

最新本地MP4：`reports/studio/b20d0c55745b409fb6a4d414a2cbfa67/compositions/v2-8d15ef35fe/out/final.mp4`，12秒、1920×1080、30FPS。V1保留于同项目 `compositions/v1-a95e17a3d7/`。锁定旁白、旧C.12/C.13/D.4视频哈希不变。实际未知许可PNG导入候选后，正式认可返回409。测试反馈/偏好均写独立隔离库，未伪造真实用户新评价。

## 验证结果

- TypeScript严格检查、Vite生产构建通过；13份前端源/配置文件，不提交node_modules或dist。
- 全量Python763通过、0失败、1跳过，325.24秒；1项外网阻断预期警告。收集时有20项F.1测试；之后补4项项目范围/备选/偏好检索/元数据读取边界测试，最终F.1专项24通过（12.38秒），不虚增全量计数。CI同款中间离线组合164通过。
- 原Node/vendor 11文件完整套件106通过、0失败、0跳过（341.64秒）；路径专项4通过。Windows junction的existsSync假阴性/realpath UNKNOWN已有复现，先lstat/readlink拒绝外部目标，再保留原realpath边界；旧失败收据和全部断言保留。
- 本机7类API响应与现用凭据精确匹配未发现回显。39份拟提交文件经Gitleaks、现用网关/TTS/GitHub凭据精确匹配及新增公开报告隐私路径扫描，未发现泄漏。媒体、截图、数据库、日志、依赖未暂存；主提交[54cf0aa](https://github.com/niuniu6780956/TrendFlow/commit/54cf0aa88f020bff8fad2617dbe614d90c82e032)已推送并核对远端一致；[GitHub CI](https://github.com/niuniu6780956/TrendFlow/actions/runs/47541050611)离线165通过、前端构建通过。收尾安全提交[2763210](https://github.com/niuniu6780956/TrendFlow/commit/2763210eaec280445fa35f805f85858c7ad32f3f)补强章节元数据/注册库/SSE文件边界，24项专项通过，远端master一致；[最终代码CI](https://github.com/niuniu6780956/TrendFlow/actions/runs/47541534348)离线166通过（42.50秒）、前端构建通过（3.60秒）。

## 明确限制与下一步

网页目前只执行已导入合法输入的本地工程；主题驱动付费任务、新TTS、远程完整视频审片须下一批独立授权与实现，不复用历史许可。模型/供应商/超时/全局并发只读，凭据仍在Windows Credential Manager。暂停/取消不伪造成功，动画候选还需独立安全检查，项目备选需具体镜头补丁才应用。

D.1新主题研究TLS失败、C阶段部分失效渠道及正式岗位验收、长片全局专业审核/美学认可等继续保留，本轮不排查或改为通过。下一步先由用户实际试用工作台，再按反馈完善专业生产授权、可安全中断/恢复语义和缺少的真实验收，不自动发布视频。

[使用教程/API/架构](docs/studio/F1.md) · [F.1验收报告](docs/studio/F1-acceptance.md) · [脱敏证据](docs/studio/f1-acceptance.json)。

## 历史状态

[截至D.4的完整历史状态](docs/history/STATUS-through-D4.md)与[截至D.3历史](docs/history/STATUS-through-D3.md)原文保留；历史版本、测试数字及失败不混写为当前F.1结果。
