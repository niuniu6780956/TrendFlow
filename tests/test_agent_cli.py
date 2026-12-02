import argparse
import json
import pytest
from agent_helpers import make_registry
from trendflow.agents.cli import add_parser,run
from trendflow.agents.fixtures import fixture


def test_team_commands_and_explicit_mock_test(tmp_path):
    r=make_registry(tmp_path);p=argparse.ArgumentParser();add_parser(p.add_subparsers(dest='action'))
    def cli(*parts):return run(p.parse_args(list(parts)))
    prefix=['team','--config-dir',str(r.path.parent)]
    rows=cli(*prefix,'list');assert len(rows)==24
    value=cli(*prefix,'inspect','chief_director');assert value['model_family']=='Claude'
    assert cli(*prefix,'doctor')['network_requests_sent']==0
    value=cli('agent','--config-dir',str(r.path.parent),'test','chief_director')
    assert value['evidence_source']=='mock' and value['model_requests_sent']==0


def test_cli_unconfigured_role_is_visible_and_role_mismatch_is_rejected(tmp_path):
    r=make_registry(tmp_path);del r.gateway.models['claude_director'];r.gateway.save()
    p=argparse.ArgumentParser();add_parser(p.add_subparsers(dest='action'))
    result=run(p.parse_args(['team','--config-dir',str(r.path.parent),'doctor']))
    assert next(x for x in result['roles'] if x['role_id']=='chief_director')['status']=='unconfigured'
    task,_,_=fixture(r.get('head_writer'));path=tmp_path/'wrong.json';path.write_text(task.model_dump_json())
    with pytest.raises(ValueError):run(p.parse_args(['agent','--config-dir',str(r.path.parent),'run','hook_director','--input',str(path)]))
