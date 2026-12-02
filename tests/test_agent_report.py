import json
from tools.agent_report import collect_real_records, build_billing


def test_report_preserves_history_and_deduplicates_latest(tmp_path):
    out=tmp_path/'reports'
    for folder in ('history','live'):
        (out/folder).mkdir(parents=True)
    def save(folder,name,task,source='real',status='failed'):
        (out/folder/name).write_text(json.dumps({'role_id':'head_writer','result':{
            'task_id':task,'evidence_source':source,'status':status}}),encoding='utf-8')
    save('history','old.json','old')
    save('history','new.json','new')
    save('live','head_writer.json','new',status='completed')
    save('history','mock.json','mock','mock')
    rows=collect_real_records(out)
    assert len(rows)==2
    assert next(r for r in rows if r['result']['task_id']=='new')['result']['status']=='completed'


def test_billing_uses_receipts_and_each_attempt_budget(tmp_path):
    records=[]
    for task,started,usage,budget in [('old',1,{},10),('new',1,{'input_tokens':7,'output_tokens':11},10),
                                      ('blocked',0,{},10)]:
        workspace=tmp_path/'workspaces'/task
        path=workspace/'agents'/task/'attempt.json';path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'task_id':task,'evidence_source':'real','calls_started':started}))
        records.append({'role_id':'head_writer','workspace':str(workspace),'requested_max_output_tokens':budget,
                        'result':{'task_id':task,'usage':usage}})
    billing=build_billing(tmp_path,records,{'roles':{'head_writer':{'max_output_tokens':999}}})
    assert billing['calls_started']==2 and billing['calls_missing_attempt_receipt']==0
    assert billing['reported_input_tokens']==7 and billing['reported_output_tokens']==11
    assert billing['calls_missing_token_usage']==1
    assert billing['cost'] is None
    assert billing['request_limit_discrepancies']==[{'task_id':'new','role_id':'head_writer',
        'requested_max_output_tokens':10,'reported_output_tokens':11}]


def test_missing_receipt_is_unknown_not_assumed_call(tmp_path):
    billing=build_billing(tmp_path,[{'role_id':'head_writer','workspace':str(tmp_path/'outside'),
        'result':{'task_id':'x','usage':{}}}],{})
    assert billing['calls_started']==0 and billing['calls_missing_attempt_receipt']==1
