"""Read actual local media and create non-billable, explicitly pending Ada inputs."""
import hashlib,json,sqlite3
from pathlib import Path
from trendflow.agents import AgentRegistry
from trendflow.agents.context_builder import inspect_media
from trendflow.collaboration import CollaborationStore,Scheduler
from trendflow.agents.runtime import AgentRuntime
from trendflow.credentials import minimax_key
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.voice import VoiceDirection
from trendflow.gateway.config import atomic_json


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(root,pid):
    root=Path(root);out=root/'reports/collaboration/c10';out.mkdir(parents=True,exist_ok=True)
    store=CollaborationStore(root/'data/collaboration');s=Scheduler(store,AgentRuntime(AgentRegistry()))
    try:
        script=max((a for a in store.artifacts(pid) if a['artifact_type']=='script.json'),key=lambda a:a['version'])
        document=json.loads(s.artifacts.verify(pid,script['artifact_id'])[1].read_text(encoding='utf8'))
        text='\n'.join(x['text'] for x in document['segments'])
        assets=[];fonts=[]
        for name,author,url,license_name in [('NotoSansSC.ttf','Adobe / Noto project','https://github.com/notofonts/noto-cjk','OFL.txt'),
                ('Archivo.ttf','The Archivo Project Authors','https://github.com/Omnibus-Type/Archivo','Archivo-OFL.txt')]:
            path=root/'output/TrendFlow-AutoFA-V0.5/assets/fonts'/name;lic=path.with_name(license_name)
            license_text=lic.read_text(encoding='utf8')
            assert 'SIL OPEN FONT LICENSE Version 1.1' in license_text
            assert 'PERMISSION & CONDITIONS' in license_text
            assert 'font software' in license_text.lower()
            # Parse and load actual font tables; no face/identity claims.
            from PIL import ImageFont
            font=ImageFont.truetype(str(path),24);font.getmask('Ada 1843 据IET资料')
            row={'id':path.stem,'url':url,'author':author,'license':'SIL OFL 1.1; keep bundled copyright/license; no reserved-name misuse or stand-alone font sale',
                'event':'Font asset only; not historical person imagery','sha256':sha(path),'permission_status':'bundled OFL local license checked; project design candidate'}
            assets.append(row);fonts.append({**row,'license_sha256':sha(lic),'decoded':True})
        atomic_json(out/'font-assets.local.json',assets)
        c=sqlite3.connect((root/'media-library/catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
        music=[];tracks=[]
        for digest,path,raw in c.execute('select sha256,path,metadata_json from assets'):
            metadata=json.loads(raw);file=Path(path)
            if not file.is_absolute():file=root/'media-library'/file
            assert sha(file)==digest
            decoded=inspect_media(file,'audio')
            evidence=root/'media-library'/metadata['evidence_file'];assert sha(evidence)==metadata['evidence_sha256']
            details=json.loads(evidence.read_text(encoding='utf8'));snapshots={}
            if metadata.get('production_class')=='professional_external':
                snapshots={'license':root/'output/TrendFlow-Music-V0.5.2/source-review/mixkit-license.html',
                    'terms':root/'output/TrendFlow-Music-V0.5.2/source-review/mixkit-terms.html'}
                assert sha(snapshots['license'])==details['license_snapshot_sha256']
                assert sha(snapshots['terms'])==details['terms_sha256']
                snapshots={k:sha(p) for k,p in snapshots.items()}
                # Existing measured analysis is reused with its uncertainty intact.
                energy=[max(0,min(1,10**(float(e['db'])/20))) for e in metadata['energy_curve']]
                tracks.append({'id':digest,'bpm':metadata['bpm'],'beats':metadata['beats'],
                    'energy':energy,'sections':[json.dumps(v,ensure_ascii=False) for v in metadata['sections']],
                    'license':metadata['license_name']+'; online social video scope; restrictions retained in rights inventory'})
            music.append({'name':metadata['name'],'sha256':digest,'decoded':decoded,
                'license':metadata['license_name'],'rights_evidence_sha256':sha(evidence),
                'license_snapshot_checks':snapshots,'source_url':metadata.get('source_url'),
                'approved_platforms':metadata.get('approved_platforms',[]),
                'restrictions':details.get('restrictions',[]),'analysis_basis':metadata['analysis_basis'],
                'production_class':metadata.get('production_class'),'selected_for_Ada':False})
        c.close()
        music_analysis={'tracks':tracks}
        import jsonschema
        jsonschema.validate(music_analysis,s.registry.get('music_director').input_schema['properties']['music_analysis'])
        atomic_json(out/'music-analysis.local.json',music_analysis)
        # payload_for is pure. MiniMaxProvider.preview performs synthesis and MUST NOT be used here.
        provider=MiniMaxProvider(out/'tts-cache',allow_paid=False)
        payload=provider.payload_for(VoiceDirection(text))
        tts={'preview_only':True,'new_requests':0,'paid_authorized':False,'max_requests_after_new_authorization':1,
            'script_artifact_id':script['artifact_id'],'script_version':script['version'],'script_sha256':script['content_hash'],
            'text_sha256':hashlib.sha256(text.encode()).hexdigest(),'characters':len(text),
            'voice_configured':bool(provider.voice_id),'credential_present':bool(minimax_key()),
            'endpoint':provider.base_url+'/t2a_v2','model':provider.model,'region':provider.region,
            'payload_without_private_voice_id':{**payload,'voice_setting':{**payload['voice_setting'],'voice_id':'configured locally; hash-bound below'}},
            'voice_id_sha256':hashlib.sha256(str(provider.voice_id).encode()).hexdigest(),
            'cost':'unknown','request_timeout_seconds':120,'automatic_retries':0,
            'script_status':'candidate latest manuscript; final confirmation/review still required',
            'execution':'Existing prepare_narration/Prosody pipeline only after new TTS authorization and hash recheck',
            'measurement':'Decode actual returned audio to PCM; sample count for duration; provider word/sentence boundaries only. No estimated speech timeline generated.'}
        provider.client.close()
        atomic_json(out/'tts-preview.local.json',tts)
        # Register actual non-media inventory, not the fonts/music files or private references.
        registered=[]
        for kind,name,value,role in [('assets','font-assets.local.json',assets,'asset_researcher'),
                ('music_analysis','music-analysis.local.json',music_analysis,'music_director')]:
            schema=s.registry.get(role).input_schema['properties'][kind]
            jsonschema.validate(value,schema)
            slot='c10-input/'+kind
            found=[a for a in store.artifacts(pid) if a['slot']==slot and a['content_hash']==sha(out/name)]
            a=found[-1] if found else s.artifacts.register(pid,out/name,kind,slot=slot,parents=[script['artifact_id']],schema=schema)
            registered.append({'kind':kind,'artifact_id':a['artifact_id'],'sha256':a['content_hash'],'version':a['version']})
        result={'fonts':fonts,'music':music,'registered_inputs':registered,
            'speech_timeline':'not generated: no matching real narration; no paid TTS authorization',
            'video':'technical preview may be host-generated; not Codex delivery or final narration acceptance',
            'private_references':'unchanged; processing/redistribution permission not established; no upload'}
        atomic_json(out/'media-inventory.local.json',result)
        return result,tts
    finally:store.close()


if __name__=='__main__':
    from trendflow.config import ROOT
    result,tts=prepare(ROOT,'39f058e1af684dc993da664c228b3684')
    print('Fonts',len(result['fonts']),'decoded music',len(result['music']),'TTS requests',tts['new_requests'])
