# 可复核的项目演示

## AutoFA 历史作品选映

![V0.5 AutoFA 解说画面，原片第 3–7 秒，无声](autofa-visual.gif)

| 归档作品 | 成片核对 | 公开范围与依据 |
| --- | --- | --- |
| AutoFA 知识解说（V0.5） | H.264/AAC，1920×1080，1413 帧，47.100 秒 | 仅公开 3–7 秒无声 GIF。素材清单登记原创 Canvas、原创合成音乐与音效；参考视频仅比对。页面使用 Archivo 与 Noto Sans SC，归档有两份 OFL 声明。旁白只有制作来源记录，未找到公开再分发许可 |
| D4 精品开场（V0.5.4） | H.264/AAC，1920×1080，450 帧，15.000 秒 | 保存有字体 OFL、Mixkit《Fright Night》条款与来源，音轨复用 D3。四张参考图的清单仅载明视觉参考用途，配音也缺少单独公开授权记录。本轮仅列技术数据 |

公开 GIF 由历史 MP4 解码截取，未包含音轨、参考原图或字体文件。原片 SHA-256 分别为 `9cb366351f30b496d41b195c7ad0b78493f871cf17920977784fa6bc68c01daf` 和 `3cdc130223ba29b0ca77bb66171c315c5716528bdedb0f5595fb4cd1466117f5`。两部均早于 C 阶段 24 岗交接实验。

实际 Ada 交接从确认开场进入冻结双稿，再登记五镜。五镜边界依次为 0、3.5、7.5、11.5、15.5、20 秒，可逐项比对下方 v1 摘录。正式内容审核仍待交付。


## 观看一次真实的本地渲染

[![金色圆在深蓝画布上向右移动](render-preview.gif)](trusted-render.mp4)

[下载带声音的 MP4](trusted-render.mp4) · [渲染夹具源码](../../tests/test_render_integration.py) · [C.3 原验收记录](../collaboration/c3/trusted-render.json)

这是 C.3 的宿主集成夹具。画面由 Canvas 绘制，音频是程序合成的 220 Hz 正弦波。公开版本直接复制自验收归档，SHA-256 为 `ab76da954c6f9a64d38c6ba0dddc454af00c508683fac5296c22a10d74481900`。再次完整解码成功，H.264 + AAC、640×360、15 fps、30 帧、2 秒。上方循环图从同一文件抽取用于浏览；本次没有重新制作动画。

## 跟随一次实际交接

1. GPT 给出 Ada 开场方案，经人工确认后交给 Gemini 主编剧。交接测试使用冻结的 `script.json` 与 `narration.md`。
2. GPT 分镜的原响应产生 5 个镜头。最初尝试因供应商回报用量超过请求参数而失败；项目级规则允许记录用量异常后，按原候选的格式、引用、哈希和时间轴重新验收。
3. 正式登记的 `storyboard.json` 为 v1。[分镜时间轴摘录](storyboard-excerpt.json)仅保留镜头号和起止秒数，由对应 SHA-256 的正式文件提取。下游内容审核仍阻塞。[恢复与登记证据](../collaboration/c1/usage-recovery/acceptance.md)

## 查看模型路由

安装基础环境后，在仓库根目录执行下面的只读示例。它从示例目录解析别名、实际 ID 字段和协议，全程在本地运行。真实供应商配置通过根目录中文向导管理。

```powershell
.\.venv\Scripts\python.exe -c "from trendflow.gateway import Registry; r=Registry('examples/gateway'); m=r.models['demo_writer']; print(m.alias, m.provider, m.model_id, m.protocol)"
```

## 核对 Gemini 的视频理解

实验发送完整带音轨的 6 秒合成 MP4。联合任务验证模型能将口播、单次及双次提示音分别与正确颜色、形状和位置对应；另一次时间戳任务按 ±0.5 秒容差核对事件。独立画面任务的严格解析仅通过历史回放。公开示例引用原验收结果，未重新上传媒体。[C.4 真实响应判定](../collaboration/c4/live-retest-results.json) · [岗位门禁](../collaboration/c5/gemini.md)
