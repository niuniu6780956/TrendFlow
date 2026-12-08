"""Bounded Web delegation; every actual unit still receives its own one-use permit."""
import json
import sqlite3
import os
from pathlib import Path
from uuid import uuid4
from ..collaboration.store import digest,now
from ..collaboration.artifacts import file_hash
from .security import bounded_path


ROLES=('researcher','hook_director','head_writer','storyboard_director','content_reviewer',
       'animation_engineer','composition_engineer','qa_engineer','audiovisual_reviewer')


def memory_snapshot(creative):
    p=Path(creative)/'creative.sqlite3'
    if not p.is_file():return {'assets':[],'preferences':[]}
    con=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
    try:
        assets=[]
        for raw, in con.execute('SELECT v.body FROM creative_assets a JOIN creative_versions v ON v.asset_id=a.id AND v.version=a.current_version'):
            a=json.loads(raw)
            if a['metadata']['rights']=='allowed' and a['metadata']['lifecycle']=='active':
                if file_hash(bounded_path(a['local_path'],[Path(creative)]))!=a['sha256']:raise ValueError('Active asset content changed')
                assets.append([a['id'],a['version'],a['sha256'],a['metadata']])
        prefs=[json.loads(r[0]) for r in con.execute('SELECT v.body FROM creative_memories m JOIN creative_memory_versions v ON m.id=v.memory_id AND m.current_version=v.version')]
        intelligence=[]
        if con.execute("SELECT name FROM sqlite_master WHERE name='intelligence_records'").fetchone():
            intelligence=[(r[0],r[1],__import__('hashlib').sha256(r[2].encode()).hexdigest()) for r in con.execute("SELECT id,version,body FROM intelligence_records r WHERE kind IN ('reference','technique') AND version=(SELECT MAX(version) FROM intelligence_records WHERE id=r.id) ORDER BY id")]
        return {'assets':sorted(assets,key=lambda a:a[0]),'preferences':sorted(prefs,key=lambda p:p['id']),'intelligence':intelligence}
    finally:con.close()


