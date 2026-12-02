"""Package only actual successful production artifacts and measured results."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import sqlite3

from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.production.store import ProductionStore
from trendflow.production.services import ProductionServices,read,digest


def main():
    parser=argparse.ArgumentParser();parser.add_argument('task_id');parser.add_argument('--out',type=Path,default=ROOT/'output/TrendFlow-AutoFA-V0.5');args=parser.parse_args()
    store=ProductionStore();task=store.get(args.task_id);p=Path(task.workspace);target=args.out.resolve()
    if task.status!='delivered':raise ValueError('Actual task must be delivered before final packaging')
    if not target.is_relative_to(ROOT/'output'):raise ValueError('Deliverable stays under project output directory')
    report=read(p/task.review_report)
    if not report['technical']['passed'] or report['repair_tasks']:raise ValueError('Final measured review still has blockers')
    target.mkdir(parents=True,exist_ok=True)
    if (target/'production-task.json').exists() and read(target/'production-task.json')['task_id']!=task.task_id:raise ValueError('Do not overwrite another task; choose a distinct --out path')
    # Files come from this new task only. Never substitute a reference/old film.
    for folder in ('research','narration','storyboard','src','assets','audio','requirements','tools','logs'):
        for path in (p/folder).rglob('*'):
            if path.is_symlink() or not path.resolve().is_relative_to(p):raise ValueError('Delivery artifact escapes workspace')
        shutil.copytree(p/folder,target/folder,dirs_exist_ok=True)
    (target/'out').mkdir(exist_ok=True);(target/'qa').mkdir(exist_ok=True)
    shutil.copy2(p/'out/final.mp4',target/'AutoFA-1080p.mp4');shutil.copy2(p/'audio/narration.wav',target/'MiniMax-narration.wav')
    shutil.copy2(p/'narration/script.md',target/'中文解说稿.md');shutil.copy2(p/'out/poster.png',target/'poster.png')
    shutil.copytree(p/'out/versions',target/'versions',dirs_exist_ok=True)
    for path in (p/'qa').rglob('*'):
        if path.is_file() and (path.suffix in ('.json','.md','.log') or path.name.startswith('contact-') or path.name=='transition-strip.jpg'):
            dest=target/'qa'/path.relative_to(p/'qa');dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
    shutil.copy2(p/task.review_report,target/'review-report.json')
    service=ProductionServices(task,store);usage=service.usage_report();save(p/'out/consumption-report.json',usage);save(target/'consumption-report.json',usage)
    task.model_consumption=usage['turns'];store.put(task)
    save(target/'production-task.json',task.model_dump(mode='json'))
    (target/'rebuild.ps1').write_text('''$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$env:PYTHONPATH = $projectRoot
$env:PYTHONUTF8 = '1'
& (Join-Path $projectRoot '.venv/Scripts/python.exe') (Join-Path $projectRoot 'tools/rebuild_production.py') $PSScriptRoot
''',encoding='utf-8')
    tests=(ROOT/'logs/pipeline-full-regression.log').read_text(encoding='utf-8')
    shutil.copy2(ROOT/'logs/pipeline-full-regression.log',target/'automated-tests.log')
    final_sha=digest(target/'AutoFA-1080p.mp4');reference_sha=digest(ROOT/'trendflow-v02/out/AI-Agent-1080p.mp4')
    if final_sha==reference_sha:raise ValueError('Final must not equal historical visual baseline')
    claims=read(p/'research/report.json')['facts'];voice=read(p/'narration/voice-usage.json')
    versions={name:importlib.metadata.version(name) for name in ('openai-codex','langgraph','langgraph-checkpoint-sqlite','onnxruntime','tokenizers','Pillow')}
    database=store.db
    attempts=[dict(row) for row in database.execute('SELECT * FROM stage_attempts WHERE task_id=? ORDER BY id',(task.task_id,))]
    for row in attempts:
        row['metrics']=json.loads(row.pop('metrics_json') or '{}');row['error']=json.loads(row.pop('error_json') or 'null')
    source_rows=[dict(row) for row in database.execute('SELECT * FROM production_sources WHERE task_id=?',(task.task_id,))]
    windows_peak=max((m.get('windows_process_tree_peak_rss_mib',0) for m in task.stage_metrics),default=0)
    actual={'created_at':now(),'task_id':task.task_id,'status':task.status,'topic':task.topic,'workspace':str(p),'delivery':str(target),
        'video':{'path':str(target/'AutoFA-1080p.mp4'),'sha256':final_sha,'reference_sha256':reference_sha,'is_new_render':final_sha!=reference_sha,
            'width':1920,'height':1080,'fps':30,'duration':report['technical']['duration'],'decoded_frames':report['technical']['actual_decoded_frames']},
        'source_count':len(source_rows),'fact_count':len(claims),'sources':source_rows,'technical':report['technical'],'multimodal':report['multimodal'],
        'voice_usage':voice,'model_usage':usage,'stage_attempts':attempts,'revisions':task.revisions,'video_versions':task.videos,'tests':tests,'runtime_versions':versions,
        'resource_measurement':{'max_windows_process_tree_rss_mib':windows_peak,'scope':'Includes owned Windows children, may double-count shared pages; does not separately measure Linux App Server RSS. Per-stage system CPU includes other workstation activity.'},
        'render_engine_sha256':digest(ROOT/'trendflow/render.mjs'),'safety':'No broader Codex filesystem/network permissions; additional read-only evidence/version protection. Original render engine unchanged. No BGE, CUDA, server, Redis, remote embedding or automatic publishing.',
        'verification_scope':{'actual_this_run':['Exact selected event loaded from real news DB','Live publisher article and official repository README retrieval','Grounded research7 source claims','Script per-segment factual review','Actual MiniMax3 calls and provider timing','WSL Codex source authoring and trusted encoding','Actual MP4 decoding/DOM geometry/image-based review','Checkpoint pause/resume and failure recovery','Versioned feedback revisions'],
            'not_rerun_as_new_v05_acceptance':['Automatic fresh news collection and a new topic choice; this acceptance intentionally reused the previously autonomously chosen real AutoFA topic. Existing collector/selection acceptance remains separate.'],
            'human_required':['Voice naturalness/pronunciation','Full continuous movement and pacing','Final visual/editorial acceptance'],
            'not_claimed':['Independent reproduction of NVIDIA experiment','Human-approved voice or motion quality','Exact currency charge or provider-internal model RPC count']}}
    save(target/'acceptance-report.json',actual)
    totals=usage['thread_total_deltas_summed'];tech=report['technical'];failed=[name for name,passed in tech['checks'].items() if not passed]
    lines=['# TrendFlow V0.5 实际生产验收报告','',f'任务：{task.task_id}；生成时间：{now()}（UTC，用户时区Asia/Shanghai）。','',
        '## 新任务交付','',f'**《{task.topic["title"]}》**，{tech["duration"]}秒、1920×1080、30FPS、实际全片解码{tech["actual_decoded_frames"]}帧。最终文件：AutoFA-1080p.mp4。',
        f'该文件与历史AI-Agent参考成片指纹不同；新任务独立生成源码、配音和视频，不以历史片替代。共保留{len(task.videos)}个正式版本和{len(task.revisions)}次反馈修订。','',
        '## V0.4.3 核对与实现范围','',
        '- 起始实际版本为V0.4.2，未发现V0.4.3研究、证据或文案审核代码。现已补齐，并由LangGraph串联原有业务服务。',
        '- 新增ProductionTask/Pydantic协议、SQLite任务/来源/事实/阶段事件及LangGraph检查点、CLI运行/状态/恢复/取消/审片/修改/产物。',
        '- 保留E5 INT8 CPU缓存、TF-IDF、MiniMax B韵律、WSL隔离、官方SDK和原视频引擎；没有服务器、Redis、BGE-M3或发布系统。','',
        '## 真实研究、配音和修订','',
        f'- 从真实新闻数据库精确读取已自主选出的AutoFA事件；可信服务实际抓取{len(source_rows)}份官方资料，保留URL、时间、正文指纹和仓库blob SHA；研究形成{len(claims)}条可追溯来源主张。',
        '- 案例及工具机制明确归因NVIDIA；作者推测与已观察行为区分。两份同厂商资料不冒充独立复现。文案逐段审核通过后才进入配音。',
        f'- MiniMax {voice["budget"]["model"]} / {voice["budget"]["voice_id"]} / B：实际{voice["requests_sent"]}次合成，提交{voice["requested_characters"]}字符，服务商回报{voice["provider_reported_billed_characters"]}计费字符，未超过700预算。独立WAV：MiniMax-narration.wav；真实时间轴在narration目录。',
        '- 修订复用真实配音、音轨、素材和创作会话，未为动画改动重新生成语音。源码按镜头局部修改，经原引擎整片重新编码，不虚报为局部分段编码。',
        *[f'- 修订{r["round"]}：{r["feedback"]}' for r in task.revisions],'',
        '## 程序检测与图像审片','',
        f'- {len(tech["checks"])}项程序检查：失败项{failed or "无"}。包括全片解码、流规格、黑帧、字幕原文与真实时间、完整镜头时间轴、锁定音频指纹、逐字幕中点DOM边界、音量和峰值。',
        f'- 成片实测响度{tech["loudness"]["input_i"]} LUFS，真峰值{tech["loudness"]["input_tp"]} dBTP；所有解码帧经空间缩小进行异常诊断。近静止区间是审片线索，不自动等于缺陷。',
        '- 多模态模型输入为最终MP4实际解码的12帧和一个转场6帧。Reviewer线程未参与创作，不读取源码。具体观察与时间码见review-report.json。',
        '- 约9.8秒处标签拥挤由两个图像审片独立指出，按具体范围修复。配音自然度、全片连续运动与最终视觉验收仍需用户判断，未伪造听音或整片观看结论。','',
        '## 消耗与资源','',
        f'- 官方SDK / WSL Codex App Server，请求模型{usage["model"]}。实际{usage["actual_app_server_turns"]}个App Server turn；编码turn内部可能多次调用模型，精确底层RPC数量不由SDK直接提供。',
        f'- 按线程累计差额统计：输入{totals["inputTokens"]:,} Token，输出{totals["outputTokens"]:,} Token，缓存输入{totals["cachedInputTokens"]:,} Token（包含在输入内），合计{totals["totalTokens"]:,}。未仅取最后一次内部请求，也未重复相加多轮累计数。',
        '- 实际货币扣款、MiniMax余额及ChatGPT剩余额度接口未提供，保持未知。没有额外远程Embedding或其他付费API；MiniMax为已授权的真实3次调用。宿主开发/独立审片会话Token不在SDK计量范围内，不编造数值。',
        f'- 单独Token计量缺失的turn：{usage["turns_without_reported_totals"] or "无"}。总计是SDK已回报的累计差额；中断请求未返单独计量时不补零，也不宣称其实际用量为零。',
        f'- 阶段采样的Windows工作进程树峰值RSS {windows_peak:.1f} MiB；共享页可能重复，WSL内模型客户端独立RSS未单测。各阶段耗时、系统CPU、最低可用内存在acceptance-report.json。',
        '- 一个生产worker串行调度；向量推理与渲染互斥。没有降低隔离策略，新增来源和归档只读保护，渲染引擎指纹保持原值。','',
        '## 恢复、测试与尚需人工确认','',
        '- 实际在配音后暂停并从SQLite检查点恢复，前面已完成阶段未重跑。首轮独立审片因本机FFmpeg不支持旧-vsync参数失败，修复为-fps_mode passthrough后从审片恢复，未重复配音或创作。',
        '- 实际发现并修复了空只读锁占位文件的恢复问题；仅恢复本任务空元数据锁为目录，未放宽沙箱。另补齐失败时保留原修改指令。实际执行一次协作取消并恢复到指定局部修改，取消记录见项目logs/pipeline-v05-cancel-validation.json。',
        '- 自动化真实使用LangGraph+SQLite检验失败重试、动态中断、已完成阶段复用、两轮上限、证据约束、字幕范围、Token差额和受控进程取消。单元fixture不作真实成片证据。','',
        '```text',tests.strip(),'```','',
        '- 此次真实验收为指定现有真实AutoFA选题的生产模式。自动从新一轮采集另选新题的V0.5路径实现了，但未混称为本次另一次真实采集选题验收；此前新闻与选题验收记录保留。',
        '- NVIDIA实验未独立复现；最终配音听感、连续动效和视觉满意度尚待用户终审。','',
        '## 文件与重建','',
        '- 中文解说稿.md；research/report.md与源指纹；narration/prosody.json、timeline.json、captions.srt；storyboard/；src/与assets/；audio/；review-report.json；versions/；logs/；consumption-report.json。',
        '- 当前包保留可编辑源码与已生成音轨。运行rebuild.ps1可通过项目已验证渲染器重建，绝不重新调用模型或TTS。',
        f'- 原始工作空间：{p}；持久任务数据库：data/production.sqlite3；图检查点：data/production-checkpoints.sqlite3。']
    (target/'acceptance-report.md').write_text('\n'.join(lines),encoding='utf-8')
    (target/'README.md').write_text('# AutoFA 新任务交付\n\n先播放AutoFA-1080p.mp4；完整实测与边界见acceptance-report.md。配音、连续运动与最终视觉效果需用户终审。\n\n重建：在此项目环境运行rebuild.ps1，复用已生成音轨，不调用TTS或Codex。所有中间产物和正式修订版本均在本目录，原始数据库与完整源码在项目根目录。\n',encoding='utf-8')
    store.close();print(json.dumps({'delivery':str(target),'video':str(target/'AutoFA-1080p.mp4'),'sha256':final_sha,'versions':len(task.videos),'voice_billed_characters':voice['provider_reported_billed_characters']},ensure_ascii=False))


if __name__=='__main__':main()
