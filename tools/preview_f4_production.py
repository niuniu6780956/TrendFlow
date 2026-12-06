"""Read-only original-route preview; no credential values, requests or permissions created."""
import json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from trendflow.collaboration.scheduler import Scheduler
from trendflow.studio.config import load_config
from trendflow.workbench.authorization import preview,ROLES


def main():
    config=load_config(ROOT/'examples/intelligence/python-cache-30s.json')
    config.evidence_file=str(ROOT/config.evidence_file)
    managed=Path('D:/TrendFlowWorkspace')
    if (managed/'.trendflow-owned-workspace').is_file():config.output_dir=str(managed/'f4-new-topic-30s')
    r=AgentRegistry();runtime=AgentRuntime(r);scheduler=Scheduler(None,runtime)
    roles=[{'id':role.role_id,'name':role.display_name,'alias':role.model_alias,'family':role.model_family,
        'model':getattr(r.gateway.models.get(role.model_alias),'model_id',None),'role_output_budget':role.output_budget,'availability':runtime.availability(role)} for role in r.roles.values()]
    plan=preview(config,ROOT,ROOT/'data/creative',{'use_memory':True,'auto_review':True},roles)
    limits={role:1 for role in ROLES}
    value={'kind':'read_only_authorization_preview','stage':'F.4','topic':config.topic,'config':config.model_dump(),
        'source_inputs':plan['snapshot']['inputs'],'roles':[{**row,'max_initial_calls':limits[row['id']],'effective_request_upper_bound':min(config.budgets.output_tokens,row['role_output_budget']),'actual_route':scheduler.binding({'role_id':row['id']})} for row in plan['roles']],
        'max_agent_units':11,'groups':plan['groups'],'output_parameter_per_call':4096,'initial_units':9,'targeted_revision_units':2,
        'tts':{'max_calls':1,'route':plan['snapshot']['tts_route'],'characters':'unknown until approved final narration; requires actual text hash and character scope'},
        'media':{'max_uploads':2,'scope':'project final full MP4 and at most one revised full MP4; no private references'},
        'fees':'unknown; request output parameter is not a bill cap','blocked':plan['blocked'],'executable':plan['executable'],
        'signature':plan['signature'],'future_inputs':'script, narration, storyboard, PCM and video not generated; no invented hashes',
        'new_model_calls':0,'new_tts_calls':0,'new_media_uploads':0,'authorizations_created':0}
    target=ROOT/'reports/studio/f4/new-topic-preview.local.json';target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
    # Public review deliberately omits machine paths, voice fingerprint and full local memory.
    public={k:v for k,v in value.items() if k not in ('config','source_inputs','tts')}
    public['source_inputs']=[{k:v for k,v in x.items() if k!='path'} for x in value['source_inputs']]
    public['tts']={'max_calls':1,'model':value['tts']['route']['model'],'characters':value['tts']['characters']}
    public['output_policy']='Use already explicitly configured dedicated workspace for new projects; no existing files moved'
    public['config_file']='examples/intelligence/python-cache-30s.json'
    dest=ROOT/'docs/studio/f4-production-preview.json';dest.parent.mkdir(exist_ok=True);dest.write_text(json.dumps(public,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('Original-route preview written; no models/TTS/media called. Blockers:',len(value['blocked']))


if __name__=='__main__':main()