def preview(config,root,creative,options,roles,temporary=None):
    from ..agents import AgentRegistry
    from ..agents.runtime import AgentRuntime
    from ..collaboration.scheduler import Scheduler
    from .resources import inspect
    registry=AgentRegistry();runtime=AgentRuntime(registry);scheduler=Scheduler(None,runtime)
    routes={};issues=[];inputs=[]
    if config.production_mode=='manual_segments':issues.append('分段人工审核当前需逐章正式导入输入；不能通过原自动收费整图入口绕过人工冻结与合成门禁')
    selected=ROLES
    prepared=None
    if config.prepared_content_manifest:
        from ..studio.prepared import load,SKIPPED_ROLES
        prepared=load(config.prepared_content_manifest,registry,root=root)
        selected=tuple(r for r in ROLES if r not in SKIPPED_ROLES)
        if not prepared['confirmed']:issues.append('外部研究资料与双稿尚未由用户确认；不发起任何收费请求')
        inputs.append({'kind':'prepared_manifest','path':str(Path(config.prepared_content_manifest).resolve()),'sha256':file_hash(config.prepared_content_manifest)})
        for name,ref in prepared['refs'].items():inputs.append({'kind':'prepared_'+name,'path':ref.path,'sha256':ref.sha256})
        if prepared['confirmation_file']:inputs.append({'kind':'prepared_confirmation','path':str(prepared['confirmation_file']),'sha256':file_hash(prepared['confirmation_file'])})
    if config.team=='full':
        issues.extend(r['id']+' 完整团队必要渠道不可用' for r in roles if r['availability'].get('status') in ('unavailable','disabled','unconfigured','capability_missing'))
    for rid in selected:
        try:routes[rid]=scheduler.binding({'role_id':rid})
        except ValueError:issues.append(rid+' 缺少模型配置');routes[rid]={'status':'unconfigured'}
        status=next((r['availability'].get('status') for r in roles if r['id']==rid),'unconfigured')
        if status in ('unavailable','disabled','unconfigured','capability_missing'):issues.append(rid+' '+status+'，不探测或自动切换')
    for name in [config.evidence_file,*config.references]:
        if name:
            if str(name).startswith(('http://','https://')):
                issues.append('参考链接仅记录来源，网页本轮不擅自抓取或上传；请导入经核对的本地资料');continue
            p=bounded_path(name,[Path(root)/'reports',Path(root)/'output',Path(root)/'data/studio',Path(root)/'examples'])
            inputs.append({'kind':'evidence' if name==config.evidence_file else 'reference','path':str(p),'sha256':file_hash(p)})
            if name==config.evidence_file:
                try:
                    import jsonschema
                    from ..gateway.security import nonsecret
                    evidence=json.loads(p.read_text(encoding='utf8'));nonsecret(evidence)
                    jsonschema.validate(evidence,registry.get('researcher').input_schema['properties']['evidence'])
                except (ValueError,jsonschema.ValidationError):issues.append('研究证据不符合原研究员输入Schema；请补齐真实来源而非伪造报告')
    if config.duration>config.chapter_seconds:issues.append('主题驱动多章节尚缺逐章正式创作输入；请导入已有合法章节，不伪造完成能力')
    if not config.evidence_file:issues.append('缺少可核对的研究证据文件；先导入来源，避免未确认的网络研究')
    if config.entry_stage!='topic' or config.import_manifest:issues.append('已有导入工程请使用本地任务入口')
    resources=inspect(config,Path(root)/'data/studio',temporary);issues+=resources['issues']
    snapshot={'config':config.model_dump(),'inputs':inputs,'routes':routes,
        'memory':memory_snapshot(creative) if options.get('use_memory') else None,
        'options':options,'temporary':resources['temporary'],
        'tts_settings_hash':file_hash(Path(root)/'minimax-settings.json') if (Path(root)/'minimax-settings.json').is_file() else None}
    snapshot['codex_configuration']=file_hash(Path(root)/'config/production.json') if (Path(root)/'config/production.json').is_file() else None
    modules=('studio/app.py','studio/host.py','studio/executor.py','workbench/authorization.py','studio/prepared.py')
    if options.get('use_memory'):modules+=('creative_memory/service.py','creative_intelligence/service.py','creative_intelligence/strategy.py')
    snapshot['implementation']={name:file_hash(Path(root)/'trendflow'/name) for name in modules if (Path(root)/'trendflow'/name).is_file()}
    configured_codex=json.loads((Path(root)/'config/production.json').read_text(encoding='utf8')).get('model') if (Path(root)/'config/production.json').is_file() else None
    tts_path=Path(root)/'minimax-settings.json';tts=json.loads(tts_path.read_text(encoding='utf8')) if tts_path.is_file() else {}
    voice=config.voice_id or os.getenv('MINIMAX_VOICE_ID') or tts.get('voice_id')
    snapshot['tts_route']={'model':os.getenv('MINIMAX_MODEL') or tts.get('model') or 'speech-2.8-hd','region':os.getenv('MINIMAX_REGION') or tts.get('region') or 'cn','voice_id_sha256':__import__('hashlib').sha256((voice or '').encode()).hexdigest()}
    caps=config.budgets.model_dump();groups={k:caps[k] for k in ('content','preproduction','technical','review','revision')}
    return {'signature':digest(snapshot),'snapshot':snapshot,'roles':[{**r,'model':configured_codex if r.get('family')=='Codex' else r.get('model')} for r in roles if r['id'] in selected],
        'prepared_content':({'signature':prepared['signature'],'confirmed':prepared['confirmed'],'origin':prepared['origin'],'script':prepared['values']['script'],'narration':prepared['values']['narration'],'facts':prepared['values']['facts'],'evidence':prepared['values']['evidence'],'skipped_roles':prepared['skipped_roles'],'initial_units':6,'planned_max_units':6+min(config.budgets.revision,2*config.max_revisions)} if prepared else None),
        'groups':groups,'max_agent_calls':sum(groups.values()),'output_tokens_per_call':caps['output_tokens'],
        'tts_calls':caps['tts'],'tts_characters':'须冻结实际稿后核对字符数并生成单次子许可',
        'media_scope':'仅本项目最终视频及修订版，上传前登记实际SHA256；私人参考不在委托范围',
        'max_revisions':config.max_revisions,'cost':'unknown','resources':resources,'blocked':issues,
        'executable':not issues,'future_inputs':'待上游正式产物生成；没有预造哈希','host_inputs':'用户要求和原宿主设计，不冒充缺席岗位交付'}


