"""Small public metadata/terms review. No media URLs or downloads are used."""
import hashlib,json,time
from pathlib import Path
from urllib.parse import quote
from urllib.robotparser import RobotFileParser
import httpx
from bs4 import BeautifulSoup
from trendflow.config import ROOT
from trendflow.service import save,now

OUT=ROOT/'output/TrendFlow-Music-V0.5.2'
GROUPS=[('technology_electronic','科技电子',8,'tag/technology'),('cinematic_suspense','电影悬念',6,'mood/mysterious'),('strong_beat','强节奏卡点',6,'drum-and-bass'),
    ('minimal_premium','极简高级感',4,'minimalism'),('emotional_build','情绪递进',4,'mood/dramatic'),('calm_resolution','舒缓收束',2,'mood/calm')]

def main():
    OUT.mkdir(parents=True,exist_ok=True);evidence=OUT/'source-review';evidence.mkdir(exist_ok=True)
    client=httpx.Client(timeout=35,follow_redirects=True,headers={'User-Agent':'TrendFlowMusicResearch/0.5.2 (small public metadata review; no automated media downloading)'})
    observations=[];last=0
    def fetch(url,name):
        nonlocal last
        if time.monotonic()-last<2:time.sleep(2-(time.monotonic()-last))
        last=time.monotonic();response=client.get(url)
        stamp=now();path=evidence/(name+'.html');path.write_bytes(response.content)
        meta={'url':url,'final_url':str(response.url),'status':response.status_code,'retrieved_at':stamp,'sha256':hashlib.sha256(response.content).hexdigest(),'local_path':str(path),'scope':'Public page only, not an audio asset/license receipt'}
        save(evidence/(name+'.json'),meta);observations.append(meta)
        return response
    robots=fetch('https://mixkit.co/robots.txt','mixkit-robots');parser=RobotFileParser()
    if robots.status_code==200:parser.parse(robots.text.splitlines())
    elif robots.status_code==404:parser.parse([])
    else:raise RuntimeError('Robots unavailable: no automated category metadata access')
    pages=[('mixkit-terms','https://mixkit.co/terms/'),('mixkit-license','https://mixkit.co/license/modal/musicFree/'),
        ('pixabay-terms','https://pixabay.com/service/terms/'),('pixabay-api','https://pixabay.com/api/docs/'),('uppbeat-api','https://uppbeat.io/api'),('uppbeat-license','https://uppbeat.io/uppbeat-basic-license')]
    statuses=[]
    for name,url in pages:
        try:r=fetch(url,name);statuses.append({'name':name,'url':url,'status':r.status_code})
        except httpx.HTTPError as exc:statuses.append({'name':name,'url':url,'status':'unavailable','error_type':type(exc).__name__})
    candidates=[];seen=set();groups=[]
    for category,label,goal,suffix in GROUPS:
        url=f'https://mixkit.co/free-stock-music/{suffix}/'
        if not parser.can_fetch('TrendFlowMusicResearch',url):groups.append({'category':category,'label':label,'target':goal,'candidate_count':0,'status':'robots_declined'});continue
        try:
            r=fetch(url,'catalog-'+category)
            if r.status_code!=200:groups.append({'category':category,'label':label,'target':goal,'candidate_count':0,'status':'HTTP_'+str(r.status_code)});continue
        except httpx.HTTPError as exc:groups.append({'category':category,'target':goal,'status':type(exc).__name__});continue
        soup=BeautifulSoup(r.text,'html.parser');count=0
        for heading in soup.select('h2.item-grid-card__title'):
            parent=heading.parent;title=heading.get_text(' ',strip=True);author=parent.select_one('.item-grid-music-preview__author');duration=parent.select_one('[data-test-id=duration]')
            if not author or not duration:continue
            author=author.get_text(' ',strip=True).removeprefix('by ');key=(title,author)
            if key in seen:continue
            tags=[a.get_text(' ',strip=True) for a in parent.select('a.meta-links__link')];identifier=hashlib.sha256((title+author).encode()).hexdigest()[:16]
            candidates.append({'candidate_id':identifier,'name':title,'author':author,'publisher':'Mixkit','category':category,'category_label':label,'listed_duration':duration.get_text(' ',strip=True),
                'source_url':url,'locate_url':url+'#:~:text='+quote(title,safe=''),'publisher_tags':tags,'license_url':'https://mixkit.co/license/modal/musicFree/',
                'acquisition':'manual official Download Free Music button; no undocumented API or media-link scraping','audio_imported':False,'license_receipt_obtained':False,
                'bpm':None,'onsets':[],'energy_curve':[],'excerpt_start':None,'subjective_quality':'not_auditioned','vocal_status':'unknown','rights_status':'general license reviewed; item/file receipt still required',
                'status':'real_web_metadata_candidate_only','observed_at':now(),'fit_basis':'Publisher category/tags only; not a claim of high-quality audio verification'})
            seen.add(key);count+=1
            if count>=goal:break
        groups.append({'category':category,'label':label,'target':goal,'candidate_count':count,'audio_imported_count':0,'status':'metadata_only'})
    result={'created_at':now(),'target_tracks':30,'real_unique_metadata_candidates':len(candidates),'professional_audio_imported':0,'classification_targets':groups,'candidates':candidates,
        'distinction':'Candidate URLs are not imported music, license receipts, actual audio analysis or a quality-approved30-track library','source_review':statuses,
        'automatic_media_downloads':0,'purchases':0,'subscriptions':0,'rules_note':'Mixkit forbids automated mass downloads; no public music API found. Pixabay public docs describe image/video APIs. Uppbeat API is currently registration of interest. Follow user instruction to use manual import when no usable official music API.'}
    save(OUT/'professional-candidates.json',result);save(OUT/'source-review.json',observations)
    lines=['# 专业音乐真实候选（尚未导入音频）','','目标30首按指定分类建立候选；以下都来自实际发布者目录，不等于已试听、已获逐文件授权或已入库。','','|方向|曲名|作者|目录标示时长|真实来源|','|---|---|---|---|---|']
    for row in candidates:lines.append(f"|{row['category_label']}|{row['name']}|{row['author']}|{row['listed_duration']}|[定位曲名]({row['locate_url']})|")
    lines+=['',f'真实不同候选：{len(candidates)}；已取得专业音频：0；已取得逐文件许可凭据：0。','',
        '优先人工导入少量验收素材：D1可先在科技目录试听Deep Urban；D2可先在悬念目录试听Fright Night。选择基于真实作者/分类标签，尚未听音，不表示音乐质量已验收。',
        '请使用页面正常Download Free Music按钮下载，并保留下载日期、曲名/作者页面和当时许可；不要从预览音频、隐藏CDN或未文档化接口批量提取。']
    (OUT/'候选音乐链接.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({'real_metadata_candidates':len(candidates),'professional_audio':0,'groups':groups},ensure_ascii=False));client.close()
if __name__=='__main__':main()
