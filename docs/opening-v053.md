# V0.5.3 主题先行与智能排版（D3试验）

本阶段仅为D3接入新规则，等待用户确认后再推广到完整生产工作流；原有LangGraph节点、WSL权限、MiniMax Provider、音乐选择/混音与渲染引擎不重构。

## 导演接口

`trendflow.creative.CreativeDirector.prompt`规定前3秒主体、问题和继续观看理由，先主题再案例；`HookDirector.prompt/brief`提供开场结构与审核契约。镜头按真实配音时间安排，不将参考秒数硬编码成通用模板。英文仅保留必要术语与来源。D3保留D2的电影叙事风格及真实授权Fright Night片段。

## Layout Guardian

```powershell
python -m trendflow layout-review <32位task_id>
```

业务接口：`trendflow.layout.review_layout(workspace)`，返回并保存`qa/layout-review.json`。可信Playwright收集器只允许读取当前工作空间src/assets/audio，Chrome沙箱开启、外网请求阻断。每个实际输出帧时刻均测量，另采样声明事件及前后半帧；不只检查稳定帧。

重要元素使用`data-layout-id`和`data-layout-role`：headline、body-text、chart、critical-graphic、annotation、subtitle、source-label、decorative。字幕还保留原技术检查所需的`data-role="caption"`。答案卡背景标记`data-layout-obstacle="true"`。

检查变换后的DOM文字Range、SVG屏幕矩阵及区域多边形，检测越界、裁切/滚动溢出、关键图形与文字/卡片相交、文字相交、异常文字形变、过小文字、孤立标点/单字、技术术语断行及阅读时间。区域相交并不等于已像素识别出遮挡；透明孔洞和非凸形状可能产生保守警告。

有意的设计重叠必须提供精确元素ID列表`data-allow-overlap="other-id"`和具体`data-overlap-reason`，在报告中保留，不绕过独立视觉审片。Canvas/Three.js通过`window.layoutRegions(t)`声明实际投影后的viewport bounds或quad、角色、ID、surface_id与coordinate_space；未提供元数据的可见表面不能自动判为通过。WebGL区域的可靠性仍要结合真实解码图检查。

中文自然语义、适度留白、连续运动舒适度不是纯几何算法能证明的。本模块的标点、阅读时间等规则只是代理指标；对最终MP4另做独立审片。D3字幕启用`build_captions(..., semantic=True)`，最多18字符的自然语义块，仅合并原提供商边界，不插值字词时间。默认旧生产字幕行为保持不变。

## Hook Reviewer

`trendflow.hook.HookReviewer.prepare/review/finalize`以实际最终MP4解码帧和窗口内已说完的提供商词单元作为输入。跨过窗口的句子/词不补全文本。先提交3秒复述并冻结，再提供5秒材料，两个答案都冻结后才揭示预期主题；避免5秒内容污染3秒判断。

中立审片工作空间不含原题、源码、研究或作者日志。`review`接受显式模型适配器，不自动选择付费模型或其它服务。当前App Server控制面路由故障时，D3用真正独立的Codex子审片会话执行相同分阶段协议，记录材料哈希及原始回答；不冒充App Server请求成功。

输出`qa/hook-review.json`：3/5秒复述、事后对照、证据、修改项及边界。主题不清楚时路由`return_to_creative_director`。`retention_rate=null`，不生成观众留存率，也不将静帧理解评估称为真实听感/连续观看验收。

## 费用与异常记录

D3每次付费合成均经明确授权。首次代理路径请求报网络错误，无音频/账单，实际计费未知；第二次按用户单独授权使用国内直连客户端，不修改系统代理或WSL策略。成功生成新音频10.186秒，提供商报告95计费字符。两次累计上限140提交/240计费字符，未发第三次请求。动画和字幕修订复用音频缓存。

App Server握手和ChatGPT登录状态可用，但两次模型规划请求报告workspace routing discovery超时/失败；没有关闭沙箱或放开创作网络。当前Codex会话在项目目录完成D3源码并通过既有可信渲染桥实际渲染。该故障与TTS路径、渲染质量分别记录，不伪造模型成功或Token消耗。
