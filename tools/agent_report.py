"""Generate independent-role readiness, mock and real acceptance matrices without requests."""
import json
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime
from trendflow.gateway.config import atomic_json


def collect_real_records(out):
    """Keep historical attempts once; latest copies take precedence."""
    records={}
    for folder in ('history','live'):
        for path in sorted((out/folder).glob('*.json')):
            row=json.loads(path.read_text(encoding='utf-8'));result=row.get('result',{})
            if result.get('evidence_source')=='real' and result.get('task_id'):
                records[result['task_id']]=row
    return list(records.values())


def build_billing(root, records, plan):
    billing={'calls_started':0,'calls_missing_attempt_receipt':0,
             'reported_input_tokens':0,'reported_output_tokens':0,
             'calls_missing_token_usage':0,'cost':None,'request_limit_discrepancies':[]}
    workspace_root=(root/'workspaces').resolve()
    for row in records:
        result=row['result'];task_id=result['task_id']
        receipt=None
        workspace=row.get('workspace')
        if workspace and Path(workspace).resolve().is_relative_to(workspace_root):
            path=(Path(workspace)/'agents'/task_id/'attempt.json').resolve()
            if path.is_relative_to(workspace_root) and path.is_file():
                candidate=json.loads(path.read_text(encoding='utf-8'))
                if candidate.get('task_id')==task_id and candidate.get('evidence_source')=='real':
                    receipt=candidate
        if receipt is None:
            billing['calls_missing_attempt_receipt']+=1
        else:
            billing['calls_started']+=receipt.get('calls_started',0)
        usage=result.get('usage',{})
        for field in ('input_tokens','output_tokens'):
            billing['reported_'+field]+=usage.get(field) or 0
        if (receipt is None or receipt.get('calls_started',0)>0) and any(usage.get(field) is None for field in ('input_tokens','output_tokens')):
            billing['calls_missing_token_usage']+=1
        budget=row.get('requested_max_output_tokens',plan.get('roles',{}).get(row['role_id'],{}).get('max_output_tokens'))
        reported=usage.get('output_tokens')
        if isinstance(reported,(int,float)) and budget is not None and reported>budget:
            billing['request_limit_discrepancies'].append({'task_id':task_id,'role_id':row['role_id'],
                'requested_max_output_tokens':budget,'reported_output_tokens':reported})
    return billing


def main():
    root=Path(__file__).resolve().parents[1];out=root/'reports/role-system';out.mkdir(parents=True,exist_ok=True)
    registry=AgentRegistry();runtime=AgentRuntime(registry);state=runtime.doctor()
    plan_path=out/'live-plan.json';plan=json.loads(plan_path.read_text(encoding='utf-8')) if plan_path.exists() else {}
    rows=[];live_records=collect_real_records(out)
    for status in state:
        rid=status['role_id'];role=registry.get(rid)
        mock_path=out/'mock'/(rid+'.json');mock=json.loads(mock_path.read_text(encoding='utf-8')) if mock_path.exists() else None
        live_path=out/'live'/(rid+'.json');live=json.loads(live_path.read_text(encoding='utf-8')) if live_path.exists() else None
        if live and live['result'].get('evidence_source')=='real':
            original=plan.get('roles',{}).get(rid,{})
            model=registry.gateway.models.get(role.model_alias)
            protocol=(model.protocol or registry.gateway.providers[model.provider].protocol) if model else None
            current=live.get('config_fingerprint',original.get('fingerprint'))==registry.gateway.fingerprint(role.model_alias,protocol) if model else False
            live_status=live['professional_check'] if current else 'historical_different_configuration'
        else:live_status='not_run'
        rows.append({**status,'offline_contract':mock.get('status','not_run') if mock and mock.get('evidence_source')=='mock' else 'not_run',
                     'real_acceptance':live_status,'real_execution_status':live['result']['status'] if live else 'not_run'})
    billing=build_billing(root,live_records,plan)
    report={'phase':'V0.5.5-B','generated_at':datetime.now(timezone.utc).isoformat(),'roles':rows,'status_counts':dict(Counter(x['status'] for x in rows)),
            'real_records':live_records,'billing':billing,'model_requests_sent_by_report':0,
            'scope':'24 independent logical roles only; no team scheduling, memory, feedback loop or web UI',
            'known_issues':['Claude repair ongoing; seven roles preserved and blocked, no automatic replacement.',
                            'Media capability unverified; music/audiovisual review blocked, no media uploads performed in this phase.',
                            'Three Codex roles validated with explicitly mocked executor bindings and existing render regression; no new live Codex turn.',
                            'Real acceptance uses the latest record per role; billing includes all archived attempts and explicit retries. Failures are not relabeled passed.',
                            'Some supplier-reported output counts exceed requested limit; request parameter is not a guaranteed billing cap.',
                            'Historical Node vendor ENAMETOOLONG / symlink EPERM / chapter fixture 404 are preserved, not relabeled passed.']}
    atomic_json(out/'report.json',report)
    lines=['# V0.5.5-B 岗位状态与验收矩阵','','就绪仅代表通过本地前置检查；离线契约不等于真实专业能力通过。','',
           '| 岗位 | 默认家族 | 本地模型别名 | 实际请求模型 ID | 当前状态 | Mock 契约 | 真实任务验收 |','|---|---|---|---|---|---|---|']
    def cell(v):return ('unknown' if v is None else str(v)).replace('|','\\|').replace('\n',' ')
    for row in rows:lines.append('| '+' | '.join(cell(v) for v in (row['display_name'],row['model_family'],row['model_alias'],row.get('model_id'),row['status'],row['offline_contract'],row['real_acceptance']))+' |')
    lines+=['','## 本阶段真实用量','',json.dumps(billing,ensure_ascii=False,indent=2),'','缺失用量及金额为 unknown/null，不代表零消耗。实际报价与账单需要在中转站核对。','','## 已知问题','',*('- '+x for x in report['known_issues']),'']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({'roles':len(rows),'status_counts':report['status_counts'],'billing':billing,'report':str(out/'report.md')},ensure_ascii=False))


if __name__=='__main__':main()
