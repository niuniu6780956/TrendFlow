"""Prepare original-source research, an unconfirmed external draft and scoped preview.

No model/TTS/media requests, binding edits or production authorization are issued.
"""
import json
from pathlib import Path
import runpy
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.collaboration.artifacts import file_hash
from trendflow.collaboration.store import digest
from trendflow.gateway.config import atomic_json
from trendflow.studio.prepared import load


def write_preparation(path,value):
    path=Path(path)
    if path.exists() and json.loads(path.read_text(encoding='utf8'))!=value:raise ValueError('Existing preparation changed; create a new version, never overwrite a user draft')
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8',newline='\n')


def prepare():
    base=ROOT/'examples/production/e1';base.mkdir(parents=True,exist_ok=True)
    result=runpy.run_path(str(base/'cache_probe.py'))['run']()
    write_preparation(base/'example-results.json',result)
    url='https://docs.python.org/3.11/library/functools.html#functools.lru_cache'
    evidence=[
        {'id':'CACHE-E1','url':url,'body':'官方文档核对摘要：lru_cache是保存近期函数调用结果的记忆化包装，重复参数可以复用结果，参数必须可哈希。短摘录：most recent calls。中文部分为本轮整理，不是逐字引文。','retrieved_at':'2026-12-06'},
        {'id':'CACHE-E2','url':url,'body':'官方文档核对摘要：适用于复用近期结果，不适合直接缓存带副作用或结果随时间变化的函数。短摘录：functions with side-effects。缓存持有参数及返回值的引用，需要考虑内存。短摘录：arguments and return values。中文部分为转述。','retrieved_at':'2026-12-06'},
        {'id':'CACHE-E3','url':'local://TrendFlow/examples/production/e1/cache_probe.py','body':'本轮真实本地Python示例：输入三，第一次返回九，缓存misses为1、hits为0；相同输入再次返回九，misses仍为1、hits为1。没有测量加速倍数。结果文件sha256='+file_hash(base/'example-results.json'),'retrieved_at':'2026-12-06'}]
    facts=[{'id':'F1','statement':'按Python文档，LRU缓存复用近期调用结果。','source_id':'CACHE-E1','quote':'most recent calls','verification_status':'source_claim'},
        {'id':'F2','statement':'文档不建议直接缓存带副作用的函数。','source_id':'CACHE-E2','quote':'functions with side-effects','verification_status':'source_claim'},
        {'id':'F3','statement':'缓存持有参数和返回值引用，需要考虑内存占用。','source_id':'CACHE-E2','quote':'arguments and return values','verification_status':'source_claim'},
        {'id':'F4','statement':'本轮本地示例中，三的平方两次返回九；首次miss，第二次hit。','source_id':'CACHE-E3','quote':'相同输入再次返回九，misses仍为1、hits为1','verification_status':'source_claim'}]
    segments=[('S1','同一道计算，为什么要反复做？',[],'直接提出重复计算问题'),
        ('S2','按Python文档，LRU缓存会复用近期结果。',['F1'],'来源限定与机制'),
        ('S3','三的平方是九：第一次计算，再次命中缓存。',['F4'],'可验证例子'),
        ('S4','文档也提醒：别直接缓存有副作用的函数。',['F2'],'适用边界'),
        ('S5','缓存还会占用内存。',['F3'],'克制收束')]
    script={'title':'为什么重复计算可以用缓存','genre':'explainer','duration_seconds_estimate':30,
        'segments':[{'id':sid,'text':text,'fact_ids':ids,'purpose':purpose} for sid,text,ids,purpose in segments],
        'limitations':['本轮公开资料整理与待确认双稿，不是研究员或主编剧模型产物','30秒为制作目标，尚无真实语音实测，不估造字幕和供应商时间边界','示例不是性能测试，不承诺固定加速倍数','所有source_claim保留来源限定，仍需原内容审核']}
    write_preparation(base/'evidence.json',evidence);write_preparation(base/'facts.json',facts);write_preparation(base/'script.json',script)
    narration='\n'.join(s[1] for s in segments)+'\n'
    existing=base/'narration.md'
    if existing.exists() and existing.read_text(encoding='utf8')!=narration:raise ValueError('Existing narration changed; create a new version')
    existing.write_text(narration,encoding='utf8',newline='\n')
    files={}
    for name,file,kind in [('evidence','evidence.json','evidence'),('facts','facts.json','facts'),('script','script.json','script.json'),('narration','narration.md','narration.md')]:
        p=base/file;files[name]={'path':p.relative_to(ROOT).as_posix(),'sha256':file_hash(p),'kind':kind,'version':1,'source':'本轮按用户请求整理官方资料与本地示例；待用户确认的外部输入，不是Agent交付','review_status':'unreviewed'}
    manifest={'version':1,'origin':'E.1 external research/draft preparation requested by user; not Agent model output','opening_source':'用户E.1创作要求：先显示重复计算核心问题；本轮原创可视化方案，不占用开场导演调用','inputs':files}
    target=base/'prepared-content.json'
    # Identical reruns do not create a new version or pretend a fresh call.
    write_preparation(target,manifest);checked=load(target,AgentRegistry(),root=ROOT)
    config=json.loads((ROOT/'examples/intelligence/python-cache-30s.json').read_text(encoding='utf8'))
    config['requirements'][1]='只使用CACHE-E1/E2官方资料、CACHE-E3真实本地例子及本版F1–F4；不得新增未经核对的事实或固定加速倍数。'
    config.update(prepared_content_manifest=target.relative_to(ROOT).as_posix(),evidence_file=(base/'evidence.json').relative_to(ROOT).as_posix(),
        output_dir='reports/production/e1-cache-30s')
    config['requirements'] += ['路线A：已确认的外部研究与双稿作为输入，跳过研究员、开场导演、主编剧，不伪造其报告。',
        '画面采用重复计算→缓存写入→命中旁路→适用边界；直接使用三的平方实例，禁用Ada纸张主题。',
        '连续对象动画：相同的3进入计算通路得到9，9写入缓存；第二个3经缓存旁路取得原9。对象位置和速度连续，不用多页卡片替代叙事。',
        '色彩语义：深蓝灰空间基底，浅色大字，青绿表示命中，暖琥珀表示首次计算。字幕独立底部安全区，不遮挡主图，避免装饰性小字。',
        '正式镜头时间依据本次真实PCM与供应商边界；30秒粗编排不是实测字幕。配音结束后仍须有意义的机制或边界视觉总结。']
    target_config=base/'production.json'
    if target_config.exists():
        old=json.loads(target_config.read_text(encoding='utf8'))
        if old!=config:atomic_json(ROOT/'reports/studio/e1/config-history'/(digest(old)+'.json'),old)
    target_config.write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding='utf8',newline='\n')
    print('External draft prepared; confirmed:',checked['confirmed'],'characters:',len(''.join(s[1] for s in segments)),'model/TTS/uploads:0')
    return checked


if __name__=='__main__':prepare()
