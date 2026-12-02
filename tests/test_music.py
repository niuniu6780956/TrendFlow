import json,math
from pathlib import Path
import pytest
from pydantic import ValidationError
from trendflow.music.library import MusicAsset,AssetLibrary
from trendflow.music.score import validate_score,write_score
from trendflow.music.engine import unify_timeline,SkillAudioEngine
from trendflow.music.service import validate_mode,MusicService


def metadata(**overrides):
    return dict(name='Synthetic unit rights fixture',author='Test author',kind='music',origin='external',source_url='https://example.com/track',license_url='https://example.com/license',
        license_name='Synthetic rights fixture, not a real platform permission',commercial_conditions='Unit test only',commercial_use_allowed=True,adaptation_allowed=True,
        attribution_required=True,attribution='Test author / unit fixture',rights_evidence='Attached unit receipt',moods=['curious'],**overrides)


def score():return {'engine':'native','bpm':91,'direction':'Unit data test, no actual composition claim','arc':[{'start':0,'end':15,'intent':'fixture'}],
    'tracks':[{'name':'unit-keys','instrument':'keys','gain':.3,'events':[{'at':1,'duration':.5,'notes':['D4','A4']}]}]}


def test_external_rights_require_urls_credit_and_local_evidence(tmp_path):
    m=metadata();m.pop('license_url')
    with pytest.raises(ValueError):MusicAsset.model_validate(m)
    m=metadata();m['attribution']=''
    with pytest.raises(ValueError):MusicAsset.model_validate(m)
    lib=AssetLibrary(tmp_path/'library');audio=tmp_path/'a.wav';audio.write_bytes(b'unit fixture not real audio')
    try:
        with pytest.raises(ValueError):lib.import_asset(audio,metadata(),tmp_path/'no-license.txt')
    finally:lib.close()


def test_import_deduplicates_hash_and_preserves_source_and_rights(tmp_path):
    lib=AssetLibrary(tmp_path/'library');audio=tmp_path/'a.wav';audio.write_bytes(b'unit fixture not a real music asset');proof=tmp_path/'license.txt';proof.write_text('Synthetic unit receipt')
    try:
        one=lib.import_asset(audio,metadata(),proof);two=lib.import_asset(audio,metadata(),proof)
        assert one['id']==two['id'] and one['release_eligible']
        assert lib.search(moods=['curious'])[0]['id']==one['id']
        assert one['metadata']['source_url']=='https://example.com/track'
        assert len(list((lib.root/'music').glob('*.wav')))==1
    finally:lib.close()


def test_no_automatic_release_of_noncommercial_or_nonadaptable_material(tmp_path):
    lib=AssetLibrary(tmp_path/'library');audio=tmp_path/'a.wav';audio.write_bytes(b'unit fixture');proof=tmp_path/'receipt';proof.write_text('Unit rights not granted')
    try:
        m=metadata();m['commercial_use_allowed']=False
        asset=lib.import_asset(audio,m,proof)
        assert not asset['release_eligible'] and lib.search()==[]
    finally:lib.close()


def test_tampered_audio_or_license_evidence_is_rejected(tmp_path):
    lib=AssetLibrary(tmp_path/'library');audio=tmp_path/'a.wav';audio.write_bytes(b'unit fixture');proof=tmp_path/'receipt.txt';proof.write_text('Unit rights')
    try:
        asset=lib.import_asset(audio,metadata(),proof)
        (lib.root/asset['metadata']['evidence_file']).write_text('tampered')
        with pytest.raises(ValueError,match='evidence integrity'):lib.get(asset['id'])
    finally:lib.close()


@pytest.mark.parametrize('change',[
    lambda s:s['tracks'][0].update(name='../outside'),
    lambda s:s['tracks'][0].update(instrument='execFileSync'),
    lambda s:s['tracks'][0].update(parameters={'command':'curl secret'}),
    lambda s:s['tracks'][0]['events'][0].update(at=float('nan')),
    lambda s:s['tracks'][0]['events'][0].update(notes=['"; system(secret)']),
])
def test_score_is_bounded_musical_data_not_executable_host_code(change):
    s=score();change(s)
    with pytest.raises(ValueError):validate_score(s,15)


def test_trusted_score_adapter_preserves_authored_notes_without_stock_progression(tmp_path):
    s=score();s['tracks'][0]['events'][0]['notes']=['F#4','B4'];target=write_score(tmp_path,s,15)
    assert 'F#4' in target.read_text() and 'execFileSync' not in target.read_text()
    assert json.loads(target.with_suffix('.mjs.json').read_text())['bpm']==91


def test_timeline_preserves_speech_when_beats_disagree():
    clock=unify_timeline(15,{'beats':[1,2,3],'downbeats':[1]},[],[{'start':2.23,'anchor':'word'}],[])
    event=clock['semantic_events'][0]
    assert event['animation_time']==2.23 and event['sfx_time']==2.23
    assert event['beat_error_seconds']==pytest.approx(.23)
    assert 'odd/triple' in clock['downbeat_estimator_limit']


def test_missing_beats_are_explicit_not_fabricated():
    event=unify_timeline(15,{'beats':[]},[],[{'start':2,'anchor':'word'}],[])['semantic_events'][0]
    assert event['nearest_detected_beat'] is None and event['beat_error_seconds'] is None


def test_requested_modes_cannot_silently_fallback():
    s=score();base={'mode':'hybrid','asset_id':'allowed','original':s,'sfx':s,'selection_reason':'Unit explicit choice'}
    validate_mode(base,'hybrid',{'allowed'})
    with pytest.raises(ValueError):validate_mode(base,'hybrid',set())
    with pytest.raises(ValueError):validate_mode({**base,'original':None},'hybrid',{'allowed'})
    with pytest.raises(ValueError):validate_mode({**base,'mode':'original'},'original',{'allowed'})


def test_music_wrapper_rejects_tts_and_download_operations_before_execution(tmp_path):
    engine=object.__new__(SkillAudioEngine)
    with pytest.raises(ValueError):engine.run(tmp_path,'narration',['tts','project'])
    with pytest.raises(ValueError):engine.run(tmp_path,'audio',['samples','salamander'])


def test_import_metadata_uses_separate_directory_and_never_overwrites_locked_voice(tmp_path):
    (tmp_path/'narration').mkdir();(tmp_path/'audio').mkdir();original=tmp_path/'audio/narration.wav';original.write_bytes(b'Unit locked voice')
    service=MusicService();args=service._import_args(tmp_path,{'segments':[{'text':'真实段落','start':0,'end':1}]})
    assert args[1]==str(tmp_path/'music') and original.read_bytes()==b'Unit locked voice'
