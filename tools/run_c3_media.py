"""Consume the explicitly authorized five synthetic-media tests once each."""
import asyncio,hashlib,json,time
from trendflow.config import ROOT
from trendflow.gateway.config import Registry,atomic_json
from trendflow.gateway.types import Request
from trendflow.gateway.provider import HTTPModelProvider
from trendflow.gateway.security import GatewayError
from trendflow.gateway.observations import response_observer
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from tools.prepare_c3_media import validate_answer


async def main():
    root=ROOT/'reports/c3/media';plan=json.loads((root/'authorization-preview.json').read_text(encoding='utf-8'))
    with (root/'execution-reservation.json').open('x',encoding='utf-8') as f:
        json.dump({'user_authorized':True,'max_requests':5,'automatic_retries':0,'upload_synthetic_only':True},f)
    current=Registry(ROOT/'config');model=current.models['gemini_media'];p=current.providers[model.provider]
    assert current.fingerprint(model.alias,model.protocol or p.protocol)==plan['binding_fingerprint']
    isolated=root/'isolated-gateway';isolated.mkdir(exist_ok=True)
    for name,rows in [('models',current.models),('providers',current.providers)]:atomic_json(isolated/(name+'.yaml'),{name:[r.model_dump() for r in rows.values()]})
    registry=Registry(isolated);sanitizer=AgentRuntime(AgentRegistry(gateway=registry));sanitizer._load_secrets();results=[]
    for entry in plan['fixtures']:
        kind=entry['kind'];file=root/entry['file'];assert hashlib.sha256(file.read_bytes()).hexdigest()==entry['sha256']
        row={'kind':kind,'model_id_requested':model.model_id,'alias':'gemini_media','provider':model.provider,'protocol':'gemini',
            'fixture_sha256':entry['sha256'],'mime':entry['mime'],'file_bytes':entry['bytes'],'max_output_tokens':entry['output_token_parameter'],
            'serialization_passed':True,'calls_started':0,'media_uploaded':False,'usage':{'cost':None},'billing_status':'unknown','expected':entry['expected'],'automatic_retries':0}
        retained={}
        def observe(status,body):
            retained.update(http_status=status,bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),body=body.decode('utf-8',errors='replace'))
            atomic_json(root/(kind+'.response.private.json'),sanitizer.sanitize(retained))
        observer=response_observer.set(observe);start=time.monotonic()
        try:
            provider=HTTPModelProvider(registry,'gemini_media');request=Request.model_validate(json.loads((root/(kind+'.request.private.json')).read_text(encoding='utf-8')))
            # Credentials and support are checked before reserving the single network attempt.
            assert provider.vault.get(model.credential_ref or model.provider)
            request.allow_paid=True;request.allow_media=True
            row['calls_started']=1;row['media_uploaded']=True;atomic_json(root/(kind+'.acceptance.json'),row)
            result=await provider.generate(request);row['usage']=result.usage
            answer=result.structured if result.structured is not None else json.loads(result.text)
            row.update(status='passed' if validate_answer(kind,answer) else 'failed_understanding',answer=answer,response_complete=True,
                relay_accepted_media=True,understanding_passed=validate_answer(kind,answer))
        except GatewayError as exc:
            row.update(status='failed',error=exc.diagnostic,usage=exc.usage or {'cost':None},understanding_passed=False)
        except Exception as exc:
            row.update(status='blocked' if not row['calls_started'] else 'failed',error={'type':type(exc).__name__,'message':sanitizer.sanitize(str(exc))},understanding_passed=False)
        finally:response_observer.reset(observer)
        body={}
        if retained:
            try:body=json.loads(retained['body'])
            except ValueError:pass
            row['http_status']=retained['http_status'];row['response_sha256']=retained['sha256']
            row['model_id_reported']=body.get('modelVersion');row['finish_reason']=(body.get('candidates') or [{}])[0].get('finishReason')
        row['elapsed_seconds']=round(time.monotonic()-start,3);row=sanitizer.sanitize(row)
        atomic_json(root/(kind+'.acceptance.json'),row);results.append(row);atomic_json(root/'results.json',results)
        print(json.dumps(row,ensure_ascii=False),flush=True)
    assert len(results)==5 and all(r['calls_started']<=1 for r in results)


if __name__=='__main__':asyncio.run(main())
