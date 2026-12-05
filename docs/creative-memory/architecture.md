# D.3 Creative Memory 架构与使用

## 边界

`trendflow.creative_memory`是独立的本地应用模块；原`trendflow.creative`导演模块保留。复用SQLite、ArtifactStore、VectorStore、E5 CPU模型、资源互斥锁及FFmpeg/Pillow，没有新服务器或付费分析端点。模型绑定、WSL隔离、工具禁网、角色Schema和专业审核门禁不变。

资产和长期偏好由用户管理，模型意见只作为候选。素材合法、模型审片pass、技术验收通过、用户喜欢是不同记录，不能互相替代。

```mermaid
flowchart LR
    F[真实本地文件 / 已登记生产产物] --> L[CreativeLibrary 应用层]
    U[用户明确反馈] --> L
    L --> A[原ArtifactStore 不可变文件]
    L --> D[独立SQLite 资产与偏好版本]
    L --> V[原VectorStore / 本地E5缓存]
    P[UserCreativeProfile] --> D
    D --> R[按角色有限检索 / 授权与确认过滤]
    V --> R
    R --> S[创作记忆快照 / 哈希与来源]
    S --> B[生产brief新版本及父级产物]
    B --> G[原Scheduler精确许可]
    G --> C[AgentRuntime出站前复核]
    C --> E[原模型与审核流程]
    E -->|显式接入后，只沉淀候选| L
```

## 数据与版本

默认库在`data/creative/`，本地验收在`reports/creative/d3/`，均不提交公开仓库。

- `creative.sqlite3`保存资产当前版本、不可变历史、偏好历史、真实反馈、使用及检索审计。向量复用原`vector_models/vector_cache`，另以资产ID/版本绑定索引，不读写新闻数据。
- `artifacts/`复用原ArtifactStore保存实际文件。普通生产仍是20MB上限；只有创作库显式选择512MiB上限，并改为流式复制和哈希。文件增长越界、哈希异常或目标冲突时拒绝，已存在历史对象不删除。
- 六种类别为`visual / animation / audio / style / experience / feedback`。记录名称、实际路径与SHA256、主题、描述、标签、来源、许可说明/证据、候选状态、收藏、来源项目/章节/产物版本、分析结果及时间。
- 评分、使用次数、项目引用、索引和版本在`describe()` / `creative show`聚合。使用次数不参加质量评分。
- 新源码或文件注册新版本；元数据变更也登记新版本。回滚创建新的当前版本，旧版本不覆盖。归档可回滚；偏好`delete`为可回滚逻辑删除，`purge`删除该偏好的版本。已存在的生产输入和历史审计快照不擅自改写。
- 精确内容去重不会提升授权或候选状态。反馈/经验/风格JSON兼容键顺序去重；检索再按相同哈希或高度相似词项去重，并使用有限多样性惩罚。批量去重默认仅预览，`--apply`只归档重复项，保留文件与版本。

## 授权与候选

许可状态为`allowed / unknown / restricted / denied`；生命周期为`candidate / active / archived`。

生产检索和素材落盘必须同时满足：文件哈希有效、许可allowed、当前及被引用版本可用、生命周期active。后来撤销的许可不能通过读取旧版本绕过。模型产物未由用户确认时不得active，模型来源也不能通过元数据编辑抹除。去重不自动批准文件。

`license_note`记录用户声明或已有许可，不能代替法律判断；外部音乐初始化直接复用既有AssetLibrary验证过的文件和许可证据。allowed仅表示已记录的使用范围，不能扩大为任意再分发授权。私人参考图未导入或上传。

## 偏好与反馈

`UserCreativeProfile`记录key、文字、领域、like/dislike、标签、范围、来源、时间、置信度、状态和版本。优先级为：当前明确要求 > 已确认项目风格 > 长期明确偏好 > AI候选。AI候选默认不应用，需`confirm --source`才形成用户确认版本；项目偏好必须限定范围。初始化16条D.3明确偏好，重复初始化不会覆盖之后的用户编辑。

反馈必须绑定实际视频资产及版本，校验视频哈希、实测时长和评价区间；引用源码、镜头或素材必须指向已导入的版本。镜头引用还需来自实际分镜JSON。整体评分可以为空，不补造用户评分。

只有明确用户评分和反馈参与偏好质量排序；模型review或使用次数不加“用户喜欢”分。反馈可提取为逐字来源可追溯的经验候选，不自动升为永久偏好。远程AI自动总结未在本轮执行。

## 分析与检索

本地分析提供颜色/尺寸/亮度分布、前60秒场景变化候选、波形/RMS/峰值/onset候选、低置信度情绪候选、组件静态exports/参数候选。音乐原有全曲节拍及许可分析保留。

这些不是图像对象识别、语义构图理解、完整长视频理解或可靠情绪识别。候选情绪不会自动成为用户偏好；导入的源码不会在分析时执行。`remote-preview`仅读取本机路由状态，失效渠道标为暂不可用，没有远程执行路径；新远程分析须另行授权及实现相应适配。

