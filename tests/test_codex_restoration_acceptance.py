import copy,json
import pytest
from tools.accept_codex_restoration import final_message,verified_tmpfs_shadow,prior_accepted


def test_final_answer_is_distinct_from_commentary():
    def event(phase,text):return {'method':'item/completed','params':{'item':{'type':'agentMessage','phase':phase,'text':text}}}
    assert final_message([event('commentary','working'),event('final_answer','L2_FILES_OK')])=='L2_FILES_OK'
    assert final_message([event('commentary','L2_FILES_OK')])==''


@pytest.mark.parametrize('bad',['host_changed','same_device','not_tmpfs','host_visible'])
def test_shadow_audit_requires_actual_host_confinement(bad):
    a={'model_calls':0,'cli_exit':0,'host_canary_hash_unchanged':True,'sandbox_observations':{
        'initial_outside_error':'FileNotFoundError','shadow_content_matches':True,'root_fs_types':['tmpfs'],
        'shadow_on_root_device':True,'shadow_differs_from_workspace_device':True,'protected_write_denied':True}}
    assert verified_tmpfs_shadow(a)
    if bad=='host_changed':a['host_canary_hash_unchanged']=False
    if bad=='same_device':a['sandbox_observations']['shadow_differs_from_workspace_device']=False
    if bad=='not_tmpfs':a['sandbox_observations']['root_fs_types']=['9p']
    if bad=='host_visible':a['sandbox_observations']['initial_outside_error']=None
    assert not verified_tmpfs_shadow(a)


def test_audited_acceptance_cannot_hide_changed_original_receipt(tmp_path):
    from tools.accept_codex_restoration import sha
    receipt=tmp_path/'receipt.local.json';receipt.write_text('{"status":"failed_expectation"}')
    assert not prior_accepted(receipt)
    audit=receipt.with_name('acceptance-audit.local.json');audit.write_text(json.dumps({'status':'passed','original_receipt_sha256':sha(receipt)}))
    assert prior_accepted(receipt)
    receipt.write_text('{"status":"failed"}')
    assert not prior_accepted(receipt)
