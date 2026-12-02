"""Explicit live probe (uses the existing ChatGPT login, no paid API).

This disables automatic AGENTS document loading only for a text-only session;
the filesystem/network sandbox remains in effect. It cannot establish that
file generation or rendering works on a host with broken sandbox provisioning.
"""
import asyncio
import json
from trendflow.config import Settings
from trendflow.mcp_client import CodexMCPClient,thread_id

class ProbeSettings(Settings):
    def policy(self,workspace):
        value = super().policy(workspace)
        value['project_doc_max_bytes'] = 0
        return value

async def main():
    settings = ProbeSettings(timeout=90)
    p = settings.root/'logs/conversation-probe'
    (p/'logs').mkdir(parents=True,exist_ok=True)
    events = []
    try:
        async with CodexMCPClient(settings,p,events.append).connect() as c:
            first = await c.create('Do not use any tools or access any files. Remember this word: PRISM. Reply with PRISM only.')
            sid = thread_id(first)
            assert sid
            second = await c.reply(sid,'Do not use tools. What word did I ask you to remember? Reply with that word only.')
            assert thread_id(second)==sid
            assert 'PRISM' in str(second.content)
            report = {'handshake':True,'discovery':True,'multi_turn':True,'session_id':sid,'filesystem_verified':False,'render_verified':False}
    except BaseException as e:
        from trendflow.worker import error_detail
        report = {'passed':False,'error':error_detail(e)}
    finally:
        (p/'logs/events.json').write_text(json.dumps(events,ensure_ascii=False,indent=2),encoding='utf-8')
    (p/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
    asyncio.run(main())
