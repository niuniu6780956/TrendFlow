"""Save a concrete chapter/shot plan; all future media marked as candidates."""
from pathlib import Path
import json,shutil,hashlib
from buffett_research import P,ROOT,write_json

INTENTS=[
 ['人物肖像与96岁谢幕','官方死讯来源归因','切进2011真实授勋','保留6秒真实掌声','从现场动作接到童年示意','报纸路径引向奥马哈','远不止赚钱的主题揭晓','企业与错误的视觉对照','人物影像与传承问题','年份倒流落到1930'],
 ['奥马哈及出生年代','大萧条美国历史照片','证券从业父亲的背景','汽水与早期小生意','送报路线与本金积累','第一次买股1942','报价下降与观望','卖出及事后反思','阅读与判断习惯','钱的下一份工作'],
 ['年轻人寻找方法','格雷厄姆人物资料','哥伦比亚求学','报价与企业分离','企业现金流示意','价值并非确定标签','100与70安全边际示意','估值误差的空间','1956合伙事业','把别人信任放在手中'],
 ['纺织厂历史背景','1965取得控制权','机器更新与资本消耗','便宜与生意质量冲突','退出纺织业务','保险业务接入','收保费与赔款时间差','浮存金义务及承保成本','实业与部分持股分层版图','现金流向新的用途'],
 ['1959结识的历史节点','两人真实同框候选','便宜资产的局限','本人回忆的归因','优质企业与合理价格','喜诗糖果包装与信任','品牌而非糖的重量','利润及低再投资需求','护城河受到竞争检验','芒格离世及建筑师称呼'],
 ['时间会放大什么','100元复利数学示意','反例亏损与税费','1988可口可乐','长期理解不是停止观察','2008危机时代画面','特殊证券条款与普通股票区分','现金储备与行动能力','德克斯特与股票支付错误','承认错误和修改判断'],
 ['从财富数字回到人物','奥马哈的日常背景','时代及环境的幸运','股份捐赠的流向','2025公告历史价值口径','慈善效果与监督问题','阿贝尔及霍华德职责区分','交接先于离世','学习伙伴信任三条线汇合','真实人物影像及留白收束'],
]

