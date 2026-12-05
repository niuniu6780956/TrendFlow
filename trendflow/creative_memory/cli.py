"""Local-only creative application interface. No paid model endpoint exists here."""
import argparse
import json
from pathlib import Path
from .service import CreativeLibrary


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))


def add_parser(sub):
    p=sub.add_parser('creative',help='本地创作资产、用户反馈与可编辑审美记忆')
    p.add_argument('--root',help='独立库目录，默认data/creative')
    p.add_argument('--profile',default='local-user')
    commands=p.add_subparsers(dest='creative_action',required=True)
    init=commands.add_parser('init');init.add_argument('--preferences',default='examples/creative/preferences.json')
    imp=commands.add_parser('import');imp.add_argument('path');imp.add_argument('--metadata',required=True);imp.add_argument('--asset-id')
    ingest=commands.add_parser('ingest');ingest.add_argument('path');ingest.add_argument('--metadata',required=True)
    listing=commands.add_parser('list');listing.add_argument('--kind');listing.add_argument('--archived',action='store_true')
    show=commands.add_parser('show');show.add_argument('id');show.add_argument('--version',type=int)
    search=commands.add_parser('search');search.add_argument('query');search.add_argument('--kind');search.add_argument('--tag',action='append',default=[])
    search.add_argument('--rights',choices=['allowed','unknown','restricted','denied']);search.add_argument('--mode',choices=['keyword','semantic','hybrid'],default='hybrid')
    search.add_argument('--limit',type=int,default=5);search.add_argument('--gallery',action='store_true',help='非生产浏览，可显示候选或授权未知素材')
    update=commands.add_parser('update');update.add_argument('id');update.add_argument('--patch',required=True)
    for name in ('favorite','archive','analyze','remote-preview'):
        command=commands.add_parser(name);command.add_argument('id')
    rollback=commands.add_parser('rollback');rollback.add_argument('id');rollback.add_argument('version',type=int)
    dedup=commands.add_parser('deduplicate');dedup.add_argument('--apply',action='store_true',help='归档完全重复项，保留全部历史版本')
    rate=commands.add_parser('rate');rate.add_argument('id');rate.add_argument('score',type=float);rate.add_argument('--note',required=True)
    feedback=commands.add_parser('feedback');feedback.add_argument('json_file')
    text=commands.add_parser('feedback-text');text.add_argument('video_asset');text.add_argument('text');text.add_argument('--source',required=True)
    text.add_argument('--scope',choices=['current','project','global'],default='current');text.add_argument('--confirm-long-term',action='store_true');text.add_argument('--project',default='')
    text.add_argument('--project-root');text.add_argument('--start',type=float);text.add_argument('--end',type=float)
    experience=commands.add_parser('experience');experience.add_argument('feedback_id')
    deposit=commands.add_parser('deposit');deposit.add_argument('--registry',required=True);deposit.add_argument('--production',required=True)
    deposit.add_argument('--artifact',action='append',required=True);deposit.add_argument('--chapter',default='')
    context=commands.add_parser('context');context.add_argument('role');context.add_argument('query');context.add_argument('--project',default='');context.add_argument('--chapter',default='')
    context.add_argument('--scope',default='*');context.add_argument('--mode',choices=['keyword','semantic','hybrid'],default='keyword')
    reuse=commands.add_parser('reuse');reuse.add_argument('id');reuse.add_argument('destination');reuse.add_argument('--preview',action='store_true');reuse.add_argument('--project',default='');reuse.add_argument('--chapter',default='')
    prefs=commands.add_parser('preferences');pref=prefs.add_subparsers(dest='preference_action',required=True)
    pref.add_parser('list')
    add=pref.add_parser('add');add.add_argument('json_file')
    edit=pref.add_parser('edit');edit.add_argument('id');edit.add_argument('json_file')
    for name in ('disable','delete','purge'):
        c=pref.add_parser(name);c.add_argument('id')
    confirm=pref.add_parser('confirm');confirm.add_argument('id');confirm.add_argument('--source',required=True)
    back=pref.add_parser('rollback');back.add_argument('id');back.add_argument('version',type=int)


