"""Offline revision preview on a database copy; never confirms a production scope."""
import argparse
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from trendflow.collaboration import CollaborationStore, Scheduler
from trendflow.collaboration.revisions import propose, confirm
from trendflow.collaboration.artifacts import file_hash
from trendflow.config import ROOT


def prepare(data_dir, pid, report_id, segments, issues, max_rounds=2):
    data_dir = Path(data_dir).resolve()
    live = sqlite3.connect((data_dir/'collaboration.sqlite3').as_uri()+'?mode=ro', uri=True)
    def snapshot():
        return {name: live.execute('SELECT * FROM '+name+' ORDER BY rowid').fetchall()
                for name in ('productions','tasks','artifacts','events','attempts','grants','approvals')}
    try:
        before = snapshot()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = sqlite3.connect(root/'collaboration.sqlite3')
            try:
                live.backup(target)
            finally:
                target.close()
            store = CollaborationStore(root)
            try:
                for a in store.artifacts(pid):
                    source = data_dir/a['file_path']
                    if not source.resolve().is_relative_to(data_dir) or file_hash(source)!=a['content_hash']:
                        raise ValueError('Source artifact path/hash mismatch')
                    dest = root/a['file_path']
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source,dest)
                scheduler = Scheduler(store,AgentRuntime(AgentRegistry()))
                proposal = propose(scheduler,pid,report_id,segments,issues,max_rounds)
                # The only confirmation here affects the throwaway database.
                cycle = confirm(scheduler,pid,proposal,proposal['signature'])
                tid = cycle['task_ids'][0]
                writer = scheduler.preview(pid,tid,single_task=True)
                spec = store.task(pid,tid)['spec']
                model = scheduler.registry.gateway.models[writer['model']['alias']]
                provider = scheduler.registry.gateway.providers[model.provider]
                value = {'production_id':pid,'proposal':proposal,'writer_authorization_preview':writer,
                         'scope_confirmed_in_production':False,'production_tasks_installed':False,
                         'future_command':f'python -m trendflow production run {pid} --task {tid} --once',
                         'max_writer_calls':1,'automatic_retries':0,'media_uploads':0,'model_calls_this_round':0,
                         'provider_read_timeout':provider.timeout,'task_timeout':spec['timeout'],
                         'requested_output_tokens':spec['output_budget'],'cost':'unknown','input_tokens':'unknown',
                         'dependent_previews':'Regenerate after actual new dual manuscript and script gate confirmation.',
                         'old_report_not_authorization':True}
            finally:
                store.close()
        if before != snapshot():
            raise ValueError('Production changed while preparing; discard preview')
        value['production_state_unchanged'] = True
        return value
    finally:
        live.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('production_id')
    parser.add_argument('--report',required=True)
    parser.add_argument('--segments',required=True)
    parser.add_argument('--issues',required=True)
    parser.add_argument('--max-rounds',type=int,default=2)
    parser.add_argument('--output',default=str(ROOT/'reports/collaboration/c7/preview.local.json'))
    args=parser.parse_args()
    value=prepare(ROOT/'data/collaboration',args.production_id,args.report,
                  args.segments.split(','),[int(i) for i in args.issues.split(',')],args.max_rounds)
    out=Path(args.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'preview_only':True,'model_calls':0,'signature':value['proposal']['signature'],
                      'production_unchanged':True}))


if __name__=='__main__':
    main()
