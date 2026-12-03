import copy
import pytest
from tools.prepare_c3_media import contract,validate_answer


@pytest.mark.parametrize('kind',['images','audio','video','audio_video_joint','video_timestamps'])
def test_known_answers_require_content_not_just_http_success(kind):
    answer,_=contract(kind)
    assert validate_answer(kind,answer)
    assert not validate_answer(kind,{})
    bad=copy.deepcopy(answer);key=next(iter(bad))
    if isinstance(bad[key],str):bad[key]='incorrect'
    elif isinstance(bad[key],list):bad[key]=[]
    else:bad[key]+=2
    assert not validate_answer(kind,bad)


def test_event_tolerance_does_not_accept_hallucinated_timestamps():
    answer,_=contract('video_timestamps');answer['blue_start_seconds']=2.4
    assert validate_answer('video_timestamps',answer)
    answer['blue_start_seconds']=2.6
    assert not validate_answer('video_timestamps',answer)