def main():
 plan=json.loads((P/'plans/narration.json').read_text(encoding='utf-8'));shots=[]
 for chapter,intents in zip(plan['chapters'],INTENTS):
  d=chapter['planned_duration']/len(intents)
  for i,intent in enumerate(intents):
   shots.append({'id':f"{chapter['id']}-{i+1:02d}",'chapter':chapter['id'],'planned_start':chapter['planned_start']+i*d,'planned_end':chapter['planned_start']+(i+1)*d,'purpose':intent,'media_status':'opening production' if chapter['id']=='00' else 'planned; source-specific rights and final timings pending','evidence_ids':chapter['evidence_ids'],'motion_rule':'主体状态、视线或因果关系随叙事改变；不用逐句标题卡轮播'})
 write_json(P/'plans/shot-plan.json',{'status':'director allocation, not rendered shots','count':len(shots),'timing_basis':'preliminary narrative budgets; actual voice anchors override these bins','shots':shots})
 units=[]
 for c in plan['chapters']:
  d=c['planned_duration'];n=2 if d>90 else 1
  for i in range(n):units.append({'id':c['id']+(f'-{i+1}' if n>1 else ''),'chapter':c['id'],'duration_budget':d/n,'start_budget':c['planned_start']+i*d/n,'status':'not rendered','cache_inputs':['script','actual_voice_and_provider_timestamps','source_media_sha256_and_in_out','music_excerpt_and_rights','fonts','motion_source','final_render_spec'],'rebuild':'Only changed unit plus affected transitions; no narration regeneration for visual-only changes'})
 write_json(P/'plans/render-units.json',{'serial_workers':1,'units':units,'no_persistent_png_frame_dump':True,'strategy':'stream JPEG→FFmpeg; final concat only after opening acceptance and all chapter checks'})
 (P/'plans/总导演策划书.md').write_text('''# 巴菲特的一生｜纪录片总导演方案

当前授权：先完成研究、全片稿和40秒实际开场。开场用户验收前不制作其余章节；V0.6 Web暂停。本项目大型产物在D盘，项目仓库仅留索引与可复现制作脚本。

核心问题：来自奥马哈的少年如何成长为影响全球投资界的人物，以及影响为何超出财富。叙事的真正转折是从“找便宜”到“找好企业”，再从个人判断到伙伴与组织的传承。以成就和失误并置，避免圣人传记。

对标：学习人物纪录片以真实人物动作和档案建立信任，学习编辑式片头的超大中文、字与人物之间的空间关系；不照搬任何电影镜头、音乐或人物对白。四张用户PNG已实际查看并复制至creative/references，当前Codex会话按图创作。模型消耗无法从宿主取得的部分记未知。

考虑的结构：①按年份传记，清晰但容易流水账；②投资方法清单，信息密但人物消失；③“影响从哪里来”的选择链。采用③，以七幕年代框架帮助定位。年份只在真正转折处出现。

全片七幕与600秒预算见narration.json；70个具体镜头意图见shot-plan.json。预算不冒充实际音频时长。文稿汉字约2488，含标点2843字符，按当前开场的平均口播速率外推，纯口播约10分钟；需与真实原声留白共同校准，目标9–11分钟，不能擅自加速或截稿。其余章节未配音，不承诺已经精确600秒。

画面语言：真实肖像开门；自然色历史影像保留年代质感；炭黑/奶油白/橙红负责原创解释和关键主题。主标题144–180px，字幕52px，来源说明36–40px。人物面部设禁入区域；不以缩小字号换空间。不使用整片固定左图右文，不用装饰英文、章节编号、网页卡片。

开场变化：肖像与死讯→有日期的真实授勋画面和掌声→报纸/奥马哈的原创示意→人物与主题巨字融合→授勋真实人物动作→时间倒流与1930。原声窗口暂为6秒，中文口播在该窗口暂停，无双人声冲突；不伪造巴菲特临终现场或讲话。

现有可用视频：白宫官方直链下载的2011年授勋640×360和白宫周记1280×720。原始分辨率必须公开说明，1080p是成片规格，不把档案放大宣称为原生高清。白宫2011发布的专访原文件已获取，但本次只选用其公有领域肖像静帧，不把静帧许可泛化为整条第三方访谈授权。CNBC候选暂无再利用许可，403不绕过。

长片素材占比是导演目标：真实视频35%、原创解释35%、历史照片/时代20%、动态文字10%，随合法可得素材调整。开场实际占比在渲染后单列，不能用计划数冒充实际镜头统计。

声音：沿用现有MiniMax male-qn-jingying / speech-2.8-hd，B档克制叙事，单段自然口语，不使用逐字重音虚构参数。真实配音先行；语音时戳与音乐实际起音共同安排视觉，不能根据拍点移动字词发音。

音乐：开场可先试用已导入的专业授权Fright Night的克制片段；它是悬念性电子氛围，是否适合人物悼念由用户实际试听判断，不声称已成为最终纪录片音乐方向。不是代码原创BGM。全片需要温和怀旧、推进、危机、温暖收束等不同音乐，现库仅2首合格外部音乐，不强行循环十分钟；更多素材作为人工合法导入候选，未经许可不下载或采购。

剪辑：字幕用实际provider边界；掌声段保留原声，叙述恢复前做L-cut短淡出。原声对应的原片入出点、年代标签和成片时间均记录。片内历史蒙太奇不得暗示不同年代画面同属一场活动。原创地图和纸张是示意，不冒充1930年实拍。

资源：串行重型渲染与Embedding互斥；章节30–90秒制作单元，100/120秒叙事幕拆成两个单元。无全片Float32多总线，不留18000张PNG；章节内JPEG流给FFmpeg，临时产物只清理本任务明确生成的文件。不开新服务器、不下载模型、不改WSL安全策略。

验收：4张1080p关键构图→转场连续采样→独立审片→40秒MP4→全片解码/规格/黑屏/响度/字幕/来源/资源记录。独立审片不等于真实观众留存，无法可靠判断的中文听感与连续运动舒适度留给用户。完整十分钟制作等待用户接受开场方向。
''',encoding='utf-8')
 candidates=[
  {'id':'N01','kind':'video','url':'https://buffett.cnbc.com/warren-buffett-archive/','use':'股东大会/芒格同框/真实投资解释','status':'not acquired; HTTP403; no reuse license','next':'用户取得权利方书面授权及合法下载文件后按哈希导入'},
  {'id':'N02','kind':'video','url':'https://buffett.cnbc.com/2025-berkshire-hathaway-annual-meeting/','use':'CEO交接宣布','status':'candidate only; no license acquired'},
  {'id':'N03','kind':'photo','url':'https://commons.wikimedia.org/wiki/Category:Warren_Buffett','use':'早年及芒格合影逐文件核验','status':'candidate collection; category not a license; host original download returned403; no bypass'},
  {'id':'N04','kind':'historical_media','url':'https://www.loc.gov/pictures/search/?q=omaha%20nebraska','use':'奥马哈/时代背景','status':'candidate search; per-item date, geography and Rights Advisory pending; not acquired'},
  {'id':'N05','kind':'historical_media','url':'https://archive.org/details/prelinger','use':'纺织/铁路/大萧条时代素材','status':'candidate collection only; uploader statement is not sufficient rights proof'},
  {'id':'M01','kind':'music','url':'https://mixkit.co/free-stock-music/mood/sad/','use':'序幕克制钢琴/弦乐','status':'search entry, no invented track title; manual audition and per-track import needed'},
  {'id':'M02','kind':'music','url':'https://mixkit.co/free-stock-music/mood/reflective/','use':'童年怀旧/终幕温暖','status':'unverified candidate search entry; no file acquired'},
  {'id':'M03','kind':'music','url':'https://mixkit.co/free-stock-music/tag/cinematic/','use':'扩张推进/危机','status':'search entry; manual audition and actual license/file needed'},
 ]
 candidates.extend([{'id':f'M{i+4:02d}','kind':'music','title':title,'author':author,'duration_listing':duration,'url':url,'use':use,'status':'actual publisher listing checked 2026-12-02; file not acquired or auditioned; manual Download Free Music import required','license_url':'https://mixkit.co/license/modal/musicFree/'} for i,(title,author,duration,url,use) in enumerate([
  ('Silent Descent','Eugenio Mininni','2:40','https://mixkit.co/free-stock-music/mood/sad/','序幕庄重、钢琴弦乐候选'),
  ('Skyline','Eugenio Mininni','3:26','https://mixkit.co/free-stock-music/mood/sad/','童年及情绪回望候选'),
  ('Piano Reflections','Ahjay Stelino','3:19','https://mixkit.co/free-stock-music/mood/sad/','叙事推进候选'),
  ('Tapis','Eugenio Mininni','2:43','https://mixkit.co/free-stock-music/tag/cinematic/','危机悬念候选'),
  ('A New Life','Eugenio Mininni','1:39','https://mixkit.co/free-stock-music/tag/cinematic/','温暖终幕候选')])])
 write_json(P/'plans/media-candidates.json',{'all_unacquired':True,'candidates':candidates})
 (P/'plans/素材与音乐导入说明.md').write_text('''# 真实素材与后续授权缺口

已取得的白宫原文件及许可证据见rights/、assets/video/。它们满足本次开场的真实影像需求，但不能代替整个人生的档案覆盖。

CNBC完整股东大会和采访可供研究的公开可观看性，不等于可重剪或发布；未经授权不下载、不绕403。后续优先取得巴菲特与芒格同框、2025交接片段、早年肖像、奥马哈时代影像。候选入口详见media-candidates.json，每项当前状态明确区分。

音乐库目前只有Deep Urban和Fright Night两首合格外部曲目；另有历史代码合成项不算专业授权曲库。40秒先用已有Fright Night，不新增音乐费用。全片拟用5段不同的专业音乐：庄重序幕、怀旧童年、稳健推进、紧张危机、温暖终幕。还需用户通过允许的网页Download按钮手动导入适合片子的新曲，并附曲名作者页面、下载时许可页面、原文件路径。不能把搜索入口当作已选定/已下载的曲目，也不能为凑数量伪造曲库。

每个导入项须有URL、作者、权利方、许可及条件、适用范围/平台、历史日期、源时间、成片时间、证据关联、SHA256。缺项就保留候选状态，不进正式发布镜头。
''',encoding='utf-8')
 print('70 planned shots; 10 serial render units; no new API call')

if __name__=='__main__':main()
