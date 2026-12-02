# V0.4.2 低资源语义向量

按 Ryzen 5 4500U（6核6线程）、Radeon集显、无CUDA配置。默认仅使用multilingual-e5-small的通用ONNX INT8，CPUExecutionProvider，intra-op线程2、inter-op线程1、顺序图执行、批量4、最大256 tokens（含query前缀和特殊token）。禁用ORT线程空转、CPU arena、预打包额外副本和tokenizer并行。

## 安装与按需运行

```powershell
./.venv/Scripts/python.exe -m pip install -e '.[semantic]'
$env:PYTHONPATH=(Get-Location).Path
# 只下载固定版本的118.3MB量化ONNX和17.1MB分词器，并校验SHA256
./.venv/Scripts/python.exe tools/setup_e5_cpu.py
# 只为新增/有效内容变化的新闻计算，重复运行直接命中SQLite缓存
./.venv/Scripts/python.exe -m trendflow news embed
./.venv/Scripts/python.exe -m trendflow news vectors
# 只使用缓存向量生成待核实的主题相关候选，不合并文章/事件事实
./.venv/Scripts/python.exe -m trendflow news cluster
# 显式选择TF-IDF备用，不自动悄悄切换
./.venv/Scripts/python.exe -m trendflow news embed --backend tfidf
./.venv/Scripts/python.exe -m trendflow news cluster --backend tfidf
# 与采集衔接；推理受共享资源门控制，不能同时进入受托视频渲染
./.venv/Scripts/python.exe -m trendflow news scan --embed e5-onnx-int8
./.venv/Scripts/python.exe -m trendflow news watch --embed e5-onnx-int8
```

首次性能验收使用现有真实新闻176条；脚本为 `tools/benchmark_semantic.py`，结果在`output/TrendFlow-Semantic-V0.4.2/`。不能把缓存扫描标为重新推理。`cold`阶段使用生产库副本与空向量缓存；`changed`在独立副本中人工更正一条真实文章摘要来验证缓存失效，不污染生产新闻。模型下载为公开文件，不使用付费API、账号Token或远程推理。

## 模型来源与正确用法

固定分发仓库`Xenova/multilingual-e5-small`，revision `761b726dd34fb83930e26aab4e9ac3899aa1fa78`。仅下载：

- `onnx/model_quantized.onnx`，SHA256 `f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193`
- `tokenizer.json`，SHA256 `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39`

这是通用CPU量化ONNX，不使用上游的AVX512/VNNI专用导出。没有下载PyTorch/pickle权重、BGE-M3或CUDA运行时。基座为intfloat/multilingual-e5-small，MIT许可证；原作者及转换者归属不变。模型文件位于已忽略的`models/`，不重复塞进交付ZIP占用磁盘。

按官方卡片，对对称聚类任务所有文本加`query: `，attention-mask均值池化再L2归一化，384维。正文使用标题和最多1800字符摘要/可用正文输入，分词后严格截断256，不把字符数当token数。保留原新闻原文，不在原新闻表截断内容。

官方依据：
- [基座模型卡片和池化/前缀说明](https://huggingface.co/intfloat/multilingual-e5-small)
- [ONNX量化分发仓库](https://huggingface.co/Xenova/multilingual-e5-small)
- [ONNX Runtime线程管理](https://onnxruntime.ai/docs/performance/tune-performance/threading.html)

## 增量缓存与资源释放

SQLite新增`vector_models/vector_cache/article_vectors/vector_runs/tfidf_models/semantic_pairs`。缓存键绑定模型revision、权重及tokenizer哈希、前缀、池化、最大token数和预处理版本；新闻输入键绑定有效内容哈希及实际输入文本。发布日期/浏览量等无关元数据变化不必重算正文向量。校验BLOB checksum与有限数值；命中即复用，模型根本不加载。

每次任务启动短生命周期独立CPU子进程；模型仅在首个未命中批次时加载。逐批提交缓存，任务完成删除session并退出整个进程树，确保本机资源归还；不会常驻后台模型。超时、取消、内存限额会终止子进程树，已成功的缓存批次保留。

父进程以100ms间隔监控完整进程树（包含Windows虚拟环境启动壳和实际解释器）。报告峰值工作集RSS、Private Bytes、CPU时间、按整机6逻辑CPU归一化占用；RSS含共享页，原生峰值求和可能略高，末尾不足100ms的CPU可能漏计。它不是整机所有软件的CPU/内存峰值。首次只量到启动壳的数据已标无效，不能用于结论。

默认可用内存至少1536MiB，推理进程树工作集上限1536MiB。模型新增下载后至少保留2GiB磁盘；日常小量向量缓存写入至少保留1GiB。实测中C盘可用空间从约3.86GiB降至约1.83GiB，初始统一2GiB保护曾阻止后续小量缓存任务。模型文件135.4MB、向量BLOB约3MiB，其它系统盘用量变化没有完整归因；未清理任何系统/用户文件。已区分下载与小量缓存写入的磁盘预算，低于1GiB仍停止。D盘空间较多，可由用户后续整体迁移工作目录；此阶段未擅自迁移项目。

推理与受托`RenderBridge`共用跨进程OS文件锁，任一工作占用时另一方排队。还检查启动前已有的原始render.mjs/ffmpeg进程。锁随崩溃释放，不靠遗留PID文件。此约束覆盖TrendFlow受托入口；无法阻止用户在外部手动启动不遵守该门的程序。原render.mjs引擎不改，Codex WSL断网/文件隔离不改。

## TF-IDF及BGE-M3边界

轻量备用采用4096维固定哈希词基，英语词和中文二元组，初始新闻库拟合并持久化IDF；后续仅转换变化新闻，不隐式重拟合整库。代价是语料长期漂移需要显式新的IDF模型revision；哈希碰撞和跨语言召回较弱。不是冒充神经语义向量。

BGE-M3仅保留扩展类与配置，默认disabled、auto_download=false，调用会明确NotImplementedError，不占用当前机器资源。

## 聚类质量边界

不分配完整N×N常驻距离矩阵，按行计算相似度，complete-link阈值分组，限制最多2000条。E5初始固定阈值0.88，TF-IDF为0.35；两者均输出未核实主题候选，verified=0，不合并新闻，不作为同一事实判断。

预先固定30对真实新闻作弱标注核查：9对相关、21对不相关，包含同模型衍生版、同产品相关报道和刻意相似的不同事件。由助手审阅标题/已有元数据给出标签，未获独立人工金标，阈值没有在该集合调参。E5准确率50%、precision33.33%、recall66.67%；TF-IDF准确率80%、precision80%、recall44.44%。这说明当前E5阈值过宽，不能用于自动判定同一事实；不是模型通用性能或整个176条新闻的“聚类准确率”。

整库事件聚类准确率为null：当前没有独立人工事件簇金标。需要人工复核标签、分离校准集/测试集并按事件/实体约束评估后，才能给出可靠准确率。保留所有得分、标签理由和原始链接供复核，不虚报高准确率，也不因性能不错而擅自放开自动事实合并。
