# 信息源与访问规则（2026-12-01核对）

可信Python采集服务使用匿名GET访问公开RSS/文档化API，不调用模型，不读取浏览器登录状态、API密钥或Codex认证文件。`config/news-sources.json`中每个来源独立配置启用、频率、超时、访问间隔、采集数量和正文提取。默认1800秒。失败指数退避从60秒起，最多3600秒，服务器Retry-After及限额重置时间优先。不得用多个进程/机器突破平台限制。

| 来源 | 允许方式与原始入口 | 文档/限制依据 |
|---|---|---|
| IT之家 | [公开RSS](https://www.ithome.com/rss/) | [robots.txt](https://www.ithome.com/robots.txt)，RSS路径允许；默认不额外取正文 |
| 量子位 | [发布者RSS](https://www.qbitai.com/feed) | [robots.txt](https://www.qbitai.com/robots.txt)，不访问后台，不绕过登录 |
| Hugging Face官方博客 | [官方RSS](https://huggingface.co/blog/feed.xml) | [robots.txt](https://huggingface.co/robots.txt)；每次最多补取两篇允许的HTML正文 |
| GitHub官方博客 | [官方RSS](https://github.blog/feed/) | [robots.txt](https://github.blog/robots.txt)；保留来源提供的RSS内容 |
| Hacker News | [Firebase v0](https://hacker-news.firebaseio.com/v0/topstories.json)及item端点 | [官方API文档](https://github.com/HackerNews/API)；当前文档无速率上限，本服务仍串行0.3秒间隔并限制30条 |
| arXiv | [官方Atom查询](https://export.arxiv.org/api/query)；cs.AI/cs.LG/cs.CL | [用户手册](https://info.arxiv.org/help/api/user-manual.html)、[使用条款](https://info.arxiv.org/help/api/tou.html)：所有受控机器合计单连接、至少3秒间隔；本服务3.1秒，只保存研究元数据，不取PDF |
| GitHub热门项目 | [公开仓库搜索](https://api.github.com/search/repositories) | [官方搜索文档](https://docs.github.com/en/rest/search/search#search-repositories)、[限流规则](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)：匿名60次/小时，搜索10次/分钟。只按star排序、筛选最近push，**不是官方Trending** |
| Hugging Face模型 | [公开models接口](https://huggingface.co/api/models) | [官方OpenAPI](https://huggingface.co/.well-known/openapi.md)、[Rate limits](https://huggingface.co/docs/hub/rate-limits)：匿名公开元数据，遵守限流头，不访问gated文件、不调用推理服务 |

RSS来源没有假设私有新闻API。额外提供`JSONNewsSource`用于用户配置合法匿名公开JSON接口；默认八个来源已覆盖五类真实适配器，不需要付费新闻API。

HTTP服务有域名速率锁、进程持有的数据库采集锁、超时、响应体大小上限、ETag/Last-Modified条件请求、逐来源失败记录。APScheduler使用coalesce/max_instances=1，避免前一轮未结束时叠加采集；达到来源next_due或next_retry前不会再发送请求。多个不同数据库/不同机器并行运行需由运营者合并控制上游总请求率，第一版不提供分布式限流。

普通页面及RSS抓取先检查robots，robots不可用时保守停止。公开API按其文档访问，不把网站面向页面的robots当作API规范替代。访问控制、验证码、401/403均明确失败，不切换代理、伪造身份或登录绕过。正文提取只处理允许的article/main内容，不执行JS；保留缺失原因。

## 本机TUN网络

本机DNS会给部分公开站点返回198.18/15的TUN路由别名，最初被公网校验拦下。处理只适用于`network.py`内已审查的精确HTTPS来源域名：独立HTTPS公共DNS确认公网A记录、保持TLS证书验证，同时允许本机路由别名与公开IPv6混合返回。任意其它私网、loopback、link-local、未知域名、非标准端口仍拒绝，所有重定向重新校验。证据落到logs/news/evidence/*/dns-*.json。新来源若使用该路由须单独审查后加入列表，不能全局关闭地址检查。

此处理只在可信采集服务，未修改Codex App Server、WSL网络/文件隔离或视频渲染策略。

## 数据语义与权限

- 原标题、原URL、来源条目地址、UTC发布时间、采集时间、摘要、正文可用状态与分类保留；缺失日期为null、并标missing/unparseable。日期没有时区时不擅自猜测。
- 仓库createdAt是创建时间，pushedAt/lastModified是更新，不当作新闻发布日期；HN时间是提交时间。默认14天窗口按提供的更新时间或发布时间筛选，缺失时明确标记，不能冒充近期发布时间。
- arXiv是预印本，仓库/模型是项目元数据，未声称研究已经同行评审或公共模型一定开源。
- URL完全相同或只差已知追踪参数去重；不同来源同URL保留各自出处。标题/内容相似只建`possible_same_event`、verified=0的边，不合并事实。当前真实数据未发现满足阈值的跨平台关联，算法只在测试夹具中验证，不能伪造关联。
- 原始响应、标题、正文均为不可信外部数据；数据库固定trust_level=untrusted_external。SQL均参数化；不执行内容中的工具调用/命令，不自动把候选数据作为系统提示。未来Agent深度分析必须显式按数据边界传递并独立核实。
- 仅采集公开内容；RSS发布和API可访问不意味着获得任意转载全文的许可。数据保留本地溯源用途，发布或再利用时检查各来源授权。
