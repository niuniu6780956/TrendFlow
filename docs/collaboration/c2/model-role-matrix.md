> 当前内容审核绑定已在 C.6 更新为 gpt_content_reviewer / gpt-5.6-sol / Chat。本文保留 C.2 历史快照，详见 ../c6/acceptance.md。

# C.2 当前模型岗位矩阵（离线快照）

2026-12-03；基线0591496。全部24岗与本轮开始时一致；内容审核独立绑定迁移因路由未就绪而阻塞。

| 岗位 | 家族 | 当前别名 | 实际Model ID | 协议 |
| --- | --- | --- | --- | --- |
| chief_director | Claude | claude_director | claude-opus-5-5 | anthropic |
| news_scout | Gemini | gemini_writer | gemini-4-neon | gemini |
| topic_planner | GPT | gpt_planner | gpt-5.6-sol | chat |
| researcher | Gemini | gemini_writer | gemini-4-neon | gemini |
| fact_checker | Claude | claude_sonnet_55 | claude-sonnet-5-5 | anthropic |
| story_planner | Claude | claude_director | claude-opus-5-5 | anthropic |
| hook_director | GPT | gpt_planner | gpt-5.6-sol | chat |
| head_writer | Gemini | gemini_writer | gemini-4-neon | gemini |
| copy_editor | Claude | claude_director | claude-opus-5-5 | anthropic |
| art_director | Claude | claude_director | claude-opus-5-5 | anthropic |
| storyboard_director | GPT | gpt_planner | gpt-5.6-sol | chat |
| motion_designer | Claude | claude_director | claude-opus-5-5 | anthropic |
| asset_researcher | Gemini | gemini_writer | gemini-4-neon | gemini |
| music_director | Gemini | gemini_media | gemini-4-neon | gemini |
| voice_director | Claude | claude_director | claude-opus-5-5 | anthropic |
| editing_director | Gemini | gemini_writer | gemini-4-neon | gemini |
| sound_designer | GPT | gpt_planner | gpt-5.6-sol | chat |
| animation_engineer | Codex | existing_codex | 原执行器配置，非HTTP模型 | existing executor |
| composition_engineer | Codex | existing_codex | 原执行器配置，非HTTP模型 | existing executor |
| qa_engineer | Codex | existing_codex | 原执行器配置，非HTTP模型 | existing executor |
| visual_reviewer | Claude | claude_director | claude-opus-5-5 | anthropic |
| audiovisual_reviewer | Gemini | gemini_media | gemini-4-neon | gemini |
| content_reviewer | Claude | claude_sonnet_55 | claude-sonnet-5-5 | anthropic |
| audience_reviewer | GPT | gpt_planner | gpt-5.6-sol | chat |

fact_checker仍为claude_sonnet_55，与content_reviewer共享。拟新增claude_content_reviewer为内容审核专用别名，当前未配置、未应用。
claude_director共享配置不变。claude-sonnet-5.5（小数点ID）只在兼容别名deepseek_reviewer下，不能擅自当作目标claude-sonnet-5-5。
本轮没有模型调用；此矩阵证明静态解析，不证明真实供应商可用。
