# Ada交接测试稿冻结与下游离线预览

2026-12-03；基线7c267ba。用户确认仅作为C阶段交接测试稿，不是成片最终稿。

## 已冻结的版本

在原项目核对7c267ba记录、真实产物索引和实际文件SHA256一致后，使用既有script阶段确认流程冻结。
确认绑定storyboard_director输入及其依赖版本；该流程同时固定相关上下文，但不表示成片最终验收。

| 文件 | 版本 | artifact_id | SHA256 |
|---|---|---|---|
| script.json | 1 | 25cc962ea69f4103ae3a08d15a1b47b1 | dcdc9f4ed89b507e38f69e96fa0d7cb374479a62addb7a24c68e3919c0223281 |
| narration.md | 1 | b5dc87391de14dc8b9407df317dfaaff | e84c0f7892f7603771a76c726669d753489f816d7112d22824c618ddbbb0a913 |

正式文件内容、版本及哈希未改；仅设置冻结元数据并持久记录用户测试稿确认。
已确认开场、所有任务与旧收据保持原样，未添加执行尝试或新调用授权。

## 调用预览（不是授权）

| 岗位 | 模型 / 协议 | 最多次数 | 输出Token参数 | 费用 | 依赖 |
|---|---|---|---|---|---|
| storyboard_director | gpt-5.6-sol / chat | 1 | 1536 | unknown | head_writer |
| content_reviewer | deepseek-v4.1-flash / chat | 1 | 2048 | unknown | head_writer, storyboard_director |

两项总计最多2次、输出请求参数合计3584 Token；输入Token及价格依据unknown，未外查价格。
输出参数不是供应商账单硬上限；超时或校验失败仍可能收费。自动重试0、媒体0、自动模型或供应商切换禁止。
只有新的明确授权才可运行；预览未生成可执行调用许可，已有旧授权没有消费或变更。

## storyboard_director

供应商：relay_08f53a09；任务上限120.0秒；供应商等待60.0秒。

| 实际输入 | 来源产物 | 版本 | 是否冻结 |
|---|---|---|---|
| brief | brief / 6cc0d4e800e8425098fcda8f58e4f1ee | 1 | True |
| facts | facts / a5f4b718239b498e84ffeb216c64cb14 | 1 | True |
| art_direction | art_direction / ea9422a4346c4149a0409e037445d1b7 | 1 | True |
| script | script.json / 25cc962ea69f4103ae3a08d15a1b47b1 | 1 | True |

完整来源SHA256、投影规则及输入值哈希见[机器预览](downstream-preview.json)。
两岗位的script输入均按现有script_text适配器从冻结script.json的分段正文与事实ID确定性转换；不另行润色。
narration.md已冻结并保持逐字一致，原岗位契约不将它作为额外独立输入。

实际输入、完成依赖及script阶段确认均可解析；可生成单任务签名，但当前仍未获得新的调用授权。
任务保留原等待标记，没有运行调度器刷新状态或启动请求。

## content_reviewer

供应商：relay_5cac7f40；任务上限120.0秒；供应商等待60.0秒。

| 实际输入 | 来源产物 | 版本 | 是否冻结 |
|---|---|---|---|
| brief | brief / 6cc0d4e800e8425098fcda8f58e4f1ee | 1 | True |
| facts | facts / a5f4b718239b498e84ffeb216c64cb14 | 1 | True |
| evidence | evidence / 44a0604e7950499aa00dadd25ea94fea | 1 | True |
| script | script.json / 25cc962ea69f4103ae3a08d15a1b47b1 | 1 | True |

完整来源SHA256、投影规则及输入值哈希见[机器预览](downstream-preview.json)。
两岗位的script输入均按现有script_text适配器从冻结script.json的分段正文与事实ID确定性转换；不另行润色。
narration.md已冻结并保持逐字一致，原岗位契约不将它作为额外独立输入。

尚缺依赖：storyboard_director。原DAG要求先完成GPT分镜，再执行DeepSeek审核。
虽然当前文稿和证据输入已具备，分镜输出版本尚不存在，因此不伪造单次授权签名；未来分镜完成后必须重生成并核对授权快照。

## 本轮执行与停止边界

外部模型0、付费请求0、媒体上传0；未重跑开场或主编剧，未启动分镜/审核。
离线预览前后原项目状态完全一致（冻结确认是此前用户明确授权的状态变化）；任务、尝试和执行授权保持未变。
本轮仅文稿测试范围的人工确认，不表示独立事实审核或C整体通过，不进入D。等待用户另行授权。
