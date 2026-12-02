"""Explicit synthetic collaboration runner; never creates a provider HTTP client."""
import asyncio
import json
from pathlib import Path
import jsonschema
from ..agents.runtime import AgentRuntime
from ..agents.base import AgentResult
from ..agents.fixtures import fixture
from ..agents.validation import validate_semantics
from ..agents.permissions import check_permissions
from ..gateway.config import atomic_json
from .artifacts import file_hash


class MockRuntime(AgentRuntime):
    def __init__(self,registry,*,failures=None,delay=.005):
        super().__init__(registry,evidence_source='mock')
        self.failures=failures or {};self.delay=delay;self.calls=[];self.active=0;self.peak=0

    def availability(self,role,extra_capabilities=(),**kw):
        value=self.failures.get(role.role_id)
        if value=='blocked_model':return {'status':'unavailable','code':'MOCK_MODEL_UNAVAILABLE'}
        if value=='blocked_capability':return {'status':'capability_missing','code':'MOCK_MEDIA_UNVERIFIED'}
        p='existing_codex' if role.model_family=='Codex' else role.model_family
        return {'status':'ready','provider':p,'model_id':'MOCK_ONLY','protocol':'gemini'}

    async def run(self,task,workspace,**flags):
        role=self.registry.get(task.role_id);check_permissions(role,task)
        if role.model_family=='Codex':assert flags.get('allow_codex')
        else:assert flags.get('allow_paid')
        workspace=Path(workspace);workspace.mkdir(parents=True,exist_ok=True)
        built=self.context_builder.build(role,task,workspace,'gemini')
        _,_,output=fixture(role);inputs=built['inputs']
        if role.role_id in ('fact_checker','content_reviewer'):
            name='fact-check-report.json' if role.role_id=='fact_checker' else 'content-review.json'
            output['deliverables'][name]['claims']=[{'claim_id':f['id'],'verdict':f['verification_status'],
                'source_ids':[f['source_id']],'quote':f['quote'],'reason':'MOCK 对照传入证据','corrected_statement':f['statement']} for f in inputs['facts']]
        self.calls.append(task);self.active+=1;self.peak=max(self.peak,self.active)
        try:await asyncio.sleep(self.delay)
        finally:self.active-=1
        failure=self.failures.get(role.role_id)
        if failure in ('timeout','incomplete','schema'):
            return AgentResult(task_id=task.task_id,role_id=task.role_id,status='failed',evidence_source='mock',
                error={'code':{'timeout':'AGENT_TIMEOUT','incomplete':'MODEL_REQUEST_FAILED','schema':'OUTPUT_SCHEMA_INVALID'}[failure],
                       'category':{'timeout':'network_timeout','incomplete':'incomplete_response','schema':'schema_failure'}[failure]})
        jsonschema.validate(output,role.output_schema)
        validation=validate_semantics(role,output,inputs)
        validation['passed']=True
        artifacts=[]
        for name,value in output['deliverables'].items():
            path=workspace/'validated'/name;path.parent.mkdir(exist_ok=True)
            if name.endswith('.json'):atomic_json(path,value)
            else:path.write_text(value,encoding='utf-8')
            artifacts.append({'path':str(path),'sha256':file_hash(path),'kind':'validated_deliverable'})
        return AgentResult(task_id=task.task_id,role_id=task.role_id,status='completed',provider='mock',actual_model_id='MOCK_ONLY',
            summary='MOCK 结构化交接',artifacts=artifacts,validation_result=validation,
            evidence_source='mock',usage={'input_tokens':10,'output_tokens':20,'cost':None})
