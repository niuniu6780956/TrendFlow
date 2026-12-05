"""Prepare only local inputs. Actual rendering MUST use `trendflow produce` CLI."""
import json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.collaboration import CollaborationStore
from trendflow.collaboration.artifacts import ArtifactStore,file_hash
from trendflow.gateway.config import atomic_json
from trendflow.creative_memory import CreativeLibrary
from trendflow.studio.components import COMPONENTS

OUT=ROOT/'reports/production/d4-multichapter'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    registry=ROOT/'reports/collaboration/c12/registry';store=CollaborationStore(registry);pid='9a0bbf508bdf40e1b87064ef90980c87'
    records=store.artifacts(pid);artifacts=ArtifactStore(store)
    def formal(prefix,kind):
        a=next(a for a in records if a['slot'].startswith(prefix+'/') and a['artifact_type']==kind)
        _,p=artifacts.verify(pid,a['artifact_id'])
        return {'path':str(p),'sha256':a['content_hash'],'kind':kind,'version':a['version'],'source':'actual C.12 immutable registered output',
            'review_status':'unreviewed','registry':str(registry),'production_id':pid,'artifact_id':a['artifact_id']}
    base={'script':formal('head_writer_revision','script.json'),'narration':formal('head_writer_revision','narration.md'),
        'board':formal('storyboard_revision','storyboard.json'),'review':formal('preproduction_review_revision','content-review.json')}
    source=ROOT/'reports/collaboration/c13/v3_host-candidate'
    for name,path,kind in [('voice',source/'audio/narration.wav','audio'),('timeline',source/'narration/timeline.json','speech_timeline'),
        ('captions',source/'narration/captions.json','captions'),('voice_receipt',source/'narration/production-ready.json','voice_receipt')]:
        base[name]={'path':str(path),'sha256':file_hash(path),'kind':kind,'version':1,'source':'actual unchanged C.13 narration handoff, reused from C.12'}
    store.close()
    library=CreativeLibrary(OUT/'creative')
    try:
        library.profile.seed(json.loads((ROOT/'examples/creative/preferences.json').read_text(encoding='utf8')))
        for i,color in enumerate(('#70e0bb','#f5be69','#80b6ff')):
            p=OUT/f'original-geometry-{i}.svg'
            p.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="650"><rect width="900" height="650" fill="#112632"/><circle cx="{320+i*90}" cy="280" r="180" fill="{color}"/><path d="M100 530L800 530" stroke="#f1f4e8" stroke-width="10"/><circle cx="750" cy="150" r="45" fill="#f1f4e8"/></svg>',encoding='utf8')
            library.import_file(p,{'kind':'visual','name':f'原创工程几何素材{i+1}','topic':'知识解说工程组件','description':'本轮宿主原创几何图；不是用户私人参考图或正式Agent美术交付',
                'source':'D.4 engineering fixture original geometry','rights':'allowed','license_note':'Original procedural test graphic; local engineering use','lifecycle':'active','tags':['原创','知识解说','几何']})
        from trendflow.music.library import AssetLibrary
        music=AssetLibrary()
        try:track=next(t for t in music.search(professional_only=True) if t['metadata'].get('name')=='Deep Urban')
        finally:music.close()
        m=track['metadata'];library.import_file(track['absolute_path'],{'kind':'audio','name':'Deep Urban','description':'已验证许可的专业背景音乐','source':m['source_url'],
            'rights':'allowed','license_note':m['license_name']+'; '+m['platform_conditions'],'license_proof':m['evidence_sha256'],'lifecycle':'active','tags':['专业音乐','知识解说']})
        # Real historical videos for later feedback selection checks; no invented rating.
        for label,path in [('初版',ROOT/'reports/collaboration/c12/host-preview/out/final.mp4'),('优化版',source/'out/final.mp4')]:
            library.import_file(path,{'kind':'visual','name':'Ada知识解说'+label,'topic':'Ada知识解说','description':'真实历史'+label+'，仅工程候选，不代表用户认可',
                'source':'actual historical C.12/C.13 output','rights':'allowed','license_note':'Local generated historical test video; no public redistribution','lifecycle':'candidate',
                'tags':['知识解说'],'projects':[{'project_id':pid if label=='初版' else '4f745771c4704aa9bfacb456efdcd1b7'}]})
    finally:library.close()
    labels=['动态图形与真实输入','组件与素材协作','章节缓存与局部修订']
    titles={'dynamic_title':'Ada Lovelace','chapter_open':'章节开场 · 真实输入','text_reveal':'据IET生平资料记述','number_roll':'工程参数示例','image_motion':'原创视觉素材 · 本地复用',
        'timeline':'同一真实时间轴','chart':'三章时长 · 实际配置','flowchart':'从输入到可播放视频','comparison':'统一风格 · 局部变化','code_demo':'确定性源码接口',
        'transition':'连续运动转场','background':'层次与空间','subtitle_safe':'标题与字幕各有空间'}
    chapters=[]
    for index,names in enumerate((COMPONENTS[:5],COMPONENTS[5:9],COMPONENTS[9:])):
        scenes=[]
        for j,name in enumerate(names):
            scenes.append({'id':f'S{j+1:02d}','start':j*12/len(names),'end':(j+1)*12/len(names),'component':name,'text':titles[name],
                'query':'知识解说原创几何素材','asset_kind':'visual','tags':['原创','几何'],
                'params':{'value':30,'unit':'FPS / 实际工程参数','values':[12,12,12],'entry':'slide','exit':'fade'}})
        chapters.append({'id':f'ch{index+1:03d}','title':labels[index]+' / 既有旁白重复回放','duration':12,'files':base,'scenes':scenes})
    manifest=OUT/'imports.local.json';atomic_json(manifest,{'version':1,'fixture':True,'entry_stage':'voice','source':'User D.4 explicitly authorized engineering fixture; reused real narration, no new Agent production',
        'chapters':chapters,'external_budget':0})
    atomic_json(OUT/'config.local.json',{'topic':'TrendFlow多章节组件与缓存工程验收（既有旁白复用）','duration':36,'chapter_seconds':12,'entry_stage':'voice','import_manifest':str(manifest),
        'output_dir':str(OUT/'project'),'style':'modern_editorial','team':'reduced','width':1920,'height':1080,'fps':30})
    atomic_json(OUT/'patch.local.json',{'reason':'D.4 explicit single-chapter visual patch test, not a fabricated user aesthetic rating',
        'scenes':{'S01':{'params':{'position':{'x':20,'y':-20},'easing':'sine'}}}})
    print(json.dumps({'config':str(OUT/'config.local.json'),'creative_root':str(OUT/'creative'),'duration':36,'chapters':3,'external_calls':0},ensure_ascii=False))


if __name__=='__main__':main()
