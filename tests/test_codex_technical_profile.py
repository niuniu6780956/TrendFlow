import pytest
from agent_helpers import make_registry,run
from trendflow.agents import AgentTask
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.fixtures import fixture
from trendflow.agents.technical_acceptance import verify_isolated_video,stills_equivalent


def test_production_runtime_keeps_original_verifier(tmp_path):
    runtime=AgentRuntime(make_registry(tmp_path))
    assert runtime.isolated_technical_acceptance is False
    with pytest.raises(ValueError):
        AgentTask(role_id='qa_engineer',objective='task',isolated_technical_acceptance=True)


def test_isolated_profile_cannot_be_used_for_production(tmp_path):
    registry=make_registry(tmp_path);task,_,_=fixture(registry.get('qa_engineer'))
    runtime=AgentRuntime(registry,isolated_technical_acceptance=True)
    result=run(runtime.run(task,tmp_path/'work',allow_codex=True))
    assert result.status=='failed' and result.error['code']=='ISOLATED_TECHNICAL_ACCEPTANCE_SCOPE_REQUIRED'
    assert not (tmp_path/'work/technical/out/final.mp4').exists()


def test_isolated_verifier_rejects_other_specs_before_media_access(tmp_path):
    with pytest.raises(ValueError,match='fixed isolated'):
        verify_isolated_video(tmp_path,{'width':1920,'height':1080,'fps':30,'duration':45})


@pytest.mark.parametrize('bad',['digest','source_changed','hashes','times','empty'])
def test_equivalent_refactor_requires_exact_trusted_still_evidence(bad):
    import copy
    current={'passed':True,'times':[0,1,2,3,4],'hashes':['a','b','c','d','e']}
    reference={'status':'passed','video_sha256':'video','determinism':copy.deepcopy(current)}
    assert stills_equivalent(reference,current,'video',True,True)
    digest='video';unchanged=True
    if bad=='digest':digest='other'
    if bad=='source_changed':unchanged=False
    if bad=='hashes':current['hashes'][0]='wrong'
    if bad=='times':current['times'][0]=.2
    if bad=='empty':current['hashes']=[];reference['determinism']['hashes']=[]
    assert not stills_equivalent(reference,current,digest,unchanged,True)
