"""Anonymous primary references through the existing public-network policy."""
from urllib.parse import urlsplit,urldefrag
from bs4 import BeautifulSoup
from ..news.network import PublicHTTP
from ..news.storage import SQLiteNewsRepository
from ..news.models import SourceConfig
from ..collaboration.store import now
from ..gateway.config import atomic_json


async def collect(app):
    import httpx
    from urllib.request import getproxies
    urls=list(app.config.references)
    repo=SQLiteNewsRepository(app.root/'research.sqlite3')
    # Windows bypass lists can contain an unbracketed ::1 that httpx rejects.
    # Use the existing host HTTPS proxy explicitly, not a global env mutation.
    client=httpx.AsyncClient(timeout=25,follow_redirects=False,trust_env=False,proxy=getproxies().get('https'))
    http=PublicHTTP(repo,app.root/'retrieval',client=client)
    try:
        if not urls:
            # Existing curated local news index is the discovery source; no
            # fabricated search results and no paid search service is introduced.
            from ..agents.tools import default_tools
            result=default_tools(app.registry.root,app.root).bindings['controlled_search'][1](app.config.topic,3)
            urls=[e['url'] for e in result['artifacts']['evidence']]
        rows=[]
        for index,url in enumerate(urls[:8]):
            base,fragment=urldefrag(url)
            source=SourceConfig(id=f'reference_{index}',name='User-selected primary reference',kind='official_blog',url=base,
                documentation_url=base,access_note='Anonymous read only, robots and public DNS policy retained')
            response=await http.get(base,source)
            if response.status_code!=200:raise ValueError('Reference was not HTTP200')
            soup=BeautifulSoup(response.text,'html.parser')
            if fragment:
                anchor=soup.find(id=fragment)
                if anchor is None:raise ValueError('Selected source fragment missing')
                section=anchor.find_parent('dl') or anchor.find_parent('section') or anchor
                body=section.get_text(' ',strip=True)
            else:
                section=soup.find('main') or soup.find('article') or soup
                body=section.get_text(' ',strip=True)[:14000]
            if not body.strip():raise ValueError('Empty source body')
            rows.append({'id':f'E{index+1}','url':url,'body':body,'retrieved_at':now()})
        if not rows:raise ValueError('No traceable sources; provide public reference URLs or evidence_file')
        atomic_json(app.root/'sources.local.json',rows)
        return rows
    finally:
        await http.close();await client.aclose();repo.close()
