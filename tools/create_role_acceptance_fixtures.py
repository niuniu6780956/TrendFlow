"""Prepare small professional test inputs. Never calls a model or synthesizes voice."""
import copy
import json
from datetime import datetime,timezone
from pathlib import Path
from trendflow.agents import AgentTask,ArtifactInput
from trendflow.gateway.config import atomic_json


def main():
    root=Path(__file__).resolve().parents[1];out=root/'examples/agents/ada-opening';out.mkdir(parents=True,exist_ok=True)
    observed=datetime.now(timezone.utc).isoformat()
    # Short exact excerpts; full pages were checked against two institutional biographies.
    evidence=[{'id':'E1','url':'https://www.computerhistory.org/babbage/adalovelace/',
               'body':'Ada Lovelace (1815-1852)','retrieved_at':observed},
              {'id':'E2','url':'https://www.theiet.org/membership/library-and-archives/the-iet-archives/biographies/ada-countess-of-lovelace',
               'body':'In 1843 Ada translated a paper','retrieved_at':observed}]
    facts=[{'id':'F1','statement':'计算机历史博物馆资料标示 Ada Lovelace 的生卒年为1815年至1852年。','source_id':'E1','quote':'(1815-1852)','verification_status':'source_claim'},
           {'id':'F2','statement':'IET生平资料记述 Ada 在1843年翻译了一篇论文。','source_id':'E2','quote':'Ada translated a paper','verification_status':'source_claim'}]
    wrong={'id':'F3','statement':'Ada Lovelace出生于1915年。','source_id':'E1','quote':'(1815-1852)','verification_status':'unknown'}
    brief={'topic':'Ada Lovelace：从一份1843年的译稿进入人物故事','audience':'不了解计算史的普通中文观众','duration_seconds':20,'genre':'documentary'}
    story={'main_question':'这位人物与1843年的译稿如何引出后续研究？','beats':[{'start':0,'end':3,'purpose':'明确人物与译稿主题','evidence_ids':['F2']},{'start':3,'end':15,'purpose':'用已给来源的年份和行为建立人物线索，不补造动机','evidence_ids':['F1','F2']},{'start':15,'end':20,'purpose':'提出后续需要资料回答的问题，不先给未经证实的结论','evidence_ids':['F2']}]}
    hook={'opening':'1843年，Ada Lovelace翻译了一篇论文。这份译稿，为何会进入计算史的讨论？','duration_seconds':20}
    fixed_script={'text':'1843年，Ada Lovelace翻译了一篇论文。她的生卒年是1815到1852年。接下来，我们从这份译稿出发，继续寻找资料，理解她的故事。','fact_ids':['F1','F2']}
    faulty_script={'text':'Ada Lovelace出生于1915年，却在1843年翻译了一篇论文。这两个年份都已经证实。','fact_ids':['F2','F3']}
    artifacts={'brief':brief,'facts':facts,'fact-check-facts':facts+[wrong],'evidence':evidence,'story':story,'hook':hook,'script':fixed_script,'faulty-script':faulty_script,
               'art-direction':{'visual_language':'Bold Editorial Motion：大字年份与文稿图形连续变形，来源限定可读呈现','rules':['核心年份大字呈现','不伪造历史影像或人物名言','每镜明确焦点，连续运动，少文字']}}
    for name,value in artifacts.items():atomic_json(out/(name+'.json'),value)
    tasks={
        'head_writer':('创作15至20秒人物纪录片开场稿；只用F1/F2，不把待研究问题写成既有结论，预计时长不是实测配音。',1024,{'brief':'brief','facts':'facts','evidence':'evidence','story':'story','hook':'hook'}),
        'hook_director':('独立提出至少三个实质不同的15至20秒开场方案，前3秒明确Ada与译稿主题；不得补造资料中没有的历史细节。',1536,{'brief':'brief','facts':'facts','evidence':'evidence'}),
        'storyboard_director':('根据固定测试文案设计覆盖0至20秒的结构化分镜；不得扩写史实或捏造历史画面，时间标明为策划估算。',1536,{'brief':'brief','facts':'facts','script':'script','art_direction':'art-direction'}),
        'fact_checker':('核验全部三条测试主张，依据原文年份检查F3，不依赖常识补造引文；区分来源自报和矛盾。',2048,{'brief':'brief','facts':'fact-check-facts','evidence':'evidence'}),
        'content_reviewer':('独立审核含已知错误的测试稿，检查出生年份与行为年份的逻辑问题，逐条审核F1/F2/F3，给出可追溯修订。',2048,{'brief':'brief','facts':'fact-check-facts','evidence':'evidence','script':'faulty-script'})}
    for role,(objective,tokens,kinds) in tasks.items():
        task=AgentTask(role_id=role,objective=objective,max_output_tokens=tokens,timeout=180,
                       input_artifacts=[ArtifactInput(artifact_type=k,path=v+'.json') for k,v in kinds.items()])
        atomic_json(out/(role+'-task.json'),task.model_dump())
    atomic_json(out/'oracle.json',{'purpose':'Only used by independent test evaluator; never sent to the agents',
                                 'fact_checker':{'F1':'source_claim','F2':'source_claim','F3':'contradicted'},
                                 'content_reviewer':{'F3':'contradicted'},'head_writer':{'narration_must_not_contain':['1915'],'duration_range':[15,20]},
                                 'sources_checked_at':observed,'source_basis':'CHM and IET institutional biographies; source assertions remain attributed, not experimental reproduction'})
    print(json.dumps({'fixture_directory':str(out),'planned_live_roles':list(tasks),'model_requests_sent':0},ensure_ascii=False))


if __name__=='__main__':main()
