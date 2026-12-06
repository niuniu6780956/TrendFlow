"""Route A offline contracts; real model/TTS/media calls are never made."""
import asyncio
import json
import shutil
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from trendflow.agents import AgentRegistry
from trendflow.config import ROOT
from trendflow.collaboration.artifacts import file_hash
from trendflow.gateway.config import atomic_json
from trendflow.studio.prepared import load,confirm
from trendflow.studio.config import ProductionConfig

pytestmark=pytest.mark.allow_hosts(['127.0.0.1','::1'])


@pytest.fixture
def package(tmp_path):
    base=tmp_path/'examples/e1';base.mkdir(parents=True);source=ROOT/'examples/production/e1'
    raw=json.loads((source/'prepared-content.json').read_text(encoding='utf8'))
    for name,ref in raw['inputs'].items():
        src=ROOT/ref['path'];target=base/src.name;shutil.copyfile(src,target);ref['path']=str(target)
    manifest=base/'prepared.json';atomic_json(manifest,raw)
    return tmp_path,manifest,AgentRegistry()


def test_unconfirmed_draft_is_valid_but_not_executable(package):
    root,p,r=package;v=load(p,r,root=root)
    assert not v['confirmed'] and v['origin']=='external_draft_not_Agent_deliverables'
    with pytest.raises(ValueError):load(p,r,root=root,require_confirmed=True)
    assert not list(p.parent.glob('confirmations/*'))


def test_exact_user_confirmation_does_not_authorize_billing(package):
    root,p,r=package;v=load(p,r,root=root)
    with pytest.raises(ValueError):confirm(p,r,root=root,signature='changed',source='fixture')
    yes=confirm(p,r,root=root,signature=v['signature'],source='isolated explicit user confirmation')
    assert yes['confirmed']
    receipt=json.loads(yes['confirmation_file'].read_text(encoding='utf8'));assert receipt['billable_authorization'] is False


def test_changed_double_manuscript_and_escaping_path_are_rejected(package,tmp_path):
    root,p,r=package;raw=json.loads(p.read_text(encoding='utf8'));ref=raw['inputs']['narration'];Path(ref['path']).write_text('changed',encoding='utf8')
    with pytest.raises(ValueError):load(p,r,root=root)
    raw['inputs']['narration']['path']=str(tmp_path.parent/'outside.md');atomic_json(p,raw)
    with pytest.raises(ValueError):load(p,r,root=root)


def test_original_schema_semantics_and_claim_status_unchanged(package):
    root,p,r=package;raw=json.loads(p.read_text(encoding='utf8'));ref=raw['inputs']['facts'];facts=json.loads(Path(ref['path']).read_text(encoding='utf8'));facts[0]['verification_status']='verified';atomic_json(ref['path'],facts);ref['sha256']=file_hash(ref['path']);atomic_json(p,raw)
    with pytest.raises(ValueError,match='self-upgrade'):load(p,r,root=root)


def test_old_config_identity_not_changed_by_optional_field():
    from trendflow.collaboration.store import digest
    c=ProductionConfig(topic='original');raw=c.model_dump();raw.pop('prepared_content_manifest',None);raw.pop('entry_stage');raw.pop('import_manifest')
    assert digest(raw)==c.signature
    with pytest.raises(ValueError):ProductionConfig(topic='mixed',prepared_content_manifest='prepared.json',entry_stage='script')


def test_api_preview_skips_unavailable_roles_but_still_requires_confirmation(package):
    root,p,r=package
    from trendflow.workbench.api import create_app
    app=create_app(root,allow_worker=False)
    with TestClient(app) as client:
        client.headers['X-Studio-Token']=client.get('/api/session').json()['token']
        evidence=json.loads(p.read_text(encoding='utf8'))['inputs']['evidence']['path']
        response=client.post('/api/projects',json={'config':{'topic':'E1 isolated preview','duration':30,'team':'reduced','max_revisions':1,'evidence_file':evidence,'prepared_content_manifest':str(p)},'use_memory':False})
        assert response.status_code==200,response.text
        pid=response.json()['id'];preview=client.get('/api/projects/'+pid+'/production-plan').json()
        assert preview['prepared_content']['planned_max_units']==8
        assert not {'researcher','head_writer','hook_director'}&{x['id'] for x in preview['roles']}
        assert preview['blocked'] and not preview['executable']
        assert client.post('/api/projects/'+pid+'/prepared-content/confirm',json={'signature':preview['prepared_content']['signature'],'confirmed':False}).status_code==422
        yes=client.post('/api/projects/'+pid+'/prepared-content/confirm',json={'signature':preview['prepared_content']['signature'],'confirmed':True});assert yes.status_code==200,yes.text
        assert not yes.json()['billable_authorization']
        import sqlite3
        with sqlite3.connect(app.state.data_root/'studio.sqlite3') as db:assert db.execute('SELECT COUNT(*) FROM production_authorizations').fetchone()[0]==0


def test_runtime_only_reaches_original_downstream_roles_after_confirm(package,monkeypatch):
    root,p,r=package;v=load(p,r,root=root);confirm(p,r,root=root,signature=v['signature'],source='isolated fixture')
    import trendflow.studio.app as module
    monkeypatch.setattr(module,'ROOT',root)
    c=ProductionConfig(topic='cache',prepared_content_manifest=str(p),evidence_file=v['refs']['evidence'].path,output_dir=str(root/'reports/p'),team='reduced')
    app=module.ProductionApp(c,registry=r);calls=[]
    class ProbeStop(Exception):pass
    async def stop(key,rid,*args,**kwargs):calls.append(rid);raise ProbeStop()
    app.role=stop
    try:
        asyncio.run(app.sources())
        with pytest.raises(ProbeStop):asyncio.run(app.content())
        assert calls==['storyboard_director']
        assert not app.store.attempts(app.pid,'research') and not app.store.attempts(app.pid,'writer')
        assert app.body()['studio']['external_content']['formal_Agent_deliverables'] is False
    finally:app.close()
