import sqlite3
import pytest
from trendflow.agents.tools import default_tools
from trendflow.agents.base import ToolRequest
from agent_helpers import run


@pytest.mark.parametrize('memberships',[True,False])
def test_news_lookup_uses_real_membership_or_explicit_unclustered(tmp_path,memberships):
    data=tmp_path/'data';data.mkdir();db=sqlite3.connect(data/'news.sqlite3')
    db.executescript('CREATE TABLE news_articles(id TEXT,title TEXT,source_id TEXT,canonical_url TEXT,last_seen_at TEXT,body TEXT); CREATE TABLE news_events(id TEXT,representative_article_id TEXT);')
    db.execute('INSERT INTO news_articles VALUES(?,?,?,?,?,?)',('A1','Test topic','S1','https://example.invalid/test','2026-12-02','Actual local fixture body'))
    db.execute('INSERT INTO news_events VALUES(?,?)',('EV_REAL','OTHER_REPRESENTATIVE'))
    if memberships:
        db.execute('CREATE TABLE event_memberships(article_id TEXT,event_id TEXT)');db.execute('INSERT INTO event_memberships VALUES(?,?)',('A1','EV_REAL'))
    db.commit();db.close()
    result=run(default_tools(tmp_path,tmp_path/'job').execute(ToolRequest(name='news_lookup',arguments={'query':'Test'})))
    item=result['artifacts']['news'][0]
    assert item['event_id']==('EV_REAL' if memberships else 'unclustered:A1')
    assert item['source_id']=='S1'
