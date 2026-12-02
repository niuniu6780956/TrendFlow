"""Production 001: editorial documents only; no paid/network/render side effects."""
import json, hashlib, shutil
from pathlib import Path
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
P=Path('D:/TrendFlow-Productions/Buffett-001')

SOURCES=[
 ('S01','去世公告','https://www.berkshirehathaway.com/news/dec0126.pdf','2026-12-01','death-announcement.pdf'),
 ('S02','主席交接公告','https://www.berkshirehathaway.com/news/sep1826.pdf','2026-09-18','chair-transition.pdf'),
 ('S03','2023股东信及芒格纪念文','https://www.berkshirehathaway.com/letters/2023ltr.pdf','2024-02','2023-letter.pdf'),
 ('S04','2014股东信及五十周年回顾','https://www.berkshirehathaway.com/letters/2014ltr.pdf','2015-02','2014-letter.pdf'),
 ('S05','1989股东信','https://www.berkshirehathaway.com/letters/1989.html','1990-03','1989-letter.html'),
 ('S06','2008股东信','https://www.berkshirehathaway.com/letters/2008ltr.pdf','2009-02','2008-letter.pdf'),
 ('S07','2025感恩节来信','https://www.berkshirehathaway.com/news/nov1025.pdf','2025-11-10','2025-thanksgiving.pdf'),
 ('S08','2024股东信','https://www.berkshirehathaway.com/letters/2024ltr.pdf','2025-02','2024-letter.pdf'),
 ('S09','内布拉斯加大学人物百科','https://plainshumanities.unl.edu/encyclopedia/doc/egp.ind.009.html',None,'unl-biography.html'),
 ('S10','哥伦比亚商学院价值投资史','https://business.columbia.edu/heilbrunn/about/valueinvestinghistory',None,'columbia-value.html'),
 ('S11','白宫授勋典礼及原始逐字稿','https://obamawhitehouse.archives.gov/photos-and-video/video/2011/02/15/2010-presidential-medal-freedom-ceremony','2011-02-15','white-house-ceremony.html'),
 ('S12','2025捐赠公告','https://www.berkshirehathaway.com/news/jun2725.pdf','2025-06-27','2025-giving.pdf'),
 ('S13','1988股东信','https://www.berkshirehathaway.com/letters/1988.html','1989-02','1988-letter.html'),
 ('S14','2007股东信','https://www.berkshirehathaway.com/letters/2007ltr.pdf','2008-02','2007-letter.pdf'),
 ('S15','新华社报道','https://www.xinhuanet.com/20261202/96d57edced85452bb3959604937a829b/c.html','2026-12-02','xinhua.html'),
 ('S16','白宫周记及公有领域标注','https://obamawhitehouse.archives.gov/photos-and-video/video/2011/07/22/west-wing-week-72111-or-two-minute-warning/index__q_page=7.html','2011-07-21','white-house-week.html'),
]

