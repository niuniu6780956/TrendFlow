"""Prepare inspectable Ada live handoffs and authorization draft, sending zero requests."""
import json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.agents import AgentRegistry
from trendflow.gateway.config import atomic_json
from trendflow.collaboration import CollaborationStore,Scheduler
from trendflow.agents.runtime import AgentRuntime
from trendflow.collaboration.planning import install_plan
from trendflow.collaboration.templates import minimal_ada_plan


def main():
    folder=ROOT/'reports/collaboration';folder.mkdir(parents=True,exist_ok=True)
    # This preparation is idempotent: existing prepared projects are inspected, not replaced.
    marker=folder/'live-preparation.json'
    if marker.exists():
        print(marker.read_text(encoding='utf-8'));return
    store=CollaborationStore(ROOT/'data/collaboration');registry=AgentRegistry();runtime=AgentRuntime(registry)
    scheduler=Scheduler(store,runtime)
    try:
        pid=store.create('Ada Lovelace 20秒材料的最小真实跨模型交接；不制作完整视频')
        source=ROOT/'examples/agents/ada-opening'
        values={}
        for name in ('hook_director','head_writer','storyboard_director'):
            task=json.loads((source/(name+'-task.json')).read_text(encoding='utf-8'))
            for entry in task['input_artifacts']:
                kind=entry['artifact_type']
                if kind in ('hook','script'):continue  # Must come from actual current upstream tasks.
                data=entry.get('data')
                if entry.get('path'):
                    p=(source/entry['path']).resolve()
                    if not p.is_relative_to(source):raise ValueError('Fixture path denied')
                    data=json.loads(p.read_text(encoding='utf-8'))
                values.setdefault(kind,data)
        seeds={};inputs=folder/'ada-inputs';inputs.mkdir(exist_ok=True)
        for kind,data in values.items():
            role=next(r for r in registry.roles.values() if kind in r.input_schema['properties'])
            path=inputs/(kind+'.json');atomic_json(path,data)
            seeds[kind]=scheduler.artifacts.register(pid,path,kind,slot='ada/'+kind,schema=role.input_schema['properties'][kind])['artifact_id']
        plan=minimal_ada_plan(registry,pid,seeds);install_plan(store,registry,scheduler.artifacts,pid,plan)
        previews=[scheduler.preview(pid,t.task_id) for t in plan.tasks]
        atomic_json(folder/'live-plan.json',plan.model_dump())
        atomic_json(folder/'live-grants-draft.json',[{'expected':p,'paid':True} for p in previews])
        report={'production_id':pid,'status':'awaiting_explicit_user_authorization','max_calls':4,'output_token_request_sum':6144,
            'automatic_retries':0,'media_uploads':0,'input_and_cost':'input extra; cost unknown',
            'model_requests_sent':0,'authorization_granted':False,'previews':previews,
            'model_readiness':{t.role_id:runtime.availability(registry.get(t.role_id)) for t in plan.tasks},
            'note':'Gemini Neon native 404 is a known cached block. No fallback, no fake script; downstream must wait for real upstream artifacts.'}
        atomic_json(marker,report)
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:store.close()


if __name__=='__main__':main()
