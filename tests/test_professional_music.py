import asyncio,json
from pathlib import Path
import pytest
from trendflow.music.library import AssetLibrary,MusicAsset,platform_allowed,infer_sections
from trendflow.music.director import MusicRequirements,MusicDirector,excerpt_candidates
from trendflow.music.openings import availability,run_openings
from trendflow.music.openings import normalize_focus,normalize_shot_references,opening_sfx
from trendflow.music.service import MusicService
from trendflow.config import ROOT


def requirements():return {'topic':'Synthetic technology fixture','audience':'test','mood_tags':['curious'],'genre_tags':['technology'],'energy_arc':[.1,.3,.9],'duration':15,
    'bpm_min':80,'bpm_max':140,'target_platform':'bilibili','direction_reason':'Unit fixture, not real audition','narrative_focus_time':10}


def populate(tmp_path,*,origin='external',professional=True):
    library=AssetLibrary(tmp_path/'catalog');file=tmp_path/'unit.wav';file.write_bytes(b'Synthetic rights unit fixture, not a real music track')
    proof=tmp_path/'proof.json';proof.write_text('{"unit_fixture":true}')
    meta={'name':'Synthetic catalog track','author':'Unit author','kind':'music','origin':origin,'source_url':'https://example.com/unit-track','license_name':'Unit rights only',
        'license_url':'https://example.com/unit-license','commercial_conditions':'Unit test only','commercial_use_allowed':True,'adaptation_allowed':True,'attribution_required':False,
        'rights_evidence':'Synthetic local unit fixture','production_class':'professional_external' if professional else 'generated_original',
        'publisher':'Unit publisher','approved_platforms':['online_social_video'],'platform_conditions':'Synthetic test scope','genres':['technology'],'moods':['curious'],'vocal_status':'instrumental'}
    asset=library.import_asset(file,meta,proof)
    library.record_analysis(asset['id'],{'duration':80,'bpm':110,'beats':list(range(80)),'downbeats':list(range(0,80,4)),'hits':list(range(80)),
        'bars':[{'t':t,'db':(-30 if t<20 else -22 if t<35 else -10 if t<50 else -25)} for t in range(0,80,2)],'drops':[36],'breaks':[50]})
    return library,asset['id']


def test_default_now_requires_real_professional_bgm():
    config=json.loads((ROOT/'config/music.json').read_text(encoding='utf-8'))
    assert config['default_mode']=='library' and config['professional_bgm_required']
    assert not config['allow_original_bgm_fallback']


def test_commissioned_code_music_never_qualifies_as_professional(tmp_path):
    library,identifier=populate(tmp_path,origin='commissioned_original',professional=False)
    try:
        assert library.get(identifier)['release_eligible']
        assert not library.get(identifier)['professional_eligible']
        assert library.search(professional_only=True)==[]
        report=availability(identifier,identifier,'douyin',library.root)
        assert report['status']=='blocked_missing_professional_music'
        assert not any(v['new_video_generated'] for v in report['variants'])
    finally:library.close()


def test_professional_class_cannot_be_applied_to_original_audio():
    with pytest.raises(ValueError):MusicAsset.model_validate({'name':'Fake relabel','author':'unit','kind':'music','origin':'commissioned_original','production_class':'professional_external',
        'license_name':'unit','commercial_conditions':'unit','attribution_required':False,'rights_evidence':'unit','publisher':'unit','approved_platforms':['online_social_video'],'platform_conditions':'unit'})


def test_platform_scope_does_not_promote_local_preview_to_publish():
    assert not platform_allowed(['local_preview'],'douyin')
    assert platform_allowed(['online_social_video'],'douyin')
    assert platform_allowed(['online_social_video'],'bilibili')
    assert platform_allowed(['online_social_video'],'xiaohongshu')
    assert not platform_allowed(['youtube'],'tiktok')


def test_empty_library_blocks_before_models_or_tts(tmp_path,monkeypatch):
    from trendflow.music import openings
    monkeypatch.setattr(openings,'BASE',tmp_path/'output')
    monkeypatch.setattr(openings,'availability',lambda *a:{'status':'blocked_missing_professional_music','variants':[],'tts_requests':0})
    result=asyncio.run(run_openings())
    assert result['tts_requests']==0 and not list((tmp_path/'output').glob('*.mp4'))


def test_entire_song_search_prefers_measured_later_build_over_default_first15s(tmp_path):
    library,identifier=populate(tmp_path)
    try:
        candidates=excerpt_candidates(library.get(identifier),requirements())
        assert candidates and candidates[0]['start']>0
        assert any(c['start']>=20 for c in candidates)
        assert all(abs(c['end']-c['start']-15)<.001 for c in candidates)
    finally:library.close()


def test_missing_audio_analysis_is_not_filled_with_invented_bpm_or_sections():
    assert excerpt_candidates({'metadata':{'duration_seconds':80,'energy_curve':[]}},requirements())==[]
    assert infer_sections({})==[]


