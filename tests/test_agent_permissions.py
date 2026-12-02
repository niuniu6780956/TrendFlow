import asyncio
import json
from pathlib import Path
import pytest
from agent_helpers import make_registry,run
from trendflow.agents.fixtures import fixture
from trendflow.agents.permissions import check_permissions,safe_path
from trendflow.agents.context_builder import ContextBuilder
from trendflow.agents.base import AgentBlocked,ArtifactInput,ToolRequest
from trendflow.agents.tools import HostTools


@pytest.mark.parametrize('role_id',['chief_director','head_writer','fact_checker','audience_reviewer','researcher'])
def test_nontechnical_roles_cannot_acquire_shell(tmp_path,role_id):
    role=make_registry(tmp_path).get(role_id);task,_,_=fixture(role);task.allowed_tools=['shell']
    with pytest.raises(AgentBlocked,match='PRIVILEGE'):check_permissions(role,task)


def test_review_rejects_creator_self_review(tmp_path):
    role=make_registry(tmp_path).get('content_reviewer');task,_,_=fixture(role)
    task.input_artifacts.append(ArtifactInput(artifact_type='creator_self_review',data='Everything is perfect'))
    with pytest.raises(AgentBlocked,match='CONTAMINATED'):check_permissions(role,task)


def test_task_cannot_raise_budget_or_run_ungranted_tool(tmp_path):
    role=make_registry(tmp_path).get('researcher');task,_,_=fixture(role)
    task.max_output_tokens=role.output_budget+1
    with pytest.raises(AgentBlocked,match='BUDGET'):check_permissions(role,task)
    task.max_output_tokens=100;task.tool_requests=[ToolRequest(name='source_fetch',arguments={'article_id':'x'})]
    with pytest.raises(AgentBlocked,match='PERMISSION'):check_permissions(role,task)


def test_paths_and_unrelated_context_blocked(tmp_path):
    with pytest.raises(AgentBlocked):safe_path(tmp_path,'../private')
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,_=fixture(role)
    task.input_artifacts.append(ArtifactInput(artifact_type='entire_project_source',data='unnecessary content'))
    with pytest.raises(AgentBlocked,match='UNRELATED'):ContextBuilder(r.root).build(role,task,tmp_path,'gemini')


def test_host_tool_requires_explicit_network_authorization():
    tools=HostTools();seen=[];tools.register('source_fetch',{'type':'object'},lambda **kw:seen.append(kw),network=True)
    with pytest.raises(AgentBlocked,match='AUTHORIZATION'):run(tools.execute(ToolRequest(name='source_fetch')))
    assert not seen


def test_multiple_sources_merge_without_unrelated_history(tmp_path):
    r=make_registry(tmp_path);role=r.get('researcher');task,inputs,_=fixture(role)
    second={'id':'E2','url':'https://example.invalid/second','body':'Independent fixture source.'}
    built=ContextBuilder(r.root).build(role,task,tmp_path,'gemini',tool_results=[{'tool':'source_fetch','artifacts':{'evidence':[second]}}])
    assert {x['id'] for x in built['inputs']['evidence']}=={'E1','E2'}
    assert 'body' not in json.dumps(built['context']['host_tool_observations'])
    assert 'private_history' not in json.dumps(built)


def test_context_budget_blocks_instead_of_silent_truncation(tmp_path):
    r=make_registry(tmp_path);role=r.get('head_writer');task,_,_=fixture(role)
    task.objective='x'*3900;role.context_budget=1000
    builder=ContextBuilder(r.root);built=builder.build(role,task,tmp_path,'gemini')
    with pytest.raises(AgentBlocked,match='CONTEXT_BUDGET'):builder.prompt(role,task,built,lambda x:x)
