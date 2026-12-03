# master复验：全量回归与六套隔离验收

2026-12-03（Asia/Shanghai）；基线master `8674cdb38d72c63b9cbbb642da505b2c0b9080e6`，版本0.5.5c1，仍为C阶段。
本轮未改模型绑定、岗位配置、原校验或生产任务；没有进入D。真实验收失败后未重试、换模型或切备用。

## 24岗离线加载

| 检查 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: |
| AgentRegistry加载、角色Schema及权限/提示词静态检查 | 24 | 0 | 0 |

加载通过不等于全部能力可用。离线availability为20个ready、4个capability_missing：art_director、music_director、visual_reviewer、audiovisual_reviewer，缺少所需媒体能力的验证记录。
Codex的离线ready仅识别现有执行器绑定，不能替代后述真实线程/文件验收。
[逐岗结果](roles-offline.json)保留各岗位绑定和本地能力状态，没有据此声称24岗全部真实验收通过。

## Python及Node/vendor回归

| 套件 | 通过 | 失败 | 跳过 | 耗时 | 退出码 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 全量Python pytest -q | 534 | 0 | 1 | 394.234秒 | 0 |
| 原package.json定义的Node/vendor套件 | 13 | 32 | 0 | 8.641秒 | 1 |

Python实际命令为`.venv\Scripts\python.exe -m pytest -q --junitxml=reports/reverification-8674cdb/pytest.xml`，共535项。
唯一跳过为tests.test_render_integration::test_real_render，原因是未设置TRENDFLOW_TEST_RENDER=1；不将它记为通过。没有另行启用该渲染测试。

Node使用现有Node v24.22.3，在vendor/motion-showreel-audio/scripts运行原脚本等价命令`node --test --test-concurrency=1 test/*.test.mjs`，文件通配符展开为全部11个现有测试文件；未安装或升级依赖。
这是当前默认测试进程环境的结果。该进程无法解析Playwright，部分测试缺少可执行依赖并出现ENOENT；另有ENAMETOOLONG和ERR_ASSERTION。不能仅据此断定所有失败都是业务回归或全部机器未安装Playwright。
历史Windows符号链接EPERM、章节页面404及配置过运行时的旧失败仍保留；本轮未宣称这些旧问题已修复，也不将未观察到的错误写成已复现。
没有修改、跳过或隐藏失败测试；未修复vendor或全局PATH以制造通过。

[Python结果](python-tests.json)、[Node失败测试名与环境错误](node-tests.json)包含独立计数，不与旧343项/42项相加。
原始日志和JUnit仅留本地reports/reverification-8674cdb，不上传运行日志。

## 六套真实/执行器验收

用户明确授权每套最多一次。先完成上述回归，再顺序验收Sonnet、Opus、GPT、Gemini Writer、Gemini Media和Codex；Sonnet失败后继续其他独立项。
使用现有Windows网关、原供应商/协议及Windows Credential Manager；配置对象原样复制到隔离Registry，仅将测试观察写入隔离目录，不更改生产模型状态或凭据。

| 别名 | 实际请求Model ID | 协议 | 供应商回报ID | 结果 | 次数 | 耗时 | 输入/输出Token |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| claude_director | claude-opus-5-5 | Anthropic Messages | claude-opus-5-5 | 文本通过 | 1 | 9.859秒 | 26 / 3 |
| claude_sonnet_55 | claude-sonnet-5-5 | Anthropic Messages | 未报告 | 503，upstream_no_available_accounts；审核JSON未通过 | 1 | 3.016秒 | unknown / unknown |
| gpt_planner | gpt-5.6-sol | OpenAI Chat Completions | gpt-5.6-sol | 文本通过 | 1 | 5.937秒 | 5720 / 7 |
| gemini_writer | gemini-4-neon | Gemini Native | gemini-4-neon | 文本通过 | 1 | 11.156秒 | 14 / 1 |
| gemini_media | gemini-4-neon | Gemini Native | gemini-4-neon | **文本通过，音视频未验证** | 1 | 15.484秒 | 14 / 1 |
| existing_codex | gpt-6.1-sol（原执行器配置） | 官方App Server / WSL2 | 未开始模型回合，无回报ID | 临时夹具沙箱挂载阻塞 | 执行器1次，模型回合0 | 32.562秒 | 未报告，未开始模型回合 |

