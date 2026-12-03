# C.3 Node/vendor工具链：分类修复与完整回归

2026-12-03（Asia/Shanghai）；保持原生产任务、全部模型绑定及审核校验不变。此专项没有模型请求。

## 逐项定位和修复

| 问题 | 分类与证据 | 修复 |
| --- | --- | --- |
| Playwright依赖解析失败 | 测试环境；项目host_runtime能解析现有安装，vendor默认进程不能 | tools.run_vendor_tests为进程设置现有TRENDFLOW_AUDIO_MODULES，不安装或升级依赖 |
| ffmpeg/ffprobe/sh ENOENT | 测试环境PATH缺口；本地.tools/music-runtime及Git安装实际存在 | 固定使用已有ffmpeg/ffprobe、Git sh和现有Node；只改子进程PATH，不改全局环境/生产配置 |
| Windows ENAMETOOLONG | 夹具把约40KB正文拼到node -e参数 | 测试目录写短临时脚本再exec，保留完整首尾/长度断言 |
| 符号链接EPERM | 普通Windows目录symlink受权限限制 | 用绝对目标directory junction，不提升权限；真实外部路径仍被原localFile安全校验拒绝 |
| 章节404/READY等待 | Windows夹具用endsWith('/render.mjs')识别渲染器失败，误入真实渲染简陋缓存夹具 | path.basename跨平台识别；真实章节验收仍执行，没有移除任何验收断言 |
| URL路径/静态服务 | 路径需要URL编码、缺页应立即报告；原startsWith目录前缀有边界歧义 | 编码路径片段；导航30秒限时并检查状态；目录边界和realpath限制；坏编码400，逃逸/缺页404，有实际HTTP用例 |
| 页面异常后临时目录泄漏 | 生产renderer错误清理缺陷；ffmpeg进程结束前Windows文件仍被占用 | 等待受控taskkill完成后清理，rm有界重试；不发布失败成片，不删用户目录 |
| Windows SIGINT测试无法清理 | 操作系统差异：TerminateProcess不能执行JS信号处理器 | renderer增加仅父进程IPC的合作取消；Windows测试走真实受控IPC取消，POSIX仍用SIGINT，保留退出码/无成片/无锁无临时段断言 |
| chmod(0555)夹具在Windows仍可写 | 测试假设缺陷，不是音频业务故障 | 用输出PNG路径处的目录碰撞制造跨平台真实写失败，不删断言、不跳过 |
| 图片写失败抛裸EISDIR | 生产错误处理缺陷；清理旧图遇目录时未转换明确失败 | 明确could not write错误，不移除目录，不把旧图片当新图，不打印伪造images成功 |
| Tone.js三用例跳过 | 已有本地Tone但测试仅查vendor/node_modules，和实际findTone搜索不一致 | 测试复用findTone(required=false)，runner指向现有.tools/music-runtime；三个原用例实际执行，不删除skip条件来伪装依赖 |

未修改锁文件、重写测试预期、删除断言或添加跳过。中断测试的Windows“合作取消”不能证明外部强制TerminateProcess也会执行JS清理，此OS边界如实保留。
没有用模拟文件替代原真实Chrome/Playwright/FFmpeg技术验收；章节缓存单测原本注入的renderer与真实最终验收仍分开保留。

## 回归证据与边界

命令：`.venv\Scripts\python.exe -m tools.run_vendor_tests`，等价于原package.json的node --test --test-concurrency=1 test/*.test.mjs，展开全部11个原测试文件，并加入90秒单测试与600秒套件限时、失败进程树清理。
脚本依赖都从既有安装解析，Node版本v24.22.3。原suite内新增一个静态服务安全/编码测试；没有删除原测试。

- 原master默认环境：13通过、32失败、0跳过，保留旧报告，不写成已消失的历史。
- C.3环境诊断遇到夹具404等待，记录一次90秒超时后主动终止自有测试进程树，未触及Codex模型进程；不记完整套件通过。
- 路径/环境修复后：99通过、3失败、3跳过，300.688秒，失败分别为页面错误清理、Windows中断清理、不可写图片夹具。
- 清理/错误路径修复后：102通过、0失败、3跳过，339.203秒；随后启用本地Tone并补静态服务测试，最终完整结果另见[node-tests.json](node-tests.json)，不能将中间数量相加。
- Tone三专项实际3通过、0失败、0跳过（约26.943秒）；图片写失败专项1通过；页面/中断专项各通过。修复过程中保留过一次EISDIR断言失败，未隐藏或放宽原“失败不发布”要求。

原始日志保留reports/c3/node；最终计数、命令、超时和日志哈希保存于node-tests.json。
最终完整套件为**106通过、0失败、0跳过**，358.437秒，退出码0，未触发总超时；包括全部原11个测试文件与新增静态服务用例，三个Tone用例均实际执行。
当前已定位问题及修复不意味着任意机器依赖齐全；脱离此进程环境、Windows强杀、其他厂商编码器等未验收路径不冒称通过。