检索支持关键词、E5语义、hybrid、类型、标签、授权状态、用户评价、收藏和适度多样性。E5使用已有CPU INT8模型与资源锁，缓存按模型和文本哈希复用，无下载或远程回退。模型缺失时，hybrid明确报告keyword降级；显式semantic模式会报错。

每岗最多5个结果，生产默认3个。按岗位领域选择相关偏好，摘要总量约3KB，不将文件正文、整个素材库或完整用户历史塞入提示。文件引用保留ID、版本、哈希与来源，本机路径不作为素材附件自动上传。

## 生产与D.2接口

显式使用`produce ... --creative-root data/creative`才接入记忆，不改变旧项目默认行为。新任务检索快照登记为生产ArtifactStore对象，再成为新brief的父级；快照文字进入既有brief.preferences，原角色输入Schema不变。精确许可绑定该版本，AgentRuntime出站前再次检查库、偏好版本、资产版本、授权及哈希；漂移时阻止请求，不悄悄更新已批准的输入。

完成后，只选择少量实际源码和视频沉淀为候选，默认授权unknown，不将审核pass视为用户确认。沉淀失败记录原因，不伪造资产或阻断已有视频交付。

`bind_brief(..., project_id, chapter_id)`、`role_context(..., project_id, chapter_id)`、`materialize(..., project, chapter, task)`和`deposit_artifacts(..., chapter_id)`均支持章节调用。当前基线e17f50d未发现D.2实现，因此仅验证了项目/章节接口、快照及真实产物引用，未声称D.2多章节生产已通过。

## CLI与应用API

```powershell
./scripts/bootstrap.ps1
# 只需要已有本地E5时安装semantic依赖；不会自动下载模型
.venv/Scripts/python.exe -m pip install -e '.[gateway,creative,semantic]'
.venv/Scripts/python.exe -m trendflow creative init
.venv/Scripts/python.exe -m trendflow creative import './my-transition.js' --metadata examples/creative/asset-metadata.json
.venv/Scripts/python.exe -m trendflow creative list
.venv/Scripts/python.exe -m trendflow creative search '自然动画与专业配乐' --mode hybrid --gallery
.venv/Scripts/python.exe -m trendflow creative context animation_engineer '科技知识解说' --project my-project --chapter ch002
.venv/Scripts/python.exe -m trendflow creative preferences list
```

`--gallery`只是浏览，可能展示候选和授权未知项；默认search为可用于生产的素材过滤。下列ID/文件需替换为自己的实际记录：

```powershell
.venv/Scripts/python.exe -m trendflow creative show ASSET_ID --version 1
.venv/Scripts/python.exe -m trendflow creative favorite ASSET_ID
.venv/Scripts/python.exe -m trendflow creative analyze ASSET_ID
.venv/Scripts/python.exe -m trendflow creative feedback examples/creative/feedback.json
.venv/Scripts/python.exe -m trendflow creative experience FEEDBACK_ID
.venv/Scripts/python.exe -m trendflow creative preferences edit MEMORY_ID examples/creative/preference-edit.json
.venv/Scripts/python.exe -m trendflow creative preferences add examples/creative/preference-candidate.json
.venv/Scripts/python.exe -m trendflow creative preferences confirm MEMORY_ID --source '用户实际确认依据'
.venv/Scripts/python.exe -m trendflow creative preferences disable MEMORY_ID
.venv/Scripts/python.exe -m trendflow creative preferences rollback MEMORY_ID 1
.venv/Scripts/python.exe -m trendflow creative archive ASSET_ID
.venv/Scripts/python.exe -m trendflow creative rollback ASSET_ID 1
.venv/Scripts/python.exe -m trendflow creative deduplicate
```

资产评价用`rate ID SCORE --note`；`update ID --patch FILE`编辑标签、收藏或明确确认后的状态。候选源码可`reuse ID DEST --preview`做隔离预览，不能冒充投产；正式复用不加preview，受许可和确认门禁。所有复用失败记录实际原因。`deposit --registry DIR --production ID --artifact ID --chapter ch002`从原ArtifactStore核实后登记候选，不接受Mock伪装真实资产。

应用层示例：

```python
from trendflow.creative_memory import CreativeLibrary
from trendflow.creative_memory.integration import bind_brief

library = CreativeLibrary('data/creative')
try:
    result = library.search('自然动画', kind='animation', mode='hybrid')
    # library.profile.edit(...), library.feedback(...), library.describe(...)
    # bind_brief(library, role, actual_brief, project_id=pid, chapter_id='ch002')
finally:
    library.close()
```

运行真实本地验收：`python tools/creative_d3_acceptance.py`，要求原C.12/C.13本地文件与原素材库仍在。此工具不调用模型/TTS，不上传素材，不给未确认源码授予生产资格。详见[验收报告](acceptance.md)。
