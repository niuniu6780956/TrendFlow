import json
from pathlib import Path
import shutil
import subprocess
import wave
import pytest
import imageio_ffmpeg
from PIL import Image
from agent_helpers import make_registry,mock_runtime,run
from trendflow.agents.fixtures import fixture
from trendflow.agents import ArtifactInput
from trendflow.agents.context_builder import ContextBuilder
from trendflow.agents.base import AgentBlocked


@pytest.fixture(scope='module')
def media(tmp_path_factory):
    root=tmp_path_factory.mktemp('role-media')
    Image.new('RGB',(64,64),'red').save(root/'image.png')
    with wave.open(str(root/'audio.wav'),'wb') as f:
        f.setparams((1,2,8000,0,'NONE','not compressed'));f.writeframes(b'\x10\x00'*8000)
    ff=imageio_ffmpeg.get_ffmpeg_exe()
    for name,audio in [('with-audio.mp4',True),('no-audio.mp4',False)]:
        cmd=[ff,'-v','error','-y','-f','lavfi','-i','color=c=blue:s=320x240:r=10:d=1']
        if audio:cmd+=['-i',str(root/'audio.wav')]
        cmd+=['-c:v','libx264','-pix_fmt','yuv420p']
        if audio:cmd+=['-c:a','aac','-shortest']
        result=subprocess.run(cmd+[str(root/name)],capture_output=True,timeout=20)
        assert result.returncode==0
    return root


@pytest.mark.parametrize('role_id,kind,name',[('art_director',None,None),('visual_reviewer','image','image.png'),('music_director','video','with-audio.mp4'),('audiovisual_reviewer','video','with-audio.mp4')])
def test_real_attachments_in_explicit_mock_role_execution(tmp_path,media,role_id,kind,name):
    r=make_registry(tmp_path);role=r.get(role_id);task,_,out=fixture(role);workspace=tmp_path/'job';workspace.mkdir()
    if kind:
        shutil.copyfile(media/name,workspace/name);task.input_artifacts.append(ArtifactInput(artifact_type=kind,path=name))
    runtime,provider=mock_runtime(r,role,out)
    result=run(runtime.run(task,workspace,allow_paid=True,allow_media=True))
    assert result.status=='completed',result.error
    request=provider.calls[0]
    assert isinstance(request.messages[0]['content'],list)
    assert len(request.messages[0]['content'])>=2
    if role_id=='art_director':assert len(request.messages[0]['content'])==5
    assert result.evidence_source=='mock' # actual attachment bytes do not imply real model acceptance


@pytest.mark.parametrize('role_id',['music_director','audiovisual_reviewer'])
def test_video_without_audio_blocks_before_model_call(tmp_path,media,role_id):
    r=make_registry(tmp_path);role=r.get(role_id);task,_,out=fixture(role)
    workspace=tmp_path/'job';workspace.mkdir();shutil.copyfile(media/'no-audio.mp4',workspace/'clip.mp4')
    task.input_artifacts.append(ArtifactInput(artifact_type='video',path='clip.mp4'))
    runtime,p=mock_runtime(r,role,out);result=run(runtime.run(task,workspace,allow_paid=True,allow_media=True))
    assert result.error['code']=='VIDEO_HAS_NO_AUDIO_TRACK' and not p.calls


def test_missing_media_authorization_blocks_reference_upload(tmp_path):
    r=make_registry(tmp_path);role=r.get('art_director');task,_,out=fixture(role);runtime,p=mock_runtime(r,role,out)
    result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.status=='awaiting_authorization' and not p.calls


def test_inline_media_metadata_does_not_count_as_real_input(tmp_path):
    r=make_registry(tmp_path);role=r.get('audiovisual_reviewer');task,inputs,out=fixture(role)
    task.input_artifacts.append(ArtifactInput(artifact_type='video',data=inputs['video']))
    runtime,p=mock_runtime(r,role,out);result=run(runtime.run(task,tmp_path/'job',allow_paid=True,allow_media=True))
    assert result.error['code']=='ACTUAL_MEDIA_FILE_REQUIRED' and not p.calls


def test_disguised_image_and_hash_mismatch_are_rejected(tmp_path):
    r=make_registry(tmp_path);role=r.get('visual_reviewer');task,_,out=fixture(role)
    (tmp_path/'bad.png').write_text('This is not an actual image')
    task.input_artifacts.append(ArtifactInput(artifact_type='image',path='bad.png'))
    with pytest.raises(AgentBlocked,match='IMAGE_DECODE'):ContextBuilder(r.root).build(role,task,tmp_path,'anthropic')
    task.input_artifacts[-1].sha256='0'*64
    with pytest.raises(AgentBlocked,match='HASH'):ContextBuilder(r.root).build(role,task,tmp_path,'anthropic')