def test_recent_actual_usage_penalty_is_idempotent_and_clips_are_retained(tmp_path):
    library,identifier=populate(tmp_path)
    try:
        assert library.reuse_penalty(identifier)==0
        library.record_use(identifier,'unit-task','D1',22,37,'a'*64)
        library.record_use(identifier,'unit-task','D1',22,37,'a'*64)
        assert library.reuse_penalty(identifier)==pytest.approx(.35)
        assert len(library.history())==1 and library.history()[0]['clip_start']==22
    finally:library.close()


def test_top5_reports_actual_small_pool_without_padding_fake_entries(tmp_path):
    library,identifier=populate(tmp_path);root=library.root;library.close()
    report=MusicDirector(root).shortlist(requirements())
    assert len(report['top5'])==1 and report['available_count']==1
    assert report['top5'][0]['excerpt_options']
    assert report['missing_candidates_are_not_filled']


def test_requirements_reject_nonfinite_and_inverted_energy_constraints():
    for changes in ({'energy_arc':[.1,float('nan'),.9]},{'energy_arc':[-1,.1,.2]},{'bpm_min':150,'bpm_max':90},{'narrative_focus_time':16}):
        with pytest.raises(ValueError):MusicRequirements.model_validate({**requirements(),**changes})


def test_platform_excluded_track_is_not_in_top5(tmp_path):
    library,identifier=populate(tmp_path);root=library.root;asset=library.get(identifier);meta=asset['metadata'];meta['approved_platforms']=['youtube']
    with library.db:library.db.execute('UPDATE assets SET metadata_json=? WHERE id=?',(json.dumps(meta),identifier))
    library.close();report=MusicDirector(root).shortlist(requirements())
    assert report['top5']==[] and report['status'].startswith('blocked')


def test_symbolic_focus_resolves_only_against_real_provider_units():
    data,proof=normalize_focus({'narrative_focus_time':'围绕可最后展开'}, {'timestamps':[{'text':'前文','start':0},{'text':'可最后','start':9.472}]})
    assert data['narrative_focus_time']==9.472 and proof['matched_original_phrase']=='可最后'
    with pytest.raises(ValueError):normalize_focus({'narrative_focus_time':'不存在的段落'}, {'timestamps':[{'text':'前文','start':0}]})


def test_shot_reference_repair_preserves_original_caption_namespace():
    result=normalize_shot_references([{'start':0,'end':2,'speech_segment_ids':[1,2]},{'start':2,'end':4,'speech_segment_ids':[]}],
        [{'id':1,'start':0,'end':1},{'id':2,'start':1,'end':2}],[{'start':0,'end':2}])
    assert result['shots'][0]['speech_segment_ids']==[0]
    assert result['shots'][0]['caption_ids']==[1,2]
    assert result['shots'][0]['authored_speech_segment_ids']==[1,2]
    assert result['shots'][1]['speech_segment_ids']==[]


def test_remix_updates_actual_artifact_without_double_counting_reuse(tmp_path):
    library,identifier=populate(tmp_path)
    try:
        library.record_use(identifier,'task','D1',22,37,'a'*64)
        library.record_use(identifier,'task','D1',22,37,'b'*64)
        assert library.history()[0]['artifact_sha256']=='b'*64
        assert len(library.history())==1 and library.reuse_penalty(identifier)==pytest.approx(.35)
    finally:library.close()


def test_opening_sfx_follow_actual_semantic_anchors_without_bgm_tracks():
    for variant in ('D1','D2'):
        tracks=opening_sfx(variant)['tracks']
        assert {t['instrument'] for t in tracks}=={'whoosh','impact'}
        whoosh,impact=tracks
        assert whoosh['events'][0]['at']+whoosh['events'][0]['duration']*.7==pytest.approx(6.357)
        assert impact['events'][0]['at']==10.240


def test_completed_openings_resume_without_models_and_keep_actual_delivery_state(tmp_path,monkeypatch):
    from trendflow.music import openings
    from trendflow.music.engine import sha
    outputs=[]
    for variant,asset in [('D1','unit-asset-1'),('D2','unit-asset-2')]:
        folder=tmp_path/variant;folder.mkdir();video=folder/'unit.mp4';video.write_bytes(b'Synthetic unit cache fixture, not actual video')
        (folder/'license-proof.json').write_text(json.dumps({'id':asset}))
        outputs.append({'variant':variant,'video':str(video),'video_sha256':sha(video)})
    (tmp_path/'delivered-openings.json').write_text(json.dumps({'outputs':outputs}))
    monkeypatch.setattr(openings,'BASE',tmp_path)
    monkeypatch.setattr(openings,'availability',lambda *a:{'status':'ready'})
    monkeypatch.setattr(openings,'CodexAppServerExecutor',lambda *a:pytest.fail('A completed cached pair must not call a model'))
    result=asyncio.run(openings.run_openings('unit-asset-1','unit-asset-2'))
    assert len(result['outputs'])==2
    assert json.loads((tmp_path/'openings-status.json').read_text())['status']=='delivered_pending_user_review'
