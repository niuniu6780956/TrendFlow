import asyncio
import copy
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.agents.fixtures import fixture
from trendflow.agents.runtime import AgentRuntime
from trendflow.gateway import Registry, ProviderConfig, ModelConfig, AgentRouter
from trendflow.gateway.types import Auth, Result


def make_registry(tmp_path):
    root=tmp_path/'config';root.mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'config/agents.yaml',root/'agents.yaml')
    gw=Registry(root)
    gw.providers['fixture']=ProviderConfig(id='fixture',base_url='https://fixture.invalid',auth=Auth(mode='none'))
    for alias,protocol in [('claude_director','anthropic'),('claude_sonnet_55','anthropic'),('gemini_writer','gemini'),('gemini_media','gemini'),('gpt_planner','chat'),('gpt_content_reviewer','chat'),('deepseek_reviewer','chat')]:
        gw.models[alias]=ModelConfig(alias=alias,model_id='explicit-offline-model',provider='fixture',protocol=protocol,prompt_json=protocol=='anthropic')
    gw.save()
    for m in gw.models.values():
        gw.record(gw.fingerprint(m.alias,m.protocol),{'status':'mock_ready','tested':{x:True for x in ('text','images','audio','video','audio_video_joint','video_timestamps')}})
    return AgentRegistry(root/'agents.yaml',gateway=gw)


class FakeProvider:
    def __init__(self,output,callback=None):self.output=output;self.calls=[];self.callback=callback
    async def generate(self,request):
        self.calls.append(request)
        if self.callback:
            value=self.callback(request)
            if hasattr(value,'__await__'):await value
        return Result(text=json.dumps(self.output,ensure_ascii=False),structured=copy.deepcopy(self.output),usage={'input_tokens':10,'output_tokens':20})


def mock_runtime(registry,role,output,**kwargs):
    provider=FakeProvider(output)
    router=AgentRouter(registry.gateway,bindings={role.model_alias:provider})
    return AgentRuntime(registry,router=router,evidence_source='mock',**kwargs),provider


def run(coro):return asyncio.run(coro)