def install(db):
    db.execute('CREATE TABLE IF NOT EXISTS production_authorizations(id TEXT PRIMARY KEY,project TEXT,body TEXT)')


def confirm(db,pid,plan,scope,*,key):
    install(db)
    if set(scope)-{'roles','tts','media','max_calls','output_tokens','tts_characters'}:raise ValueError('Unknown authorization scope')
    if not key or len(key)<12:raise ValueError('Persistent authorization key required')
    aid=digest([pid,key])[:32]
    row=db.execute('SELECT body FROM production_authorizations WHERE id=?',(aid,)).fetchone()
    requested={'plan':plan['signature'],'scope':scope}
    if row:
        prior=json.loads(row[0])
        if prior['request']!=requested:raise ValueError('Authorization idempotency scope changed')
        return prior
    for flag in ('tts','media'):
        if flag in scope and type(scope[flag]) is not bool:raise ValueError('Authorization flag must be boolean')
    selected=scope.get('roles',[])
    if not isinstance(selected,list) or not all(isinstance(r,str) for r in selected):raise ValueError('Explicit role list required')
    if len(set(selected))!=len(selected) or set(selected)-set(plan['snapshot']['routes']):raise ValueError('Role outside actual plan')
    calls=scope.get('max_calls',0);tokens=scope.get('output_tokens',0)
    if type(calls) is not int or not 0<=calls<=plan['max_agent_calls'] or type(tokens) is not int or not 0<=tokens<=plan['output_tokens_per_call']:raise ValueError('Budget outside plan')
    if selected and (not calls or not tokens):raise ValueError('Model authorization requires positive bounded budget')
    if scope.get('tts') and (type(scope.get('tts_characters')) is not int or not 1<=scope['tts_characters']<=20000):raise ValueError('Explicit TTS character budget required')
    value={'id':aid,'project':pid,'request':requested,'snapshot':plan['snapshot'],'groups':plan['groups'],'scope':scope,
           'status':'active','units':{},'created_at':now(),'cost':'unknown','delegation':'有界委托；实际输入生成后登记独立子许可，失败/未知不重放'}
    db.execute('INSERT INTO production_authorizations VALUES(?,?,?)',(aid,pid,json.dumps(value,ensure_ascii=False)))
    return value


