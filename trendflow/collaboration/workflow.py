"""LangGraph wave cursors reuse existing SQLite checkpoint infrastructure.

Recovery always reads authoritative collaboration tables. Replaying a graph node cannot
repeat a durable task reservation. Human gates interrupt instead of spinning.
"""
from typing import TypedDict
from langgraph.graph import StateGraph,START,END
from langgraph.types import interrupt,Command
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


class TeamCursor(TypedDict):
    production_id: str
    progressed: bool


def make_team_graph(scheduler,saver):
    graph=StateGraph(TeamCursor)
    async def dispatch(state):
        progressed=await scheduler.wave(state['production_id'])
        return {'progressed':progressed}
    async def human(state):
        scheduler.finish(state['production_id'])
        interrupt({'production_id':state['production_id'],'reason':'检查实际任务阻塞、版本确认或付费授权后继续。',
                   'authoritative_state':'collaboration.sqlite3'})
        return {'progressed':False}
    graph.add_node('dispatch',dispatch);graph.add_node('human',human)
    graph.add_edge(START,'dispatch')
    graph.add_conditional_edges('dispatch',lambda s:'dispatch' if s['progressed'] else 'human',{'dispatch':'dispatch','human':'human'})
    graph.add_edge('human',END)
    return graph.compile(checkpointer=saver)


async def execute_graph(scheduler,pid):
    async with AsyncSqliteSaver.from_conn_string(str(scheduler.store.root/'team-checkpoints.sqlite3')) as saver:
        graph=make_team_graph(scheduler,saver)
        config={'configurable':{'thread_id':'team:'+pid},'recursion_limit':210}
        snapshot=await graph.aget_state(config)
        if snapshot.next:
            pending=any(t.interrupts for t in snapshot.tasks)
            if pending:
                # Resume the safe human node, then enter a fresh dispatcher pass.
                await graph.ainvoke(Command(resume={'reviewed':True}),config,durability='sync')
            else:
                await graph.ainvoke(None,config,durability='sync')
                return
        await graph.ainvoke({'production_id':pid,'progressed':False},config,durability='sync')
