# 第一轮 Gemini 双稿修订真实验收

2026-12-04，基线5423913。用户确认意见0、1与S2/S3并授权本次主编剧最多1次。重新生成完整预览并比对相等后，在原项目登记范围、追加3个修订任务、创建主编剧单次许可，通过原production run --task revision_1_head_writer --once入口执行。

## 实际结果

| 项目 | 结果 |
| --- | --- |
| 路由 | head_writer / gemini_writer / gemini-4-neon / relay_ee414b79 / Gemini Native |
| 请求次数 | 1，无重试、无媒体上传、无分镜或重审请求 |
| 输出与超时 | 请求输出4096；供应商读取110秒、任务120秒。收据read_timeout为null，沿用执行前已核对的provider.timeout=110 |
| 时长与用量 | 59.172秒，输入3197、输出856 Token，金额unknown |
| 程序校验 | 原JSON Schema、双稿一致性、事实引用和专业语义检查通过；宿主范围检查通过 |
| 正式script.json v2 | SHA256 37516875d8825d401b1afa1d160d98e7ac2d4bb6ffbafb86f04bb2eabe33b009 |
| 正式narration.md v2 | SHA256 c37fde3bab5f4af538c66130d07ae27dc9b7f1ac605cfbadde174c6507b352b2 |

[执行结果与收据哈希](revision1-result.json) · [新双稿、确认签名及门禁](manuscript-v2-gate.json)

S1逐字保留；段落ID、顺序、fact_ids及范围外字段均未变化。script.segments文本按换行拼接与narration一致。两份新稿、旧依赖失效标记和任务状态已在同一事务中完成登记。v1原稿、旁白、五镜及内容审核文件与原登记哈希一致，保留原版本与历史任务。

## 实际修订

- S2将生卒年份改为计算机历史博物馆资料“标示……生卒年为1815年至1852年”的来源表述。
- S3采用审核建议的“从这次翻译进入她的人物故事；它如何引出后续研究，还需要更多资料回答。”
- F1/F2仍按source_claim处理，没有引入新事实或声称独立核验。20秒仍为原脚本估计，未生成实测配音时间轴。

## 依赖与下一步

旧文稿、五镜及v1审核进入superseded_artifacts历史失效集合；文件与旧任务保留，旧报告不能为v2满足审核门禁。原4个任务仍completed，新增主编剧completed，新增分镜和新增内容审核均pending，无尝试和调用许可。

[分镜下一阶段预览](storyboard-v2-preview.json)已基于实际v2输入生成。新稿script门禁当前approved=false，没有替用户批准新文本。candidate_once_gate_approved仅表示当前数据的许可候选，仍须先确认新稿、再单独授权分镜。

| 后续范围 | 候选值 |
| --- | --- |
| 新稿确认 | 原项目、revision_1_storyboard_director的script门禁，签名见manuscript-v2-gate.json |
| 分镜岗位 | gpt_planner / gpt-5.6-sol / relay_08f53a09 / Chat |
| 上限 | 最多1次，1536输出Token，读取60秒、任务120秒 |
| 费用 | 输入/实际输出及金额unknown，输出参数不是账单上限 |
| 失败条件 | 超时、截断、原Schema/语义/时间轴验收不通过则留证停止，无自动重试 |
| 新内容审核 | 等实际新分镜登记后重新生成预览，本轮未授权 |

本轮未改生产模型配置、审核标准或Codex策略，无需重复离线回归。后续专业效果仍需新内容审核，C阶段未宣布完成，D未启动。
