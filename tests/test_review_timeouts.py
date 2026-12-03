import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
import httpx
import pytest
from agent_helpers import make_registry,run
from trendflow.gateway import AgentRouter,HTTPModelProvider,Request,ProviderConfig
from trendflow.gateway.types import Auth
from trendflow.gateway.security import GatewayError
from trendflow.gateway.provider import network_error
from trendflow.agents.runtime import AgentRuntime
from trendflow.agents.fixtures import fixture
from trendflow.collaboration import CollaborationStore,Scheduler,ProductionTask,InputBinding,TeamPlan
from trendflow.collaboration.planning import install_plan


@asynccontextmanager
async def delayed_server(delay,status=200):
    """Loopback-only synthetic transport, never an external provider."""
    workers=set()
    async def handle(reader,writer):
        task=asyncio.current_task();workers.add(task)
        try:
            await reader.readuntil(b'\r\n\r\n');await asyncio.sleep(delay)
            body=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'OFFLINE'}}]}).encode()
            writer.write(f'HTTP/1.1 {status} TEST\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode()+body)
            await writer.drain()
        except (ConnectionError,asyncio.IncompleteReadError):pass
        finally:
            writer.close()
            try:await writer.wait_closed()
            except ConnectionError:pass
            workers.discard(task)
    server=await asyncio.start_server(handle,'127.0.0.1',0)
    try:yield server.sockets[0].getsockname()[1]
    finally:
        server.close();await server.wait_closed()
        for t in list(workers):t.cancel()
        await asyncio.gather(*list(workers),return_exceptions=True)


def local_provider(r,port):
    r.gateway.providers['fixture']=ProviderConfig(id='fixture',base_url=f'http://127.0.0.1:{port}',timeout=.12,auth=Auth(mode='none'))
    return HTTPModelProvider(r.gateway,'deepseek_reviewer')


def test_delayed_read_fails_under_default_but_succeeds_with_read_override(tmp_path):
    r=make_registry(tmp_path)
    async def scenario():
        async with delayed_server(.25) as port:
            p=local_provider(r,port)
            with pytest.raises(GatewayError) as caught:await p.generate(Request(messages=[{'role':'user','content':'OFFLINE'}],allow_paid=True))
            assert caught.value.diagnostic['timeout_phase']=='read'
            assert caught.value.diagnostic['exception_chain'][0]=='ReadTimeout'
            # Include Windows TLS/context construction overhead outside the scaled read wait.
            async with asyncio.timeout(5):
                result=await p.generate(Request(messages=[{'role':'user','content':'OFFLINE'}],allow_paid=True,read_timeout=.5))
            assert result.text=='OFFLINE'
            assert p.provider.timeout==.12
    run(scenario())


def test_outer_deadline_is_distinct_from_http_read_timeout(tmp_path):
    r=make_registry(tmp_path)
    async def scenario():
        async with delayed_server(.25) as port:
            p=local_provider(r,port)
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(.05):
                    await p.generate(Request(messages=[{'role':'user','content':'OFFLINE'}],allow_paid=True,read_timeout=.5))
    run(scenario())


def test_upstream_504_is_not_classified_as_client_read_timeout(tmp_path):
    r=make_registry(tmp_path)
    async def scenario():
        async with delayed_server(.01,504) as port:
            p=local_provider(r,port)
            with pytest.raises(GatewayError) as caught:await p.generate(Request(messages=[{'role':'user','content':'OFFLINE'}],allow_paid=True,read_timeout=.5))
            assert caught.value.diagnostic['http_status']==504
            assert caught.value.diagnostic['category']!='network_timeout'
    run(scenario())


def test_agent_outer_deadline_has_its_own_error_code(tmp_path):
    from agent_helpers import mock_runtime
    r=make_registry(tmp_path);role=r.get('content_reviewer');task,_,output=fixture(role)
    task.timeout=.05
    runtime,p=mock_runtime(r,role,output)
    async def delay(request):await asyncio.sleep(.2)
    p.callback=delay
    result=run(runtime.run(task,tmp_path/'job',allow_paid=True))
    assert result.status=='failed' and result.error['code']=='AGENT_TIMEOUT'
    assert result.error['timeout_phase']=='task_deadline' and not result.artifacts


@pytest.mark.parametrize('cls,phase',[(httpx.ReadTimeout,'read'),(httpx.ConnectTimeout,'connect'),(httpx.WriteTimeout,'write'),(httpx.PoolTimeout,'pool')])
def test_phase_diagnostics_retain_only_type_names(cls,phase):
    error=network_error(cls('PRIVATE_EXCEPTION_MESSAGE'))
    assert error.diagnostic['timeout_phase']==phase
    assert 'PRIVATE_EXCEPTION_MESSAGE' not in json.dumps(error.diagnostic)


def test_single_review_timeout_override_reaches_httpx_without_changing_defaults(tmp_path):
    r=make_registry(tmp_path);role=r.get('content_reviewer');_,inputs,output=fixture(role)
    # Keep the historical Chat transport regression explicit after the Sonnet role migration.
    r.gateway.models[role.model_alias].protocol='chat';r.gateway.models[role.model_alias].prompt_json=False
    r.gateway.models[role.model_alias].chat_token_field='max_tokens'
    observed=[]
    def handler(request):
        observed.append(request.extensions['timeout'])
        body=json.loads(request.content);assert body['max_tokens']==4096 and 'read_timeout' not in body
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps(output)}}],'usage':{'prompt_tokens':1,'completion_tokens':2}})
    runtime=AgentRuntime(r,router=AgentRouter(r.gateway,transport=httpx.MockTransport(handler)),evidence_source='mock')
    store=CollaborationStore(tmp_path/'state');pid=store.create('Offline timeout grant','mock');s=Scheduler(store,runtime)
    try:
        bindings=[]
        for kind,value in inputs.items():
            p=tmp_path/(kind+'.json');p.write_text(json.dumps(value),encoding='utf-8')
            a=s.artifacts.register(pid,p,kind,slot=kind,schema=role.input_schema['properties'][kind],evidence_source='mock')
            bindings.append(InputBinding(artifact_type=kind,artifact_id=a['artifact_id']))
        task=ProductionTask(task_id='review',production_id=pid,role_id=role.role_id,objective='Offline',required_artifacts=bindings,
            expected_artifacts=['content-review.json'],timeout=120,output_budget=2048)
        install_plan(store,r,s.artifacts,pid,TeamPlan(source='mock',tasks=[task]))
        before=store.snapshot(pid);preview=s.preview(pid,'review',single_task=True,attempt_output_budget=4096,attempt_read_timeout=180,attempt_timeout=240)
        assert store.snapshot(pid)==before
        changed=dict(preview,attempt_timeout=241)
        with pytest.raises(ValueError):s.authorize(pid,'review',changed,paid=True)
        s.authorize(pid,'review',preview,paid=True)
        event=next(e for e in store.events(pid) if e['event_type']=='authorization_granted')
        assert event['max_output_tokens']==4096 and event['read_timeout']==180 and event['task_timeout']==240
        run(s.run_once(pid,'review'));run(s.run_once(pid,'review'))
        assert len(observed)==1 and observed[0]=={'connect':60,'read':180,'write':60,'pool':60}
        assert store.task(pid,'review')['spec']['timeout']==120 and r.gateway.providers['fixture'].timeout==60
        assert s.preview(pid,'review')['timeout']==120
        a=store.attempts(pid)[0];receipt=Path(a['workspace'])/'agents'/a['id']/'attempt.json'
        data=json.loads(receipt.read_text(encoding='utf-8'));assert data['read_timeout']==180 and data['task_timeout']==240
        for read,outer in [(240,180),(180,301),(True,240),(180,None)]:
            with pytest.raises(ValueError):s.preview(pid,'review',single_task=True,attempt_read_timeout=read,attempt_timeout=outer)
    finally:store.close()