# Original spoken narration. Fact IDs and directing notes never enter TTS/subtitles.
CHAPTERS=[
 ('00','一个时代的落幕',40,['S01','S12'],None),
 ('01','一个对金钱着迷的少年',70,['S09','S03','S11'],'''1930年，巴菲特出生在内布拉斯加州的奥马哈。大萧条笼罩着美国，钱，既是生活的工具，也是这个孩子特别关心的东西。
他卖过汽水，送过报纸，也做过小生意。但这不是一个毫无资源的穷孩子逆袭的神话。他的父亲经营证券业务，后来当选国会议员。家庭环境，让他很早就接触到股票和商业。
1942年，十一岁的巴菲特买下人生第一只股票。价格先跌，后来回升，他卖出了，赚到一点钱。这次经历后来被反复讲述。真正值得记住的，不是一次买卖的价格，而是他开始面对一个会贯穿一生的问题：眼前的涨跌，到底说明了什么？
送报让他积累本金，阅读让他积累判断。少年时期的巴菲特还没有答案，但已经养成一种习惯：把赚到的钱留下，再为它寻找下一份工作。'''),
 ('02','找到自己的投资哲学',70,['S09','S10','S05'],'''年轻时的巴菲特，也在寻找能看懂市场的方法。转折来自一本书，以及书的作者，本杰明·格雷厄姆。
他到哥伦比亚大学学习，1951年取得硕士学位。格雷厄姆教给他的，不是一张预测明天涨跌的地图，而是另一种看股票的方式：股票背后，是一家真实的企业。
屏幕上的报价会变，工厂、客户和盈利能力，却不会跟着每一次报价一起改变。价格是你付出多少，价值是你判断自己得到什么。两者之间留下余地，才可能承受判断出错。这就是安全边际。
假如你估计一门生意值一百元，用七十元买入，只是一个便于理解的示意。真实企业没有印好的价值标签，估值也从来不是保证书。
1956年，他回到奥马哈，开始经营投资合伙事业。他真正开始管理的，不只是自己的积蓄，还有别人交到他手里的信任。'''),
 ('03','从纺织厂到商业帝国',100,['S04','S14'],'''巴菲特后来最著名的公司，起点却是一次他承认犯错的收购。
1965年，他取得伯克希尔·哈撒韦的控制权。这是一家纺织企业，价格看起来便宜，生意却越来越难做。机器需要更新，竞争不断加剧。把钱继续投入，不等于能够获得好回报。
这也暴露了便宜的陷阱：如果一门生意的经济条件持续恶化，低价格可能只是问题的入口。巴菲特没有把纺织业务变成永远的赢家。伯克希尔后来退出了这项业务，但保留了公司的名字。
真正改变方向的，是把资本移往别处。1967年，伯克希尔收购国民赔偿保险公司。保险先收保费，之后才支付赔款，中间暂时保管的资金，叫浮存金。
它不是凭空出现的免费财富。赔付义务始终存在；承保如果亏损，资金也会变得昂贵。只有纪律、储备和投资能力一起成立，这种结构才可能成为优势。
随后，糖果、零售、能源、铁路等业务，逐渐进入伯克希尔的版图。这里既有整家公司，也有上市公司的部分股权，不能混为一谈。
与其把它想成一张不断扩大的股票清单，不如想成一条资本流动的河。成熟企业产生现金，现金再寻找新的用途。经营者负责各自的生意，总部负责重要的资本配置。
一座纺织厂没有突然变成商业帝国。变化发生在一次次决定里：哪些地方继续投入，哪些地方停止投入，以及什么时候承认，原来的路已经走不通。'''),
 ('04','巴菲特与芒格',80,['S03','S05','S14'],'''这种改变，并不是巴菲特一个人完成的。1959年，他认识了同样来自奥马哈的查理·芒格。
巴菲特擅长从便宜里寻找机会。芒格不断把另一个问题推到他面前：如果企业本身不够好，便宜究竟能帮你多久？
在2023年的股东信中，巴菲特回忆，芒格曾劝他放弃反复购买平庸的便宜企业，把目光转向价格合理的优质企业。这是他的回忆，我们不把它改造成两人当年的现场对白。
喜诗糖果，是理解这次转变的一个窗口。人们买糖，不只是在买糖的重量，也在买品牌、习惯和送礼时的信任。好的生意，可能不需要不断吞进巨额新资本，就能持续产生现金。
护城河不是一句赞美，而是一个需要反复验证的问题：竞争者为什么不能轻易把客户和利润夺走？如果答案变了，再熟悉的企业，也可能失去优势。
芒格于2023年去世。巴菲特后来把他称作伯克希尔的建筑师。一个人的传奇，背后也可能站着一位几十年不断纠正他的朋友。'''),
 ('05','财富背后的长期主义',120,['S13','S06','S04','S08'],'''人们喜欢把巴菲特的成功，归结为两个字：复利。但时间不会把任何选择都变成好选择。
一百元每年增长百分之十，十年后大约是两百五十九元。这个动画只是固定收益率的数学示意，不是巴菲特的实际回报，也不是对未来收益的承诺。现实里会有亏损、税费，以及企业本身的变化。
长期持有的前提，是长期理解。伯克希尔在1988年开始大量买入可口可乐，看重的是消费者需求、品牌和生意的持续性。买到之后少交易，并不意味着可以停止观察。
到了2008年，金融危机让信心迅速消失。伯克希尔向高盛、通用电气提供资金，拿到的包括带有特殊条款的优先证券。这不是普通投资者在手机上买入同一只股票，就能复制的交易。
他能出手，既因为愿意在恐慌中判断，也因为此前保留了行动能力。现金在平静时可能显得迟钝，在危机里却可能决定，一个人究竟是在选择，还是被迫出售。
但巴菲特不是从未看错。收购德克斯特鞋业后，竞争优势迅速消失；更昂贵的地方，是他当时用伯克希尔股票支付。这意味着交出去的股份，后来可能比买来的企业值钱得多。
他也在股东信里反复谈到经营和用人失误。成功不能证明每个决定都正确，承认错误也不能自动挽回损失。但不承认，往往让代价继续扩大。
所以，长期主义不只是等。它要求你找到能持续创造价值的对象，保留承受坏消息的余地，也保留改变想法的能力。时间会放大好决定，同样也会放大坏决定。'''),
 ('06','比财富更重要的东西',120,['S07','S12','S02','S01'],'''把镜头从数字上移开，会看到另一种反差。这个人拥有巨额财富，却长期把生活留在奥马哈。熟悉的城市、日常的习惯，与越来越庞大的企业，存在于同一个人生里。
但克制的生活方式，不该被剪成一套人人照做就会发财的秘诀。巴菲特自己也谈过幸运：出生的时代、国家、身体条件和社会环境，并不是每个人都能自由选择的起点。
他的财富故事，后来还有另一个方向。2006年起，他持续向慈善基金会捐赠伯克希尔股份。到2025年的一次官方公告，已记录五家基金会此前收到的股份，按收到时的价值计算，约六百亿美元。
这个数字说的是历史捐赠价值，不是今天的现金余额，也不是所有慈善项目效果的总评。对慈善的讨论，还需要追问钱怎样使用、怎样监督，以及最终帮助了谁。
与此同时，公司必须面对一个无法靠复利绕开的现实：人会老去，组织必须接班。格雷格·阿贝尔于2026年初接任首席执行官。同年九月，巴菲特转任荣誉董事长，霍华德·巴菲特出任董事长。首席执行官与董事长，是不同的职责。
十二月一日，伯克希尔公布了他的死讯。交接先于离世发生；一个人的离开，也不意味着公司和思想在同一天停止。
回看这九十六年，我们看到的不只是一个擅长赚钱的人。还有一个不断学习、借助伙伴修正自己，并把资本和信任交给后来者的人。
他的经验无法被复制成一张稳赢的买入清单。他留下的，更像几道必须自己回答的问题：你是否理解正在做的事？犯错之后，是否愿意承认？等到时间走到最后，又希望留下什么？
一个人的财富会被统计，一个人的影响，却不会只停在数字里。'''),
]

