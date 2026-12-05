import copy
import json
import pytest
from trendflow.agents import AgentRegistry,AgentTask
from trendflow.agents.base import ArtifactInput,AgentBlocked
from trendflow.agents.context_builder import ContextBuilder
from trendflow.agents.fixtures import fixture
from tools.production_c12 import permit_matches


def test_original_text_direction_never_reads_private_images(tmp_path,monkeypatch):
    registry=AgentRegistry();role=registry.get('art_director');task,inputs,_=fixture(role)
    # Fixtures may contain the optional schema value; choose the explicit original route.
    task.input_artifacts=[a for a in task.input_artifacts if a.artifact_type!='style_reference']
    style={'mode':'original_text','directions':['paper','continuous diagram','large typography','caption-safe area'],
        'provenance':'original commissioned text; no private reference images'}
    task.input_artifacts.append(ArtifactInput(artifact_type='style_reference',data=style))
    monkeypatch.setattr('trendflow.agents.context_builder.reference_images',lambda root:pytest.fail('Private references loaded'))
    built=ContextBuilder(registry.root).build(role,task,tmp_path,'anthropic')
    assert built['media']==[] and built['context']['reference_images']==[]
    assert built['inputs']['style_reference']==style


def test_original_image_reference_mode_still_requires_four(tmp_path,monkeypatch):
    registry=AgentRegistry();role=registry.get('art_director');task,_,_=fixture(role)
    task.input_artifacts=[a for a in task.input_artifacts if a.artifact_type!='style_reference']
    monkeypatch.setattr('trendflow.agents.context_builder.reference_images',lambda root:[])
    with pytest.raises(AgentBlocked,match='FOUR_ACTUAL_REFERENCES_REQUIRED'):
        ContextBuilder(registry.root).build(role,task,tmp_path,'anthropic')


@pytest.mark.parametrize('field,value',[('mode','images'),('directions',['one']),('provenance','unknown')])
def test_invalid_text_reference_rejected(tmp_path,field,value):
    registry=AgentRegistry();role=registry.get('art_director');task,_,_=fixture(role)
    style={'mode':'original_text','directions':['a','b','c','d'],'provenance':'original commissioned text; no private reference images'}
    style[field]=value;task.input_artifacts=[a for a in task.input_artifacts if a.artifact_type!='style_reference']
    task.input_artifacts.append(ArtifactInput(artifact_type='style_reference',data=style))
    with pytest.raises(AgentBlocked,match='INPUT_SCHEMA_INVALID'):
        ContextBuilder(registry.root).build(role,task,tmp_path,'anthropic')


def test_permission_binds_actual_inputs():
    p={'max_calls':1,'group':'creation','input_signature':'original','parent_hashes':{'script':'hash'},'model':'original'}
    assert permit_matches(p,copy.deepcopy(p))
    for field in ('input_signature','parent_hashes','model'):
        changed=copy.deepcopy(p);changed[field]='changed';assert not permit_matches(p,changed)


def test_tts_gate_precedes_provider_construction(tmp_path,monkeypatch):
    import tools.production_c12_voice as voice
    class Closed:
        def __init__(self):self.store=self
        def preproduction_passed(self):return False
        def close(self):pass
    monkeypatch.setattr(voice,'Production',Closed)
    monkeypatch.setattr(voice,'OUT',tmp_path)
    (tmp_path/'voice').mkdir()
    monkeypatch.setattr(voice,'MiniMaxProvider',lambda *a,**kw:pytest.fail('Paid provider constructed before gate'))
    with pytest.raises(ValueError,match='gate closed'):voice.execute()
    assert json.loads((tmp_path/'voice/error.local.json').read_text())['automatic_retries']==0
