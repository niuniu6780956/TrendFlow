"""One logical role per invocation, explicit authorization, no automatic retries."""
import asyncio
import hashlib
import json
import re
import shutil
import time
from pathlib import Path
from datetime import datetime, timezone
import jsonschema
from ..gateway import AgentRouter
from ..gateway.types import Request
from ..gateway.security import Vault, GatewayError
from ..gateway.config import atomic_json
from .base import AgentBlocked, AgentResult
from .context_builder import ContextBuilder, media_block, sha
from .permissions import check_permissions, safe_path, MEDIA_TYPES
from .validation import parse_object, validate_semantics
from .tools import HostTools

MEDIA_CAPS = {'images','audio','video','audio_video_joint','video_timestamps'}
UNAVAILABLE = {'upstream_failure','upstream_no_available_accounts','authentication','access_restricted',
               'network_timeout','network_error','dns_error','tls_error','quota_exhausted','rate_or_quota',
               'endpoint_or_model_missing','model_resource_missing'}
RETRYABLE_HEALTH = {'upstream_failure','upstream_no_available_accounts','network_timeout','network_error','dns_error','rate_or_quota'}


class AgentRuntime:
    def __init__(self, registry, *, router=None, tools=None, evidence_source='real', secrets=(), codex_factory=None, isolated_technical_acceptance=False, technical_duration_limit=20, creative_memory=None):
        self.registry = registry; self.gateway = registry.gateway
        self.router = router or AgentRouter(self.gateway)
        self.tools = tools or HostTools(); self.source = evidence_source
        self.secrets = list(secrets); self.codex_factory = codex_factory
        self.context_builder = ContextBuilder(registry.root)
        self.isolated_technical_acceptance=isolated_technical_acceptance
        if not 0<technical_duration_limit<=60:raise ValueError('Technical chapter limit must be at most60 seconds')
        self.technical_duration_limit=technical_duration_limit
        self.creative_memory=creative_memory

    def _load_secrets(self):
        if self.source == 'mock': return
        refs = {p.id for p in self.gateway.providers.values()}
        refs.update(m.credential_ref for m in self.gateway.models.values() if m.credential_ref)
        for ref in refs:
            try:
                key = Vault().get(ref)
                if key: self.secrets.append(key)
            except Exception: pass

    def sanitize(self, value):
        if isinstance(value,dict): return {self.sanitize(k):self.sanitize(v) for k,v in value.items()}
        if isinstance(value,list): return [self.sanitize(v) for v in value]
        if isinstance(value,str):
            for key in self.secrets:
                if key: value=value.replace(key,'[REDACTED]')
            return re.sub(r'(?i)\bsk-[\w-]{8,}|Bearer\s+[A-Za-z0-9._~+/=-]+','[REDACTED]',value)
        return value

    def availability(self, role, extra_capabilities=(), *, retry_transient=False, text_reference=False):
        if not role.enabled: return {'status':'disabled','code':'ROLE_DISABLED','verified':{}}
        if role.model_family == 'Codex':
            bound = role.model_alias in self.router.bindings or self.codex_factory is not None
            return {'status':'ready' if bound else 'awaiting_authorization',
                    'code':None if bound else 'EXISTING_CODEX_SESSION_REQUIRED','verified':{},'model_id':None,'provider':'existing_codex'}
        model=self.gateway.models.get(role.model_alias)
        if model is None:return {'status':'unconfigured','code':'MODEL_NOT_CONFIGURED','verified':{}}
        p=self.gateway.providers[model.provider]; protocol=model.protocol or p.protocol
        base={'model_id':model.model_id,'provider':p.id,'protocol':protocol}
        if not p.enabled:return dict(base,status='unavailable',code='MODEL_UNAVAILABLE',verified={})
        state=self.gateway.state().get(self.gateway.fingerprint(model.alias,protocol),{})
        if self.source != 'mock':
            try: key = self.router.provider(model.alias).vault.get(model.credential_ref or model.provider)
            except Exception:return dict(base,status='unconfigured',code='CREDENTIAL_UNAVAILABLE',verified={})
            if (model.auth or p.auth).mode!='none' and not key:return dict(base,status='unconfigured',code='CREDENTIAL_UNAVAILABLE',verified={})
        verified=self.gateway.tested_capabilities(model.alias,protocol,state)
        category=(state.get('error') or {}).get('category')
        explicit_retry=retry_transient and category in RETRYABLE_HEALTH
        if category in UNAVAILABLE and not explicit_retry:
            return dict(base,status='unavailable',code='MODEL_UNAVAILABLE',verified=verified,last_error=state['error'])
        needed=set(role.required_capabilities)|set(extra_capabilities)
        if text_reference and role.role_id=='art_director':needed.discard('images')
        for cap in needed:
            if model.declared.get(cap) is False or verified.get(cap) is False:
                return dict(base,status='capability_missing',code='MODEL_CAPABILITY_MISSING',capability=cap,verified=verified)
            if cap in MEDIA_CAPS and verified.get(cap) is not True:
                return dict(base,status='capability_missing',code='MEDIA_CAPABILITY_NOT_VERIFIED',capability=cap,verified=verified)
        return dict(base,status='ready',code=None,verified=verified,
                    warnings=(['EXPLICIT_SINGLE_RETRY_OF_CACHED_TRANSIENT_FAILURE'] if explicit_retry else []) +
                    ([] if verified.get('text') is True else ['Current text capability has no successful dedicated observation']))

    def doctor(self):
        rows=[]
        for role in self.registry.roles.values():
            state=self.availability(role)
            rows.append({'role_id':role.role_id,'display_name':role.display_name,'model_alias':role.model_alias,
                         'model_family':role.model_family,'required_capabilities':role.required_capabilities,**state})
        return rows

    async def run(self, task, workspace, *, allow_paid=False, allow_media=False, allow_network=False, allow_codex=False, retry_unavailable=False):
        workspace=Path(workspace).resolve();workspace.mkdir(parents=True,exist_ok=True)
        folder=workspace/'agents'/task.task_id
        if (workspace/'agents').is_symlink() or folder.is_symlink() or not folder.resolve().is_relative_to(workspace):raise AgentBlocked('failed','OUTPUT_PATH_DENIED')
        folder.mkdir(parents=True,exist_ok=True)
        result=AgentResult(task_id=task.task_id,role_id=task.role_id,status='failed',evidence_source=self.source)
        started=time.monotonic(); self._load_secrets(); calls_started=0
        technical_lease=None
        attempted=folder/'attempt.json'; result_file=folder/'result.json'
        if attempted.exists():
            return AgentResult(task_id=task.task_id,role_id=task.role_id,status='failed',
                               error={'code':'TASK_ALREADY_ATTEMPTED_CREATE_NEW_TASK_FOR_EXPLICIT_RETRY'},evidence_source=self.source)
        lease=folder/'execution.lease'
        try:
            with lease.open('x',encoding='utf-8') as f:f.write(task.task_id)
        except FileExistsError:
            return AgentResult(task_id=task.task_id,role_id=task.role_id,status='failed',error={'code':'TASK_EXECUTION_BUSY'},evidence_source=self.source)
        if attempted.exists():
            lease.unlink(missing_ok=True)
            return AgentResult(task_id=task.task_id,role_id=task.role_id,status='failed',error={'code':'TASK_ALREADY_ATTEMPTED_CREATE_NEW_TASK_FOR_EXPLICIT_RETRY'},evidence_source=self.source)
        def event(kind,payload=None):
            line=self.sanitize({'at':datetime.now(timezone.utc).isoformat(),'task_id':task.task_id,'role_id':task.role_id,
                                'evidence_source':self.source,'kind':kind,**(payload or {})})
            with (folder/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(line,ensure_ascii=False)+'\n')
        try:
            if attempted.exists():raise AgentBlocked('failed','TASK_ALREADY_ATTEMPTED_CREATE_NEW_TASK_FOR_EXPLICIT_RETRY')
            role=self.registry.get(task.role_id)
            if self.isolated_technical_acceptance and (task.production_id!='codex_restoration_acceptance' or role.model_family!='Codex'):
                raise AgentBlocked('failed','ISOLATED_TECHNICAL_ACCEPTANCE_SCOPE_REQUIRED')
            event('preflight_started',{'model_alias':role.model_alias})
            check_permissions(role,task)
            extra=set(task.required_capabilities)
            extra.update({'image':'images','audio':'audio','video':'video'}[a.artifact_type] for a in task.input_artifacts if a.artifact_type in MEDIA_TYPES)
            text_style=any(a.artifact_type=='style_reference' for a in task.input_artifacts)
            state=self.availability(role,extra,retry_transient=retry_unavailable and allow_paid,text_reference=text_style)
            result.provider=state.get('provider'); result.actual_model_id=state.get('model_id')
            result.warnings.extend(state.get('warnings',[]))
            if state['status']!='ready':raise AgentBlocked(state['status'],state['code'])
            if role.model_family=='Codex' and not allow_codex:raise AgentBlocked('awaiting_authorization','CODEX_EXECUTION_AUTHORIZATION_REQUIRED')
            if role.model_family=='Codex':
                technical_lease=workspace/'.technical-role.lease'
                try:
                    with technical_lease.open('x',encoding='utf-8') as f:f.write(task.task_id)
                except FileExistsError:
                    technical_lease=None
                    raise AgentBlocked('failed','TECHNICAL_WORKSPACE_BUSY')
            if role.model_family!='Codex' and not allow_paid:raise AgentBlocked('awaiting_authorization','PAID_CALL_AUTHORIZATION_REQUIRED')
            if extra & MEDIA_CAPS and not allow_media:raise AgentBlocked('awaiting_authorization','MEDIA_UPLOAD_AUTHORIZATION_REQUIRED')
            if role.role_id in ('art_director','visual_reviewer') and not text_style and not allow_media:
                raise AgentBlocked('awaiting_authorization','REFERENCE_IMAGE_UPLOAD_AUTHORIZATION_REQUIRED')
            tool_results=[]
            for call in task.tool_requests:
                observation=await self.tools.execute(call,allow_network=allow_network)
                tool_results.append(observation);event('host_tool_completed',{'tool':call.name})
            protocol=state.get('protocol','codex')
            built=self.context_builder.build(role,task,workspace,protocol,tool_results=tool_results)
            if self.creative_memory is not None:self.creative_memory.validate_task(task,built)
            system,prompt=self.context_builder.prompt(role,task,built,self.sanitize)
            technical=workspace/'technical'
            if role.model_family=='Codex':
                if technical.is_symlink() or not technical.resolve().is_relative_to(workspace):raise AgentBlocked('failed','CODEX_WORKSPACE_DENIED')
                technical.mkdir(exist_ok=True)
                for name in ('src','assets','audio','out','qa','logs','requirements','tools'):(technical/name).mkdir(exist_ok=True)
                spec=built['inputs']['technical_spec']
                if spec['duration']>self.technical_duration_limit:raise AgentBlocked('failed','STANDALONE_TECHNICAL_DURATION_LIMIT')
                atomic_json(technical/'requirements/request.json',{k:spec[k] for k in ('width','height','fps','duration')})
                from ..render_bridge import host_runtime
                atomic_json(technical/'requirements/runtime.json',host_runtime())
                for filename in ('render.mjs','request_render.py'):
                    shutil.copyfile(self.registry.root/'trendflow'/filename,technical/'tools'/filename)
                for relative in spec.get('input_files',[]):
                    if Path(relative).parts[0] not in ('src','assets','audio','out','qa','narration','storyboard'):
                        raise AgentBlocked('failed','TECHNICAL_SUPERVISOR_INPUT_DENIED')
                    source=safe_path(workspace,relative);target=safe_path(technical,relative,exists=False)
                    if source.stat().st_size>20_000_000:raise AgentBlocked('failed','TECHNICAL_INPUT_SIZE_LIMIT')
                    if source.suffix.lower() in ('.json','.md','.txt','.html','.css','.js','.mjs','.svg','.py'):
                        text=source.read_text(encoding='utf-8')
                        if self.sanitize(text)!=text:raise AgentBlocked('failed','SENSITIVE_TECHNICAL_INPUT_REJECTED')
                    target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
                if role.model_alias in self.router.bindings and self.source!='mock':
                    executor=getattr(self.router.bindings[role.model_alias],'executor',None)
                    if executor is None or Path(executor.workspace).resolve()!=technical.resolve():
                        raise AgentBlocked('failed','CODEX_WORKSPACE_MISMATCH')
                    if executor.settings.execution_environment!='wsl':raise AgentBlocked('failed','EXISTING_WSL2_REQUIRED')
            if task.output_schema:
                try:jsonschema.Draft202012Validator.check_schema(task.output_schema)
                except jsonschema.SchemaError:raise AgentBlocked('failed','TASK_OUTPUT_SCHEMA_INVALID') from None
            # In-progress reservation is durable before any model request; failures cannot silently retry.
            atomic_json(attempted,{'task_id':task.task_id,'role_id':role.role_id,'model_alias':role.model_alias,
                                  'evidence_source':self.source,'status':'in_progress','max_output_tokens':task.max_output_tokens,
                                  'automatic_retries':0,'inputs':built['records'],'calls_started':1,
                                  'read_timeout':task.read_timeout,'task_timeout':min(task.timeout,role.timeout),
                                  'role_definition_sha256':hashlib.sha256(json.dumps(role.model_dump(),sort_keys=True).encode()).hexdigest(),
                                  'sanitized_context_sha256':hashlib.sha256((system+prompt).encode()).hexdigest()})
            calls_started=1;event('model_request_started',{'model_alias':role.model_alias,'max_output_tokens':task.max_output_tokens,'media_blocks':len(built['media'])})
            async with asyncio.timeout(min(task.timeout,role.timeout)):
                if role.model_family=='Codex':
                    result.warnings.append('CODEX_OUTPUT_LIMIT_IS_ADVISORY: existing executor preserves its own token accounting; timeout and single-turn reservation are enforced')
                    # Fresh role context; existing host-created App Server keeps its exact auth and sandbox.
                    instructions=system+'\n\n'+prompt+'\nReturn only the contract JSON. Actual source/media/check files must exist in the current technical sandbox; report file paths relative to it. Never claim checks not run. Supervisor state is outside your workspace. Reuse tools/render.mjs and tools/request_render.py; the existing trusted RenderBridge handles approved render requests. Output token cap is a requested response limit; the unchanged Codex executor cannot enforce an API max_tokens field.'
                    if role.model_alias in self.router.bindings:
                        try:response=await self.router.generate_text(role.model_alias,instructions)
                        except BaseException:
                            bound=self.router.provider(role.model_alias)
                            if hasattr(bound,'cancel'):await asyncio.shield(bound.cancel())
                            raise
                    else:
                        async with self.codex_factory(technical,event,role) as executor:
                            from ..gateway.executor import CodexProvider
                            router=AgentRouter(self.gateway,existing_executor=executor)
                            try:response=await router.generate_text(role.model_alias,instructions)
                            except BaseException:
                                await asyncio.shield(executor.interrupt());raise
                    result.warnings.append('Codex actual model ID is unknown unless the existing executor reports it; role label is not a model ID')
                else:
                    content=prompt
                    if built['media']:
                        text={'text':prompt} if protocol=='gemini' else {'type':'text','text':prompt}
                        content=[text,*built['media']]
                    request=Request(messages=[{'role':'user','content':content}],system=system,schema=role.output_schema,
                                    max_tokens=task.max_output_tokens,read_timeout=task.read_timeout,allow_paid=allow_paid,allow_media=allow_media)
                    from ..gateway.observations import response_observer,request_observer
                    def retain_request_parameters(body):
                        parameters={key:body[key] for key in ('model','max_tokens','max_completion_tokens','max_output_tokens') if key in body}
                        if protocol=='chat':
                            limits=[parameters[k] for k in ('max_tokens','max_completion_tokens') if k in parameters]
                            if limits!=[task.max_output_tokens]:raise AgentBlocked('failed','REQUEST_OUTPUT_PARAMETER_MISMATCH')
                        atomic_json(folder/'request-parameters.json',{'task_id':task.task_id,'protocol':protocol,
                            'parameters':parameters,'requested_output_tokens':task.max_output_tokens,'read_timeout':task.read_timeout,
                            'task_timeout':min(task.timeout,role.timeout),'checked_before_submission':True})
                    def retain_provider_response(status,body):
                        item={'task_id':task.task_id,'evidence_source':self.source,'validation_status':'unvalidated_response',
                              'http_status':status,'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)}
                        try:text=body.decode('utf-8')
                        except UnicodeDecodeError:text=None
                        if text is None:item['omitted']='non_utf8_response'
                        elif self.sanitize(text)!=text:item['omitted']='sensitive_response_rejected'
                        elif len(body)>1000000:item['omitted']='response_exceeds_local_retention_limit'
                        else:item['body']=text
                        atomic_json(folder/'provider-response.json',item)
                    observation=response_observer.set(retain_provider_response)
                    request_observation=request_observer.set(retain_request_parameters)
                    try:response=await self.router.generate(role.model_alias,request)
                    finally:
                        response_observer.reset(observation)
                        request_observer.reset(request_observation)
            result.usage=self.sanitize(response.usage)
            raw=response.model_dump()
            raw_bytes=json.dumps(raw,ensure_ascii=False).encode('utf-8')
            retained={'task_id':task.task_id,'evidence_source':self.source,'validation_status':'unvalidated_response',
                      'sha256':hashlib.sha256(raw_bytes).hexdigest(),'bytes':len(raw_bytes)}
            if self.sanitize(raw)!=raw:retained['omitted']='sensitive_response_rejected'
            elif len(raw_bytes)>1000000:retained['omitted']='response_exceeds_local_retention_limit'
            else:retained['response']=raw
            atomic_json(folder/'original-response.json',retained)
            reported=response.usage.get('output_tokens')
            if isinstance(reported,(int,float)) and reported>task.max_output_tokens:
                result.warnings.append('UPSTREAM_REPORTED_OUTPUT_EXCEEDS_REQUEST_LIMIT: requested '+str(task.max_output_tokens)+', reported '+str(reported))
            if response.tools:raise AgentBlocked('failed','MODEL_TOOL_CALL_NOT_EXECUTED')
            output=response.structured if response.structured is not None else parse_object(response.text)
            if self.sanitize(output)!=output:raise AgentBlocked('failed','SENSITIVE_MODEL_OUTPUT_REJECTED')
            # Keep safe candidates before Schema as well as semantic validation.
            # It is never a validated artifact or an automatic downstream handoff.
            serialized=json.dumps(output,ensure_ascii=False).encode('utf-8')
            candidate={'task_id':task.task_id,'evidence_source':self.source,'validation_status':'unvalidated_candidate',
                       'content_sha256':hashlib.sha256(serialized).hexdigest(),'bytes':len(serialized)}
            if len(serialized)<=128000:candidate['output']=output
            else:candidate['content_omitted']='candidate_exceeds_local_diagnostic_size_limit'
            atomic_json(folder/'candidate-output.json',candidate)
            try:
                jsonschema.validate(output,role.output_schema)
                if task.output_schema:jsonschema.validate(output,task.output_schema)
            except jsonschema.ValidationError:raise AgentBlocked('failed','OUTPUT_SCHEMA_INVALID') from None
            validation=validate_semantics(role,output,built['inputs'])
            attachments=[]
            if role.model_family=='Codex':
                files=[]
                for doc in output['deliverables'].values():
                    if isinstance(doc,dict):
                        files.extend(doc.get('source_files',[]));files.extend(doc.get('media_files',[]))
                        for check in doc.get('checks',[]):
                            if isinstance(check,dict):files.append(check['evidence_path'])
                if not files:raise AgentBlocked('failed','ACTUAL_CODEX_ARTIFACTS_REQUIRED')
                for relative in files:
                    path=safe_path(technical,relative)
                    if path.suffix.lower() in ('.json','.md','.txt','.html','.css','.js','.mjs','.svg','.py') and path.stat().st_size<=2_000_000:
                        text=path.read_text(encoding='utf-8')
                        if self.sanitize(text)!=text:raise AgentBlocked('failed','SENSITIVE_ARTIFACT_REJECTED')
                    attachments.append({'path':str(path),'sha256':sha(path),'bytes':path.stat().st_size,'kind':'actual_codex_file'})
                if role.role_id=='animation_engineer':
                    if not any(Path(f).suffix.lower() in ('.html','.css','.js','.mjs','.svg') for f in files):
                        raise AgentBlocked('failed','ACTUAL_ANIMATION_SOURCE_REQUIRED')
                if role.role_id in ('composition_engineer','qa_engineer'):
                    try:
                        if role.role_id=='composition_engineer':
                            import imageio_ffmpeg
                            from ..validation import validate_video
                            actual=await asyncio.to_thread(validate_video,technical,built['inputs']['technical_spec'],imageio_ffmpeg.get_ffmpeg_exe())
                        else:
                            if self.isolated_technical_acceptance:
                                from .technical_acceptance import verify_isolated_video
                                actual=await asyncio.to_thread(verify_isolated_video,technical,built['inputs']['technical_spec'])
                            else:
                                from ..production.reviewer import technical_review
                                reviewed=await asyncio.to_thread(technical_review,technical,'agent-host-review')
                                actual=reviewed[0] if isinstance(reviewed,tuple) else reviewed
                        atomic_json(folder/'host-technical-verification.json',actual)
                        if role.role_id=='qa_engineer' and not actual.get('passed'):
                            if output['deliverables']['technical-review.json']['overall']=='pass':
                                raise AgentBlocked('failed','HOST_TECHNICAL_CHECK_DISAGREES')
                        validation['host_technical_measurements']=actual
                    except AgentBlocked:raise
                    except Exception:raise AgentBlocked('failed','HOST_TECHNICAL_VERIFICATION_FAILED') from None
            stage=folder/'validated';stage.mkdir(exist_ok=True)
            paths=[]
            if any(Path(name).name!=name or Path(name).suffix.lower() not in ('.json','.md') for name in output['deliverables']):
                raise AgentBlocked('failed','DELIVERABLE_NAME_DENIED')
            for name,value in output['deliverables'].items():
                if Path(name).name!=name or Path(name).suffix.lower() not in ('.json','.md'):
                    raise AgentBlocked('failed','DELIVERABLE_NAME_DENIED')
                path=stage/name
                if name.endswith('.json'):atomic_json(path,value)
                else:path.write_text(value,encoding='utf-8')
                paths.append({'path':str(path),'sha256':sha(path),'bytes':path.stat().st_size,'kind':'validated_deliverable'})
            result.status='completed';result.summary=output['summary'];result.artifacts=[*paths,*attachments]
            result.validation_result=validation;result.warnings.extend(output['warnings'])
            atomic_json(folder/'validated-output.json',output)
        except AgentBlocked as exc:
            result.status=exc.status;result.error={'code':exc.code}
        except GatewayError as exc:
            category=exc.diagnostic['category']
            result.status='unavailable' if category in UNAVAILABLE else 'failed'
            result.error={'code':'MODEL_UNAVAILABLE' if result.status=='unavailable' else 'MODEL_REQUEST_FAILED',**self.sanitize(exc.diagnostic)}
            result.usage=self.sanitize(exc.usage)
        except (TimeoutError,asyncio.TimeoutError):
            result.status='failed';result.error={'code':'AGENT_TIMEOUT','timeout_phase':'task_deadline','usage_may_have_been_consumed':bool(calls_started)}
        except asyncio.CancelledError:
            result.status='cancelled';result.error={'code':'AGENT_CANCELLED','usage_may_have_been_consumed':bool(calls_started)}
        except (ValueError,KeyError,TypeError,IndexError):
            result.status='failed';result.error={'code':'INVALID_ROLE_INPUT_OR_MODEL_RESPONSE'}
        except Exception as exc:
            result.status='failed';result.error={'code':'HOST_EXECUTION_FAILED'}
            from ..app_server import ExecutionError
            if isinstance(exc,ExecutionError) and exc.category in {'workspace_routing','network','model','authentication','sandbox','runtime','quota','render','execution'}:
                # Stable category only: RPC exception text can contain local paths or secrets.
                result.error['category']=exc.category
        finally:
            result.duration=time.monotonic()-started
            result.usage.setdefault('cost',None)
            result.validation_result.setdefault('passed',result.status=='completed')
            clean=self.sanitize(result.model_dump())
            # Result and event paths are supervisor-owned, never model-returned paths.
            atomic_json(result_file,clean)
            if calls_started:
                reservation=json.loads(attempted.read_text(encoding='utf-8'))
                reservation.update(status=result.status,usage=result.usage)
                atomic_json(attempted,reservation)
            event('finished',{'status':result.status,'error':result.error,'usage':result.usage,'duration':result.duration})
            lease.unlink(missing_ok=True)
            if technical_lease:technical_lease.unlink(missing_ok=True)
        return AgentResult.model_validate(clean)