def main(args):
    library=CreativeLibrary(args.root,profile_id=args.profile);action=args.creative_action
    try:
        if action=='init':out={'initialized':len(library.profile.seed(read(args.preferences))),'profile':library.profile.id}
        elif action=='import':out=library.import_file(args.path,read(args.metadata),asset_id=args.asset_id)
        elif action=='ingest':out=library.ingest(args.path,read(args.metadata))
        elif action=='list':out=[a for a in library.store.assets() if (not args.kind or a['metadata']['kind']==args.kind) and (args.archived or a['metadata']['lifecycle']!='archived')]
        elif action=='show':out=library.describe(args.id,args.version)
        elif action=='search':out=library.search(args.query,kind=args.kind,tags=args.tag,rights=args.rights,mode=args.mode,limit=args.limit,production=not args.gallery)
        elif action=='update':out=library.update(args.id,read(args.patch))
        elif action=='favorite':out=library.update(args.id,{'favorite':True})
        elif action=='archive':out=library.update(args.id,{'lifecycle':'archived'})
        elif action=='rollback':out=library.rollback(args.id,args.version)
        elif action=='deduplicate':out=library.deduplicate(apply=args.apply)
        elif action=='analyze':out=library.analyze(args.id)
        elif action=='remote-preview':
            from ..agents import AgentRegistry
            from ..agents.runtime import AgentRuntime
            a,_=library.file(args.id);r=AgentRegistry();state=AgentRuntime(r).availability(r.get('audiovisual_reviewer'))
            out={'asset_id':a['id'],'version':a['version'],'sha256':a['sha256'],'availability':state,
                'max_calls':1,'output_tokens':512,'cost':'unknown','authorization':'new independent authorization required','executed_calls':0,
                'status':'temporarily_unavailable' if state.get('status')=='unavailable' else 'preview_only'}
        elif action=='rate':library.rate(args.id,args.score,note=args.note);out={'recorded':'explicit user rating'}
        elif action=='feedback':out=library.feedback(read(args.json_file))
        elif action=='feedback-text':
            from .feedback_text import submit_text
            coordinates=[];intervals=[]
            if any(x is not None for x in (args.start,args.end)):
                if args.start is None or args.end is None:raise ValueError('Feedback needs both start and end')
                intervals=[{'start':args.start,'end':args.end,'text':args.text}]
                if args.project_root:
                    from ..studio.review_mapping import locate
                    asset,_=library.file(args.video_asset)
                    coordinates=locate(args.project_root,asset['sha256'],args.start,args.end)
            elif args.project_root:raise ValueError('Chapter mapping needs an actual interval')
            out=submit_text(library,args.video_asset,args.text,source=args.source,scope=args.scope,confirmed=args.confirm_long_term,project_id=args.project,intervals=intervals,coordinates=coordinates)
        elif action=='experience':out=library.feedback_experience(args.feedback_id)
        elif action=='deposit':
            from ..collaboration import CollaborationStore
            if not (Path(args.registry)/'collaboration.sqlite3').is_file():raise ValueError('Existing production registry required')
            store=CollaborationStore(args.registry)
            try:out=library.deposit_artifacts(store,args.production,args.artifact,chapter_id=args.chapter)
            finally:store.close()
        elif action=='context':out=library.role_context(args.role,args.query,scope=args.scope,project_id=args.project,chapter_id=args.chapter,mode=args.mode)
        elif action=='reuse':out=library.materialize(args.id,args.destination,production=not args.preview,project=args.project,chapter=args.chapter)
        elif action=='preferences':
            p=library.profile;op=args.preference_action
            if op=='list':out=p.list()
            elif op=='add':out=p.add(read(args.json_file))
            elif op=='edit':out=p.edit(args.id,read(args.json_file))
            elif op=='confirm':out=p.confirm(args.id,source=args.source)
            elif op=='rollback':out=p.rollback(args.id,args.version)
            else:out=getattr(p,op)(args.id)
        print(json.dumps(out,ensure_ascii=False,indent=2))
    finally:library.close()
