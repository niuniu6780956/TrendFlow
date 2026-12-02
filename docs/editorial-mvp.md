# V0.4.2 本地事件与选题 MVP

继续使用已部署的 multilingual-e5-small INT8 / ONNX Runtime CPU：2 线程、batch 4、256 tokens。SQLite 内容寻址缓存、增量更新、按需加载/退出释放、渲染互斥和 TF-IDF 均沿用原实现。未增加服务器、远程向量服务、GPU 或 BGE-M3 下载。

## 使用

在项目根目录执行：

```powershell
.venv/Scripts/python.exe -m trendflow news scan
.venv/Scripts/python.exe -m trendflow news select-topic
.venv/Scripts/python.exe -m trendflow news rank
.venv/Scripts/python.exe -m trendflow news heat
.venv/Scripts/python.exe -m trendflow news memory
```

`select-topic` 自动补算新/变更新闻的两种本地向量，读取校准阈值，建立保守事件关联，最多提交 8 对不确定关联进行 Codex 复核，再分析 Top 10 并确定至多 Top 3 和最佳选题。没有足够来源证据时允许弃选。默认单次至多两轮模型请求；没有自动重试、配音、付费 API 或模型下载。使用现有 ChatGPT 登录的 WSL App Server。其网络仍禁用、文件权限保持原策略。可信采集服务仅限公开匿名 HTTP，遵守原 robots/超时/限流/访问控制策略。

`rank` 只在本地计算候选，不调用 Codex；要求缓存已更新。它会新增一个真实“当前评分”快照。`heat` 返回最近 30 个事件评分快照；`memory` 区分 `produced` 成片与 `selected` 选题。选中过的题目只记录为已选，不虚报为已制作或已发布。

## 保守归并

标题规则抽取公司、产品、模型版本/参数规模、仓库形态及事件日期。有明确冲突或超出 72 小时时间窗时禁止归并；缺失信息不作为相同证据。仓库更新时间保留其真实语义，不当作发布时刻。E5、TF-IDF、加权分数都通过阈值且有产品/时间锚点时才自动归并。基础模型、量化、微调等不同仓库形态被区分。Codex 的同事件判断还要求可信度门槛、两侧逐字引文和实体锚点，不能覆盖硬约束。完全链接检查阻止 A-B、B-C 的传递误并。未审查的不确定关系保持分开。

`config/editorial.json` 控制窗口、模型、超时和调用上限；`config/event-thresholds.json` 保存校准结果和样本指纹。`tools/calibrate_events.py` 使用独立 fixture 数据库，复用生产 TF-IDF 的冻结 IDF，不混入真实新闻。8 个助手改写正例、12 对真实负例用于阈值选择，明确不是独立人工金标准。`tools/evaluate_events.py` 使用不重复的真实新闻对评估。没有真实正例金标准时不填造 precision / recall / 全库准确率。

## 热度与证据

采集完成后，从实际来源响应及真实采集时刻写入 `heat_snapshots`。有两次可比数值观测才计算增量；RSS 无点赞等数据时明确缺失，不伪造浏览量或历史增长。不同平台的点赞、stars、下载等分别对数归一，不能作为同一种单位累加。排行榜是透明的**编辑关注分**，由时效、来源可靠性、解释价值、证据完整度、观测互动/增长、覆盖和近期历史选题惩罚组成；不是全网真实热搜榜。

SQLite 新增 `event_pair_decisions`、`event_memberships`、`heat_snapshots`、`event_heat_snapshots`、`topic_memory`、`topic_selection_runs`、`editorial_evidence`。原始新闻、版本及原始 `news_events` 不被覆盖。分组保留代表事件及所有成员；决策包含输入指纹、两个相似度、约束、理由和 Codex 引文。产品词典是可审计的小型规则，未识别实体会降低召回，后续可扩展而不更换模型。

## 产物和故障

每次执行写入 `output/TrendFlow-MVP-Editorial/<run_id>/`：`ranking.json/md`、`event-decisions.json`、`evidence.json`、`judge-response.json`、`selection-analysis.json`、`video-topic-plan.md`、`model-calls.json`、`run-report.json` 和会话信息。App Server 原始事件在独立工作空间日志中，失败写 `error.json` 并保留真实状态，不伪造进度。

模型日志记录 SDK 实际上报的 `last` 与累计 `total` Token。多轮累计总数不可重复相加。SDK 未报告的人民币费用或 ChatGPT 剩余额度写明未知，不按 Token 凭空估算实际扣费。正文只是来源主张；最终策划列出需深度研究/复现的问题，不能视作完成事实核验或完成视频。
