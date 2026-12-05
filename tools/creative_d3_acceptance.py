"""Zero paid calls. Import real C.12/C.13 files; disclose all isolated test fixtures."""
import json
import subprocess
from pathlib import Path
from trendflow.config import ROOT
from trendflow.creative_memory import CreativeLibrary
from trendflow.gateway.config import atomic_json
from trendflow.collaboration.artifacts import file_hash

OUT=ROOT/'reports/creative/d3'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    library=CreativeLibrary();records=[]
    try:
        known=json.loads((ROOT/'examples/creative/preferences.json').read_text(encoding='utf8'))
        library.profile.seed(known)
        def add(path,kind,name,description,*,tags=(),model=False,projects=(),active=False,license_note='Original project-generated asset; local use only; not approved for public redistribution'):
            a=library.import_file(path,{'kind':kind,'name':name,'description':description,'topic':'Ada Lovelace知识解说',
                'source':'C.12/C.13 actual local production record','rights':'allowed','license_note':license_note,
                'lifecycle':'active' if active else 'candidate','generated_by_model':model,'user_confirmed':active and not model,
                'tags':list(tags),'projects':list(projects)})
            if projects:
                merged=list(a['metadata']['projects'])
                for project in projects:
                    if project not in merged:merged.append(project)
                if merged!=a['metadata']['projects']:a=library.update(a['id'],{'projects':merged})
            records.append(a);return a
        c12=ROOT/'reports/collaboration/c12/host-preview';c13=ROOT/'reports/collaboration/c13/v3_host-candidate'
        originals={str(p):file_hash(p) for base in (c12,c13) for p in [base/'out/final.mp4',*sorted((base/'src').glob('*'))] if p.is_file()}
        v1=add(c12/'out/final.mp4','visual','Ada V1真实候选','真实10秒视频；用户C.13明确指出图文遮挡、转场与后半段节奏问题',tags=['知识解说','图文遮挡'],projects=[{'project_id':'9a0bbf508bdf40e1b87064ef90980c87','video_version':1}])
        v3=add(c13/'out/final.mp4','visual','Ada V3真实候选','完整视频Gemini审片pass仍有minor；未视作用户认可或24岗成片通过',tags=['知识解说','自然动画','现代编辑'],model=True,projects=[{'project_id':'4f745771c4704aa9bfacb456efdcd1b7','video_version':3}])
        source=[]
        from trendflow.collaboration import CollaborationStore
        from trendflow.collaboration.artifacts import ArtifactStore
        original_registry=CollaborationStore(ROOT/'reports/collaboration/c13/registry')
        original_pid=json.loads((ROOT/'reports/collaboration/c13/project.local.json').read_text(encoding='utf8'))['pid']
        original_sources={a['content_hash']:a for a in original_registry.artifacts(original_pid) if a['creator_role']=='animation_engineer' and a['evidence_source']=='real'}
        for p in sorted((c13/'src').glob('*')):
            if p.suffix in ('.html','.css','.js','.mjs'):
                original=original_sources[file_hash(p)];ArtifactStore(original_registry).verify(original_pid,original['artifact_id'])
                source.append(add(p,'animation','Ada V3动画源码 '+p.name,'真实Codex源码交付中的组件，确定性render(t)，需保留关联模块和实测语音接口；候选未自动投产',tags=['自然动画','转场','知识解说'],model=True,
                    projects=[{'project_id':original_pid,'path':p.relative_to(c13).as_posix(),'artifact_id':original['artifact_id'],'artifact_version':original['version'],'artifact_sha256':original['content_hash']}]))
        original_registry.close()
        # Reuse original licensed catalog and verify its license evidence, not a guessed URL.
        from trendflow.music.library import AssetLibrary
        catalog=AssetLibrary()
        try:music=next(a for a in catalog.search(professional_only=True) if a['metadata'].get('name')=='Deep Urban')
        finally:catalog.close()
        m=music['metadata']
        audio=library.import_file(music['absolute_path'],{'kind':'audio','name':'Deep Urban 已授权音乐','description':'专业背景音乐，已有真实节拍和能量分析；未推断用户喜欢',
            'source':m['source_url'],'rights':'allowed','license_note':m['license_name']+'; '+m['platform_conditions'],
            'license_proof':m['evidence_sha256'],'lifecycle':'active','tags':['专业音乐','知识解说'],'parameters':{'existing_analysis':{k:m.get(k) for k in ('bpm','beats','onsets','downbeats','energy_curve','sections','duration_seconds','moods')}}})
        records.append(audio)
        style=OUT/'original-user-style.json';atomic_json(style,{'source':'用户C.13明确创作要求','rules':['大字、自然运动、字幕安全区','不使用无意义小字、图文遮挡或PPT堆叠'],'scope':'知识解说风格参考，不强制所有项目'})
        style_asset=add(style,'style','用户确认的文字创作方向','大字、专业、舒适的知识解说画面；来自明确用户要求',tags=['大字','专业','舒适'],active=True)
        experience=add(ROOT/'docs/collaboration/c13/acceptance.md','experience','C.13制作经验与失败记录','正式动画源码交付、宿主渲染、失败收据和Gemini审片的区别；源码静态检查与可信RenderBridge分工',tags=['避坑','转场'],model=False)
        before=library.search('知识解说图文遮挡',mode='keyword',production=False,diversity=0,limit=20)
        baseline=OUT/'feedback-baseline.local.json'
        if not baseline.exists():atomic_json(baseline,{'asset_id':v1['id'],'score':next(r['score'] for r in before if r['id']==v1['id'])})
        feedback=library.feedback({'video_asset':v1['id'],'video_version':v1['version'],'source':'用户C.13第四节对第一版具体问题的明确要求',
            'origin':'user_explicit','rating':None,'dislikes':['纸张与标题交叉遮挡','第4至5秒转场突兀','旁白结束后的静态停留'],
            'intervals':[{'start':4,'end':5,'aspect':'motion','text':'用户明确要求优化4至5秒转场'}],
            'comments':'建立标题、字幕与主视觉安全区域，连续运动转场；不重复TTS。','project_id':'9a0bbf508bdf40e1b87064ef90980c87'})
        note=OUT/'known-user-feedback.json';atomic_json(note,json.loads(json.dumps(feedback,sort_keys=True)))
        add(note,'feedback','用户C.13真实负面意见','用户指出第一版图文遮挡、4—5秒转场与后半段节奏问题；没有伪造整体评分',tags=['图文遮挡','生硬转场'],active=True)
        lesson=library.feedback_experience(feedback['id']);records.append(lesson)
        after=library.search('知识解说图文遮挡',mode='keyword',production=False,diversity=0,limit=20)
        # Original source remains a candidate: byte reuse is explicitly only a preview.
        reuse=[]
        for a in source:
            dest=OUT/'reuse/animation'/Path(a['original_path']).name
            reuse.append(library.materialize(a['id'],dest,production=False,project='D3-independent-reuse-fixture',chapter='ch001'))
            if dest.suffix=='.js':subprocess.run(['node','--check',str(dest)],check=True,capture_output=True,timeout=15)
        reuse.append(library.materialize(audio['id'],OUT/'reuse/music'/Path(audio['original_path']).name,project='D3-independent-reuse-fixture',chapter='ch001'))
        library.analyze(v3['id']);library.analyze(source[0]['id']);library.analyze(audio['id'])
        semantic=library.search('专业背景音乐和自然流畅的转场动画',mode='semantic',production=False,limit=5)
        contexts={r:library.role_context(r,'专业知识解说的自然动画与专业音乐',project_id='D3-interface-fixture',chapter_id='ch002',mode='hybrid') for r in ('animation_engineer','music_director','audiovisual_reviewer')}
        blocked=False
        private=OUT/'unknown-authorization.txt';private.write_text('Explicit local authorization-negative fixture; not private user reference media',encoding='utf8')
        restricted=library.import_file(private,{'kind':'visual','name':'授权未知的隔离测试素材','source':'D3 offline rights fixture','rights':'unknown','lifecycle':'candidate'})
        try:library.materialize(restricted['id'],OUT/'must-not-exist.txt')
        except ValueError:blocked=True
        assert blocked and not (OUT/'must-not-exist.txt').exists()
        library.update(restricted['id'],{'lifecycle':'archived'})
        assert all(file_hash(Path(p))==h for p,h in originals.items())
        # Controlled edit with real licensed/style files in a separate test DB.
        # This is explicitly not a new opinion or endorsement by the real user.
        isolated=CreativeLibrary(OUT/'isolated-profile-fixture',profile_id='offline-fixture-only')
        try:
            aa=isolated.import_file(library.file(audio['id'])[1],audio['metadata'])
            ss=isolated.import_file(library.file(style_asset['id'])[1],style_asset['metadata'])
            preference=isolated.profile.add({'key':'acceptance.preference','text':'隔离测试偏好A，不是实际用户意见',
                'tags':['专业音乐'],'origin':'user_explicit','source':'controlled offline fixture only','status':'active','confidence':1})
            first=isolated.search('知识解说',mode='keyword',diversity=0)[0]['id']
            isolated.profile.edit(preference['id'],{'text':'隔离测试偏好B，不是实际用户意见','tags':['大字']})
            second=isolated.search('知识解说',mode='keyword',diversity=0)[0]['id']
            preference_edit_changed=first==aa['id'] and second==ss['id']
            isolated.profile.purge(preference['id'])
            assert preference_edit_changed
        finally:isolated.close()
        before_score=json.loads(baseline.read_text(encoding='utf8'))['score'];after_score=next(r['score'] for r in after if r['id']==v1['id'])
        result={'real_local_files':len(records),'categories':sorted({a['metadata']['kind'] for a in records}),
            'dedup_real':library.import_file(c13/'out/final.mp4',v3['metadata'])['id']==v3['id'],
            'confirmed_preferences':len(library.profile.list()),'negative_feedback_origin':'actual user C.13 instructions, no invented rating',
            'negative_feedback_score_before':before_score,'negative_feedback_score_after':after_score,
            'negative_feedback_lowered_score':after_score<before_score,'semantic_backend':semantic[0]['backend'],
            'preference_edit_immediate':'verified with real assets in isolated fixture; not a new user opinion',
            'preference_edit_changed_ranking':preference_edit_changed,
            'semantic_results':[{'name':r['metadata']['name'],'score':r['score']} for r in semantic],
            'per_role_contexts':{k:{'asset_kinds':[a['kind'] for a in v['assets']],'assets':len(v['assets']),'bytes':len(json.dumps(v,ensure_ascii=False).encode())} for k,v in contexts.items()},
            'reused_files':len(reuse),'source_reuse_grade':'candidate_preview_static_Node_checks_only; not production approval',
            'source_original_artifact_hashes_verified':len(source),
            'unauthorized_blocked':blocked,'historical_hashes_unchanged':True,
            'remote_model_calls':0,'tts_calls':0,'media_uploads':0,'money':'no new paid services used',
            'D2_interface':'project_id + chapter_id accepted; D.2 executor is absent at the inspected baseline, no full D.2 production claim'}
        assert result['negative_feedback_lowered_score']
        atomic_json(OUT/'acceptance.local.json',result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:library.close()


if __name__=='__main__':main()
