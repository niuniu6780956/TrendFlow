"""Read-only evidence report. No model invocation or grant import."""
import json
from trendflow.config import ROOT
from trendflow.gateway.config import atomic_json
from trendflow.collaboration import CollaborationStore,Scheduler
from trendflow.agents import AgentRegistry
from trendflow.agents.runtime import AgentRuntime


def main():
    out=ROOT/'reports/collaboration'
    mock=json.loads((out/'mock-report.json').read_text(encoding='utf-8'))
    preparation=json.loads((out/'live-preparation.json').read_text(encoding='utf-8'))
    store=CollaborationStore(ROOT/'data/collaboration');pid=preparation['production_id']
    try:
        registry=AgentRegistry();runtime=AgentRuntime(registry);scheduler=Scheduler(store,runtime)
        live={'production':store.snapshot(pid),'tasks':store.tasks(pid),'attempts':store.attempts(pid),
            'events':store.events(pid,limit=10000),'model_readiness':runtime.doctor()}
        atomic_json(out/'live-handoff-report.json',live)
        usage=live['production']['usage_summary']
        grant_rows=[json.loads(row[0]) for row in store.db.execute('SELECT body FROM grants WHERE pid=?',(pid,))]
        grants=len(grant_rows)
        granted_output=sum(row['preview']['output_budget'] for row in grant_rows)
        deferred=live['production'].get('live_acceptance_decision')=='deferred_by_user_until_gemini_neon_repaired'
        lines=['# V0.5.5-C 协作验收报告','','## 离线团队协作','',
            f"- 结果：{mock['production']['status']}；{len(mock['tasks'])}个逻辑任务覆盖{mock['distinct_roles']}个岗位。",
            '- 所有岗位响应及技术执行均为明确标记的Mock。真实模型请求、媒体上传、Codex执行均为0。',
            '- 覆盖研究→创作→设计→技术→独立审核→总导演决策→版本绑定人工验收。',
            '- 离线验收器模拟人工确认，不将这些确认称作用户对真实作品的验收。','',
            '## 真实跨模型交接','',
            f'- 已建立Ada最小交接项目：{pid}。',
            '- 用户已选择等Gemini Neon修好后再测，项目保存为paused。' if deferred else
            '- 用户在基础连接恢复后明确要求继续原四项计划；阶段产物确认独立保留。' if grants else '- 真实验收尚待用户明确授权。',
            '- GPT开场→Gemini实际解说稿→GPT分镜→DeepSeek审核；没有用旧稿或其他模型替代缺失上游。',
            f"- C阶段预留真实尝试：{len(live['attempts'])}；已记录授权：{grants}；当前项目状态：{live['production']['status']}。",
            '- 四项任务状态与真实收据见下表；基础连接成功或Mock不计作真实协作通过。不复用B阶段已消耗的额度。',
            '- 原始四项输出请求预算1536/1024/1536/2048，合计6144 Token；显式授权的新尝试单独记录，无自动重试或媒体。',
            f'- 当前累计授权{grants}个任务尝试，输出请求预算合计{granted_output} Token；输入另计，费用未知，请求参数不代表账单硬上限。',
            '- 未获得真实上游交付、阶段确认或预算异常核查时，调度器阻塞下游，不用替代稿继续。','',
            '| 任务 | 当前状态 | 原因 | 实际尝试数 |','|---|---|---|---|']
        for task in live['tasks']:
            tid=task['spec']['task_id'];reason=json.dumps(task.get('reason'),ensure_ascii=False)
            lines.append('| '+ ' | '.join((tid,task['status'],reason.replace('|','\\|'),str(len(store.attempts(pid,tid)))))+' |')
        lines += ['',
            '## 本地模型观察（不等于本阶段专业任务成功）','',
            '| 岗位 | 实际模型 | 当前本地状态 |','|---|---|---|']
        for role in ('chief_director','hook_director','head_writer','content_reviewer','audiovisual_reviewer'):
            row=next(r for r in live['model_readiness'] if r['role_id']==role)
            lines.append(f"| {row['display_name']} | {row.get('model_id','unknown')} | {row['status']} / {row.get('code')} |")
        lines+=['','Claude新站基础文本通过属于此前A连接测试，不冒充C总导演计划验收。',
            'Gemini与DeepSeek的新号池普通文本连接已恢复；DeepSeek此前两次B岗位重试为length截断，历史仍保留。',
            '没有在本阶段重新消耗额度验证媒体，未验证能力继续阻塞。','',
            '## 模型阻塞与恢复','',
            '专项覆盖局部模型故障、能力缺失、超时、不完整响应、Schema失败、独立分支继续、下游阻塞、',
            '新尝试重新授权、未知计费中断、重启复用产物、并发互斥、版本确认、跨项目隔离及超额暂停。',
            '实际模型恢复后需doctor/inspect核对；已发生的失败尝试必须retry-task并授权新的尝试。',
            '真实协作是否完成以本阶段实际任务、收据和版本确认记录为准，不把Mock恢复称为真实恢复成功。','',
            '## 用量与边界','',
            '本项目按用户要求仅记录Token超额，不因此暂停；单任务授权和产物确认继续生效。' if live['production'].get('budget_policy')=='record_only' else 'Token超额默认暂停相应预算范围。',
            json.dumps(usage,ensure_ascii=False,indent=2),
            '本阶段真实媒体上传0；请求次数与用量见上述收据汇总。金额未知为null，不记作零。历史A/B费用另行保留。',
            '既有Node vendor ENAMETOOLONG、symlink EPERM、章节夹具404保留原记录，未修复或改称通过。',
            '未开发长期记忆、完整智能预算、自动反馈修订、Web UI或十分钟成片。停留V0.5.5-C。','']
        (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')
        print(json.dumps({'report':str(out/'report.md'),'live_attempts':len(live['attempts']),'model_requests_by_report':0},ensure_ascii=False))
    finally:store.close()


if __name__=='__main__':main()
