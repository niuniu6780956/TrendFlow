# 原DeepSeek两岗接入Claude Sonnet 5.5：离线验收

2026-12-03（Asia/Shanghai）；接续准备分支0cf44c4（原用户基线f57a1f9），对照原master 5b7483c。
用户补配本地路由并明确要求原DeepSeek岗位全部改成Sonnet。本轮没有供应商请求或真实模型调用。

## 本机配置修正及保留

检查发现用户已将deepseek_reviewer改成claude-sonnet-5-5 / relay_d067fbed / Anthropic Messages，供应商启用，x-api-key凭据存在于Windows Credential Manager，prompt_json=true，fallback为空。
原准备分支要求的专用别名claude_sonnet_55尚不存在，因此只从用户已填写的完整路由复制配置到该专用别名；除了alias字段完全一致，不另选模型/中转/协议。
本机模型配置继续被.gitignore排除，不提交密钥、凭据或config/models.yaml。

- fact_checker和content_reviewer都绑定claude_sonnet_55，实际Model ID均为claude-sonnet-5-5，协议anthropic，离线availability=ready。
- 用户已有deepseek_reviewer继续指向Sonnet，作为兼容别名保留，不恢复为DeepSeek；全部24岗已没有DeepSeek家族岗位。
- claude_director保持claude-opus-5-5 / relay_b155e108 / Anthropic。其余全部已有别名与用户配置逐字段一致。
- 供应商配置和认证未修改；网关历史观察文件SHA256未变，旧DeepSeek状态和失败证据未清除。

ready表示本地配置可解析、供应商启用、凭据存在和能力没有显式否定，不代表供应商此刻成功返回或已经完成真实结构化输出验收。
没有访问供应商目录、健康检查或推理端点。真实Sonnet文本/JSON输出仍**未测试**，不能用Opus或Mock成功替代。

## 两岗、其他22岗及原校验

对原master和准备分支的agents.yaml逐字段比较：只有fact_checker和content_reviewer的model_alias/model_family改变；其他22个角色的全部字段相同。
两岗的输入/输出Schema、事实与证据要求、权限、工具、Token预算、角色限时及提示词均未改。
原validation.py、permissions.py、runtime.py、gateway/adapters.py及两份岗位提示词的Git内容哈希相同。
新默认家族计数Claude9、Gemini7、GPT5、Codex3，仍24岗。Codex执行器、WSL及MiniMax没有修改。

详细别名解析、22岗名单、校验文件哈希和保留断言见[activation.json](activation.json)。
原[路由缺失诊断](acceptance.md)和verification.json保留为历史；后续新配置消除了本地缺别名的阻塞，没有改写旧诊断为成功。

## 离线测试

- 针对性42通过、0失败、0跳过，23.09秒。
- 相关回归343通过、0失败、0跳过，131.87秒；覆盖全部test_agent系列、Sonnet新测试、gateway/setup/secret_input、collaboration、writer、review限时/预算、usage_recovery和downstream_preview。有重叠，不累加为385。
- 测试进程禁止外部socket连接，仅允许127.0.0.1/::1/localhost；HTTP调用用MockTransport或本机延迟服务。
- 新增四个Sonnet Anthropic MockTransport用例：两岗的有效结构化交付均通过原Schema/语义校验；错误引文均被原QUOTE_NOT_IN_SOURCE拒绝。没有放宽原规则。
- fixture仅补claude_sonnet_55；家族计数随岗位配置更新。两项历史Chat传输测试显式选Chat fixture，继续保留max_tokens=4096、限时180/240和单次执行断言，不把它们作为Sonnet原生Schema支持证明。
- 未重跑全量或Node vendor测试，既有已知失败记录保留。日志logs/sonnet-routing-targeted.txt和logs/sonnet-routing-regression.txt仅在本地。

## 原项目状态及后续边界

原项目、任务、产物、所有旧尝试/事件/许可和工作区文件哈希均核对未变，总尝试仍8。
最新content_reviewer真实尝试仍为2d68ca3b…的DeepSeek截断失败，无正式审核报告；冻结两稿和正式5镜分镜保持原版本/哈希。
没有调用retry-task、authorize或run；旧DeepSeek独立许可不适用于当前新模型绑定。未来真实Sonnet审核必须重建版本绑定预览并另获对应授权。
离线门槛通过后，将准备提交8cfd500通过保留两条父历史的merge合入master；原5b7483c和准备分支全部提交仍可追溯。
本轮只完成离线接入及合并，不宣称C协作验收通过，不运行上游或媒体，不进入D。