def write_json(path,data):
 path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def main():
 for d in ['research/evidence','plans','qa','logs','rights','creative','assets','chapters']:(P/d).mkdir(parents=True,exist_ok=True)
 sources=[]
 for sid,title,url,date,filename in SOURCES:
  f=P/'research/evidence'/filename
  sources.append(dict(id=sid,title=title,url=url,publication_date=date,local_file=str(f.relative_to(P)) if f.exists() else None,sha256=hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None,accessed_client_date='2026-12-02',role='research; publication availability is not media reuse permission'))
 write_json(P/'research/sources.json',sources)
 rows=[];time=0
 for cid,title,duration,ids,text in CHAPTERS:
  if text is None:text=(P/'chapters/00-opening/script.txt').read_text(encoding='utf-8')
  cp=P/'chapters'/('00-opening' if cid=='00' else cid)
  cp.mkdir(parents=True,exist_ok=True);(cp/'script.txt').write_text(text,encoding='utf-8')
  rows.append(dict(id=cid,title=title,planned_start=time,planned_duration=duration,text=text,evidence_ids=ids,spoken_characters=len(text.replace('\n','')),han_characters=sum('\u4e00'<=c<='\u9fff' for c in text),status='voice_ready' if cid=='00' else 'draft_not_synthesized',script_file=str((cp/'script.txt').relative_to(P))))
  time+=duration
 write_json(P/'plans/narration.json',{'status':'complete editorial draft; only opening synthesized','planned_duration':time,'timing_basis':'chapter budgets only; remaining actual narration and licensed inserts not produced','chapters':rows})
 full='\n\n'.join(r['text'] for r in rows);(P/'plans/完整解说稿-纯口播.txt').write_text(full,encoding='utf-8')
 md='# 巴菲特的一生｜完整解说稿 V1\n\n非口播说明：下列时间为导演预算，不是真实合成时间；全片尚未配音。各章引用只供审核，不进入字幕或TTS。\n\n'
 for row in rows:
  md+=f"## {row['title']}（{row['planned_start']}–{row['planned_start']+row['planned_duration']}秒，预算）\n\n{row['text']}\n\n核验来源："+'、'.join(f"[{x['title']}]({x['url']})" for x in sources if x['id'] in row['evidence_ids'])+'\n\n'
 (P/'plans/完整解说稿.md').write_text(md,encoding='utf-8')
 write_json(P/'plans/script-budget.json',{'spoken_characters_including_punctuation':len(full.replace('\n','')),'han_characters':sum('\u4e00'<=c<='\u9fff' for c in full),'estimated_billable_characters_excluding_added_controls':len(full)+sum('\u4e00'<=c<='\u9fff' for c in full),'price_cny_per_10000':3.5,'price_source':'https://platform.minimax.cn/docs/pricing/overview','full_voice_authorized':False,'opening_authorization_file':'chapters/00-opening/narration/authorization.json','duration_is_estimate':True})
 shutil.copytree(ROOT/'creative',P/'creative',dirs_exist_ok=True)
 (P/'research/核验报告.md').write_text('''# 事实与证据审核

核验日期：2026-12-02（北京时间）。核心死讯已取得伯克希尔一手PDF，并与新华社当日报道核对；不是只依据用户转述。

| 事实 | 证据及位置 | 处理 |
|---|---|---|
| 美国当地12月1日去世，96岁 | S01第1页；S15 | 开场明确时间口径；不推断北京时间具体死亡时刻 |
| 未披露死亡原因 | S01 | 不写病名、抢救、临终对白、私人现场 |
| 1930年出生；父亲证券从业并任议员 | S09传记；S07本人回顾 | 不包装成毫无家庭资源的逆袭 |
| 首次买股1942年3月11日，11岁 | S03第4页；S11逐字稿 | 避免流传的1941年版本；不写未经复核的逐笔交易价/股数 |
| 1951哥大硕士、1956合伙事业、1965控制伯克希尔 | S09、S10、S04 | 传记旧文中“目前CEO”及旧财富数据不采用 |
| 1967国民赔偿收购、浮存金的义务与成本 | S04保险章节 | 浮存金不是无限免费杠杆 |
| 喜诗品牌/资本效率 | S14企业经济章节；S04回顾 | 不把解释动画当历史实拍；不把今天收益倒写到1972 |
| 1959结识芒格；2023年11月28日芒格去世 | S03第一页 | 使用本人回忆归因，不伪造现场对白 |
| 1988可口可乐；2008高盛/GE特殊证券 | S13投资表；S06固定收益章节 | 不暗示普通股票与特殊交易条款相同 |
| 德克斯特收购错误及股票支付 | S04第26页；S08错误章节 | 不混用历年机会成本估值，不报无时间口径损失数 |
| 100×1.1^10≈259.37 | 原创数学算式 | 显式标注10%固定收益率示意，不是历史实绩/收益保证 |
| 2025披露五基金会历年受赠约600亿美元 | S12第1页 | 受赠时价值，截止该公告口径；不冒充当前净资产或现金 |
| 阿贝尔2026初CEO、霍华德9月主席、沃伦荣誉主席 | S07、S02、S01 | 纠正“死亡后才交接”的潜在错误；区分CEO/主席 |

解说中的“把时间变成力量”“资本流动的河”等为原创解释/叙事隐喻，不作为巴菲特名言。中文稿未声称复制其策略必然赚钱；不提供个股买卖指令。

尚需后续核验：实际采用的全部原声逐字稿及译文、媒体剪辑上下文、当前素材全球使用范围与平台规则；不能用事实来源可靠性替代媒体版权许可。完整文案有编辑审核，尚未经过用户口播听感及十分钟整片审核。
''',encoding='utf-8')
 write_json(P/'production.json',{'task_id':'Buffett-Documentary-001','title':'一代股神谢幕：巴菲特的96年人生','workflow':'research → opening → user approval → remaining chapters','current_stage':'research_and_opening_production','web_v06':'paused by user; no Web implementation in this task','width':1920,'height':1080,'fps':30,'planned_duration':600,'opening_target':40,'full_production_requires_opening_acceptance':True,'sandbox_policy':'unchanged; external research/download via trusted host only; no credential export','heavy_parallelism':1,'storage_root':str(P),'chapters':[{k:v for k,v in r.items() if k!='text'} for r in rows]})
 local=ROOT/'output/TrendFlow-Documentary-001';local.mkdir(exist_ok=True)
 write_json(local/'current.json',{'production':str(P),'storage_reason':'C drive ~0.87GiB free; D drive ~80.46GiB free at start','no_historical_files_removed':True})
 print(json.dumps({'production':str(P),'draft_characters':len(full.replace('\n','')),'han':sum('\u4e00'<=c<='\u9fff' for c in full),'planned_seconds':time},ensure_ascii=False))

if __name__=='__main__':main()