### 网关输出的可验证性

四项文本验收使用现有LiveRunner最小测试：提问2+3，仅回答数字，预期为5，请求输出上限各64 Token。
四项都取得完整响应，按原协议解析通过且最终可见文本均为`5`；stop_reason/finish_reason分别为end_turn、stop、STOP、STOP，模型回报ID均与请求ID匹配。
这里只验证供应商回报的标识和完整文本，不将其扩展为所有专业能力、JSON、多轮或媒体验收。

Sonnet优先执行独立content_reviewer合成Alpha夹具，使用原输入/输出Schema、原逐字证据及事实校验。
输入是明确合成资料，不是原Ada生产文稿；不注入任何模拟供应商响应。目标为输出原结构的完整content-review.json，请求max_tokens=4096、默认读取60秒、隔离任务120秒。
API返回503“无可用账号”，没有产生可审核的JSON，Schema及语义校验未通过/未进入，没有发布正式报告。
仅保留该唯一失败，未切到Opus、旧DeepSeek或其他号池；原生产审核未重跑。
[合成输入](sonnet-synthetic-inputs.json)与[每套参数、终止原因、实际可见输出和响应哈希](model-acceptance.json)供核对；原始供应商响应留本地，不上传隐藏推理、鉴权信息或完整RPC日志。

### Codex执行器及阻塞边界

沿用existing_codex_factory / CodexAppServerExecutor，固定原模型gpt-6.1-sol、Ubuntu-24.04 / trendflow、ChatGPT认证、原WSL2沙箱和deny_all执行许可；没有启用CLI备用或提升权限。
WSL官方登录及code-mode-host检查通过，执行器启动1次。临时小任务预期在隔离目录新建proof.json，内容为`{"acceptance":"TRENDFLOW_CODEX_SINGLE","sum":5}`，并回报完成标记。
创建线程即失败：bwrap挂载临时目录中narration路径时返回No such file or directory，错误发生在加载AGENTS指令/环境阶段。
本次最小临时夹具没有准备该现有沙箱保护规则需要的路径；这是本次夹具初始化/沙箱挂载阻塞，不能据此宣称原生产工作区执行器一定故障。
没有开始turn，无模型用量和可验收文件；不记为Codex任务通过。按本轮一次限制，没有补目录后再次启动、改沙箱或更换执行器。
错误中的本机绝对路径已脱敏为`<PROJECT>`，实际原始错误留本地。

## Token、费用和生产保护

网关API实际请求5次，四项文本通过、Sonnet一次503；Codex执行器启动1次但模型回合0次。无自动重试、备用切换、媒体上传或TTS。
已报告网关Token小计输入5774、输出12；Sonnet503用量未知，不能把小计当完整账单。GPT缓存命中4228是输入明细，不另加。
所有实际金额、单价、缓存折扣及失败请求收费状态均unknown；没有访问账单API，不按0计，也不把输出参数当金额上限。

已逐字段/逐哈希核对全部网关别名（含兼容别名）、供应商、agents、生产模型、WSL/语音配置均未改变。
原项目任务、产物、许可、事件、旧尝试和全部旧工作区文件哈希一致，生产历史尝试仍8→8；冻结两稿、正式5镜分镜及原审核失败状态保持原样。
[不变性证据](unchanged-proof.json)及[汇总](summary.json)分别记录本轮隔离验收和原生产记录，不把本轮测试当原C任务完成。
本轮只补验收文档，无业务代码或模型配置修改；完成推送后停止，不进入D。
