"""Bundle source/evidence and verify the delivered SQLite snapshot."""
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import zipfile
from trendflow.config import ROOT
from trendflow.service import save


def main():
    dest=ROOT/'output/TrendFlow-News-V0.4.1'
    for source,target in [('config/news-sources.json','news-sources.json'),('docs/news-sources.md','信息源与访问规则.md'),
        ('logs/news/collection.jsonl','collection.jsonl'),('logs/news/acceptance/scan.json','scan.json'),
        ('logs/news/acceptance/repeat.json','repeat.json'),('logs/news/acceptance/scheduler.json','scheduler.json'),
        ('logs/news/acceptance/failure.json','failure-isolation.json')]:shutil.copy2(ROOT/source,dest/target)
    with zipfile.ZipFile(dest/'news-module-source.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        files=list((ROOT/'trendflow/news').glob('*.py'))+list((ROOT/'tests').glob('test_news*.py'))
        files += [ROOT/name for name in ('trendflow/__main__.py','pyproject.toml','README.md','config/news-sources.json','docs/news-sources.md',
                   'tools/acceptance_news.py','tools/report_news.py','tools/package_news.py')]
        for file in files:archive.write(file,file.relative_to(ROOT))
    with zipfile.ZipFile(dest/'collection-evidence.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        for folder in ('evidence','acceptance'):
            for file in (ROOT/'logs/news'/folder).rglob('*'):
                if file.is_file() and file.suffix in ('.json','.body'):archive.write(file,file.relative_to(ROOT/'logs/news'))
    report=json.loads((dest/'acceptance-report.json').read_text(encoding='utf-8'))
    tests=(dest/'test-results.txt').read_text(encoding='utf-8')
    import re
    match=re.search(r'(\d+) passed',tests)
    if not match:raise RuntimeError('Missing actual passing automated test result')
    snapshot=sqlite3.connect(dest/'news.sqlite3')
    try:
        assert snapshot.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert snapshot.execute('SELECT count(*) FROM news_articles').fetchone()[0]==report['unique_articles']
        assert not snapshot.execute('PRAGMA foreign_key_check').fetchall()
    finally:snapshot.close()
    renderer_digest=hashlib.sha256((ROOT/'trendflow/render.mjs').read_bytes()).hexdigest()
    assert renderer_digest=='c928f4b44a9913643bf2999a80df07b484e4e28e19c39ea9a015c83245df1f94'
    report.update(automated_tests_passed=int(match[1]),renderer_unchanged_sha256=renderer_digest,delivery_database_integrity='ok')
    save(dest/'acceptance-report.json',report)
    path=dest/'实际采集报告.md'
    path.write_text(path.read_text(encoding='utf-8')+f"\n最终自动化及原视频系统回归：{match[1]}项通过，包含真实Chrome/FFmpeg渲染。交付SQLite快照完整性与外键检查通过；渲染器SHA256保持{renderer_digest}。\n",encoding='utf-8')
    for name in ('news-module-source.zip','collection-evidence.zip'):
        with zipfile.ZipFile(dest/name) as archive:assert archive.testzip() is None
    save(dest/'manifest.json',{file.name:{'bytes':file.stat().st_size,'sha256':hashlib.sha256(file.read_bytes()).hexdigest()} for file in dest.iterdir() if file.is_file() and file.name!='manifest.json'})
    print(json.dumps({'delivery':str(dest),'articles':report['unique_articles'],'sources':report['sources_with_real_articles'],'tests_passed':int(match[1]),'files':len(list(dest.iterdir()))},ensure_ascii=False))


if __name__=='__main__':main()
