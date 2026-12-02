import asyncio,json,hashlib
from pathlib import Path
import pytest
from PIL import Image
from trendflow.creative_style import stage_style,reference_images,run_visual
from trendflow.app_server import CodexAppServerExecutor
from trendflow.config import ROOT,Settings
from trendflow.service import save
from trendflow.layout import review_layout


def fixture_policy(tmp_path):
    project=tmp_path/'project';folder=project/'creative';refs=folder/'references';refs.mkdir(parents=True)
    (folder/'style-guide.md').write_text('Synthetic unit policy, not an audition result',encoding='utf-8');save(folder/'typography-rules.json',{'headline_px':[110,180]});rows=[]
    for i in range(4):
        file=refs/f'unit-{i}.png';Image.new('RGB',(2,2),(i*50,0,0)).save(file);rows.append({'path':f'references/{file.name}','sha256':hashlib.sha256(file.read_bytes()).hexdigest()})
    save(refs/'manifest.json',{'references':rows});p=tmp_path/'workspace';p.mkdir();(p/'requirements').mkdir();return project,p


def test_policy_contains_user_requested_size_and_simplification_contract():
    rules=json.loads((ROOT/'creative/typography-rules.json').read_text(encoding='utf-8'))
    assert rules['headline_px']==[110,180] and rules['subtitle_px']==[44,60]
    assert not rules['persistent_header_footer'] and not rules['web_buttons']
    assert rules['delete_redundancy_before_shrinking_text'] and rules['preserve_attribution_and_qualifications']


def test_exact_four_raster_references_are_staged_and_integrity_checked(tmp_path):
    project,p=fixture_policy(tmp_path);images=stage_style(project,p)
    assert len(images)==4 and all(f.is_file() and f.suffix=='.png' for f in images)
    assert (p/'creative/style-guide.md').is_file()
    images[0].write_bytes(b'Changed unit fixture')
    with pytest.raises(ValueError,match='integrity'):reference_images(p)


def test_reference_manifest_cannot_read_outside_policy_folder(tmp_path):
    project,p=fixture_policy(tmp_path);stage_style(project,p);manifest=p/'creative/references/manifest.json';d=json.loads(manifest.read_text())
    d['references'][0]['path']='../outside.png';save(manifest,d)
    with pytest.raises(ValueError,match='escapes'):reference_images(p)


def test_missing_reference_is_not_silently_replaced_with_text_description(tmp_path):
    project,p=fixture_policy(tmp_path);stage_style(project,p);manifest=p/'creative/references/manifest.json';d=json.loads(manifest.read_text());d['references'].pop();save(manifest,d)
    with pytest.raises(ValueError,match='four'):reference_images(p)


def test_actual_image_paths_reach_sdk_visual_call(tmp_path):
    project,p=fixture_policy(tmp_path);images=stage_style(project,p);events=[];captured={}
    class RecordingSDK(CodexAppServerExecutor):
        async def run(self,prompt,session_id=None,*,image_paths=None):captured.update(prompt=prompt,images=image_paths);return {'text':'Synthetic SDK recorder, no remote call'}
    result=asyncio.run(run_visual(RecordingSDK(Settings(),p),p,'Create a fixture video',events.append))
    assert captured['images']==images and len(captured['images'])==4
    assert 'style-guide.md' in captured['prompt'] and events[0]['transport']=='LocalImageInput'
    assert result['text'].startswith('Synthetic')


def test_old_workspace_without_style_keeps_existing_executor_interface(tmp_path):
    class OldHarness:
        async def run(self,prompt):return {'prompt':prompt}
    assert asyncio.run(run_visual(OldHarness(),tmp_path,'unchanged',lambda e:None))=={'prompt':'unchanged'}


def test_policy_files_remain_readonly_without_network_expansion(tmp_path,monkeypatch):
    project,p=fixture_policy(tmp_path);stage_style(project,p);config=tmp_path/'codex-config';config.mkdir();monkeypatch.setenv('CODEX_HOME',str(config))
    policy=Settings(execution_environment='windows').policy(p)['permissions']['trendflow']
    assert policy['filesystem'][str(p/'creative')]=='read'
    assert policy['filesystem'][':root']=='deny' and policy['network']=={'enabled':False}


def test_declared_graphic_crop_does_not_exempt_text_or_crossing(tmp_path):
    for name in ('src','assets','audio','qa','logs','requirements'):(tmp_path/name).mkdir()
    save(tmp_path/'requirements/request.json',{'width':1920,'height':1080,'fps':2,'duration':3})
    (tmp_path/'src/index.html').write_text('''<html><body style="margin:0;overflow:hidden"><svg width="1920" height="1080"><path id="curve" data-role="critical-graphic" data-allow-crop="viewport" data-crop-reason="Intentional edge crop" d="M-100 400 L600 400" stroke="blue" stroke-width="40"/><circle id="cross" data-role="critical-graphic" cx="-20" cy="700" r="40" fill="red"/></svg><div id="text" data-role="headline" data-allow-crop="viewport" data-crop-reason="Must not exempt text" style="position:absolute;left:-100px;top:50px;font:900 150px sans-serif;white-space:nowrap">Important text</div><script>window.DUR=3;window.render=t=>{};window.READY=true;</script></body></html>''',encoding='utf-8')
    report=review_layout(tmp_path);outside={i['elements'][0] for i in report['issues'] if i['code']=='outside_frame'}
    assert 'text' in outside and 'cross' in outside and 'curve' not in outside
    assert any(r['element']=='curve' for r in report['declared_graphic_crops'])
