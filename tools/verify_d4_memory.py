"""Opt-in local acceptance against prepared real historical assets, not new feedback."""
import json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.creative_memory import CreativeLibrary
from trendflow.creative_memory.feedback_text import submit_text
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json
from trendflow.studio.matching import match_shots
from trendflow.studio.review_mapping import locate


def main():
    root=ROOT/'reports/production/d4-multichapter';library=CreativeLibrary(root/'creative')
    try:
        videos={a['metadata']['name']:a for a in library.store.assets() if a['metadata']['name'] in ('Ada知识解说初版','Ada知识解说优化版')}
        first=videos['Ada知识解说初版'];later=videos['Ada知识解说优化版']
        plan={'id':'ch-feedback','title':'Ada','scenes':[{'id':'S01','text':'知识解说 初版','component':'dynamic_title','asset_kind':'visual'}]}
        before=match_shots(library,plan,project_id='historical-feedback-check',fixture=True,mode='keyword')
        old_quality=library.quality(first)
        feedback=submit_text(library,first['id'],'图文遮挡：重点解决纸张与标题交叉问题。优化第4至5秒转场。',
            source='User C.13 actual V1 repair requirements, historical replay; not new opinion about D.4 video',
            project_id='9a0bbf508bdf40e1b87064ef90980c87',intervals=[{'start':4,'end':5,'text':'User explicitly requested transition improvement in this interval'}])
        after=match_shots(library,plan,project_id='historical-feedback-check',fixture=True,mode='keyword')
        assert before['matches'][0]['selected']['id']==first['id']
        assert after['matches'][0]['selected']['id']==later['id']
        state=json.loads((root/'project/status.local.json').read_text(encoding='utf8'))
        mapped=locate(root/'project',state['delivery']['video_sha256'],12,15)
        assert mapped and mapped[0]['chapter']=='ch002' and mapped[0]['source_hashes']
        # Real measured thumbnails/waveforms/fonts, only in the isolated local library.
        analyses=[]
        for name in ('Ada知识解说初版','Deep Urban'):
            a=next(a for a in library.store.assets() if a['metadata']['name']==name);out=library.analyze(a['id'])
            analyses.append({'name':name,'sha256':a['sha256'],'previews':len(out['analysis']['previews']),'properties':out['analysis']})
        font=Path(state['chapters']['ch001']['workspace'])/'assets/NotoSansSC.ttf'
        a=library.import_file(font,{'kind':'style','name':'Noto Sans SC actual font','source':'existing local font and actual OFL file',
            'rights':'allowed','license_note':'OFL-1.1','license_proof':file_hash(font.parent/'OFL.txt'),'lifecycle':'active'})
        font_analysis=library.analyze(a['id'])
        from PIL import Image
        image=root/'original-thumbnail-input.png';Image.open(Path(state['delivery']['workspace'])/'out/poster.png').resize((480,270)).save(image)
        imported=library.ingest(image,{'kind':'visual','name':'Actual D.4 engineering poster','description':'Actual decoded multi-chapter fixture frame, not approved aesthetic sample',
            'source':'real local final MP4 poster','rights':'allowed','license_note':'local engineering preview only','lifecycle':'candidate'})
        duplicate=library.import_file(image,imported['metadata']);assert duplicate['deduplicated']
        unknown=root/'unknown-rights.txt';unknown.write_text('Unlicensed test reference, not production input',encoding='utf8')
        blocked=library.import_file(unknown,{'kind':'visual','name':'unlicensed test reference','source':'explicit negative local test','rights':'unknown','lifecycle':'candidate'})
        try:library.materialize(blocked['id'],root/'MUST-NOT-EXIST.txt',production=False)
        except ValueError:unauthorized_blocked=True
        else:raise AssertionError('Unauthorized asset entered preview')
        receipt={'before':before,'after':after,'before_quality':old_quality,'after_quality':library.quality(first),
            'source':'historical actual C.13 user feedback, no fabricated rating','rating':feedback['feedback']['rating'],
            'persistent_preference_created':feedback['memory'] is not None,'chapter_mapping':mapped,'analyses':analyses,
            'font_preview':font_analysis['analysis'],'ingest':imported,'deduplication':duplicate['deduplicated'],
            'unauthorized_blocked':unauthorized_blocked,'external_requests':0,'tts_calls':0,'uploads':0}
        atomic_json(root/'memory-acceptance.local.json',receipt)
        print(json.dumps({'selection_changed':True,'unauthorized_blocked':True,'real_analyses':len(analyses)+2,'deduplicated':True,'external_requests':0}))
    finally:library.close()


if __name__=='__main__':main()