class Authorizer:
    def __init__(self,db_path,aid,pid):self.db_path=Path(db_path);self.aid=aid;self.pid=pid
    def record(self,db):
        row=db.execute('SELECT project,body FROM production_authorizations WHERE id=?',(self.aid,)).fetchone()
        if not row or row[0]!=self.pid:raise ValueError('Wrong production authorization')
        value=json.loads(row[1])
        if value['status']!='active':raise ValueError('Inactive authorization')
        return value
    def options(self):
        from .jobs import connect
        db=connect(self.db_path)
        try:return self.record(db)['snapshot'].get('options',{})
        finally:db.close()
    def verify(self,config):
        from ..agents import AgentRegistry
        from ..agents.runtime import AgentRuntime
        from ..collaboration.scheduler import Scheduler
        from .jobs import connect
        db=connect(self.db_path)
        try:value=self.record(db)
        finally:db.close()
        snap=value['snapshot']
        if config.model_dump()!=snap['config']:raise ValueError('Configuration outside authorization')
        scheduler=Scheduler(None,AgentRuntime(AgentRegistry()))
        for role,binding in snap['routes'].items():
            if scheduler.binding({'role_id':role})!=binding:raise ValueError('Route changed after confirmation')
        for entry in snap['inputs']:
            if file_hash(entry['path'])!=entry['sha256']:raise ValueError('Confirmed source changed')
        code=__import__('trendflow.config',fromlist=['ROOT']).ROOT/'config/production.json'
        if (file_hash(code) if code.is_file() else None)!=snap.get('codex_configuration'):raise ValueError('Codex configuration changed')
        root=__import__('trendflow.config',fromlist=['ROOT']).ROOT
        if any(file_hash(root/'trendflow'/name)!=h for name,h in snap.get('implementation',{}).items()):raise ValueError('Production implementation changed; refresh authorization')
    def consume(self,app,key,group,preview):
        from .jobs import connect
        db=connect(self.db_path)
        try:
            db.execute('BEGIN IMMEDIATE');value=self.record(db);scope=value['scope'];snapshot=value['snapshot']
            if app.config.model_dump()!=snapshot['config']:raise ValueError('Authorized configuration changed')
            for source in snapshot['inputs']:
                if file_hash(source['path'])!=source['sha256']:raise ValueError('Authorized root input changed')
            if snapshot['memory'] is not None and memory_snapshot(Path(app.creative_memory.store.root))!=snapshot['memory']:raise ValueError('Authorized active assets or preferences changed')
            if key in value['units']:raise ValueError('Consumed or uncertain unit; never replay')
            if group=='tts':
                if not scope.get('tts') or any(u['group']=='tts' for u in value['units'].values()):raise ValueError('One-use TTS not authorized')
                if len(app.load(app.body()['studio']['inputs']['narration']))>scope['tts_characters']:raise ValueError('Frozen narration exceeds authorized character budget')
                if preview['model']!='speech-2.8-hd':raise ValueError('TTS model changed')
                if preview.get('voice_id_sha256')!=snapshot['tts_route']['voice_id_sha256'] or preview.get('region')!=snapshot['tts_route']['region']:raise ValueError('Actual TTS voice or region changed')
                settings=__import__('trendflow.config',fromlist=['ROOT']).ROOT/'minimax-settings.json'
                if (file_hash(settings) if settings.is_file() else None)!=snapshot['tts_settings_hash']:raise ValueError('TTS settings changed')
            else:
                spec=app.store.task(app.pid,key)['spec'];rid=spec['role_id']
                if rid not in scope.get('roles',[]) or preview['model']!=snapshot['routes'][rid]:raise ValueError('Model/provider/protocol or role outside authorization')
                # Rebuild the original input signature, including actual parent artifact closure.
                if preview.get('inputs_signature')!=app.scheduler.inputs_signature(app.pid,key)[0]:raise ValueError('Actual task input changed')
                if preview['output_budget']>scope['output_tokens']:raise ValueError('Task output budget exceeds authorization')
                if sum(u['group']!='tts' for u in value['units'].values())>=scope['max_calls']:raise ValueError('Logical call budget exhausted')
                if sum(u['group']==group for u in value['units'].values())>=value['groups'].get(group,0):raise ValueError('Group budget exhausted')
                if preview.get('media_ids'):
                    if not scope.get('media'):raise ValueError('Full-video upload not authorized')
                    for aid in preview['media_ids']:
                        a,_=app.artifacts.verify(app.pid,aid)
                        if a['artifact_type']!='video' or a['creator_role']!='host_render':raise ValueError('Only actual final project video in upload scope')
            value['units'][key]={'group':group,'preview':preview,'signature':digest(preview),'at':now(),'status':'reserved_unknown_until_engine_receipt','max_calls':1}
            # Commit first, fail closed if the engine reservation subsequently fails.
            db.execute('UPDATE production_authorizations SET body=? WHERE id=?',(json.dumps(value,ensure_ascii=False),self.aid));db.commit()
        finally:db.close()
