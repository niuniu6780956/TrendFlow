import json
from pathlib import Path
from ..config import ROOT
from .library import AssetLibrary
from .engine import SkillAudioEngine,read

def add_parser(sub):
    parser=sub.add_parser('music',help='Local authorized music/sfx catalog and Skill audio engine')
    commands=parser.add_subparsers(dest='music_action',required=True)
    imp=commands.add_parser('import');imp.add_argument('file',type=Path);imp.add_argument('--metadata',type=Path,required=True);imp.add_argument('--evidence',type=Path,required=True)
    search=commands.add_parser('search');search.add_argument('--kind',choices=['music','sfx'],default='music');search.add_argument('--mood',action='append',default=[]);search.add_argument('--genre',action='append',default=[]);search.add_argument('--limit',type=int,default=10);search.add_argument('--include-originals',action='store_true');search.add_argument('--platform',default='local_preview')
    analyze=commands.add_parser('analyze');analyze.add_argument('asset_id')
    commands.add_parser('audition')
    commands.add_parser('history')
    commands.add_parser('candidates')
    openings=commands.add_parser('openings');openings.add_argument('--d1-asset');openings.add_argument('--d2-asset');openings.add_argument('--platform',choices=['local_preview','douyin','bilibili','xiaohongshu','youtube','tiktok'],default='local_preview')
    prefer=commands.add_parser('prefer');prefer.add_argument('mode',choices=['original','library','hybrid']);prefer.add_argument('--comparison',choices=['A','B','C'])

def main(args):
    if args.music_action=='openings':
        import asyncio
        from .openings import run_openings,BASE
        from ..service import save,now
        try:result=asyncio.run(run_openings(args.d1_asset,args.d2_asset,args.platform))
        except Exception as exc:
            BASE.mkdir(parents=True,exist_ok=True);save(BASE/'openings-error.json',{'observed_at':now(),'status':'failed','error_type':type(exc).__name__,'message':str(exc),'no_original_music_substitute':True});raise
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    if args.music_action=='audition':
        raise ValueError('V0.5.1 ABC were rejected. Use professional external assets and music openings; no automatic old-music substitution.')
    if args.music_action=='candidates':
        path=ROOT/'output/TrendFlow-Music-V0.5.2/professional-candidates.json'
        print(json.dumps(read(path) if path.exists() else {'status':'not_prepared'},ensure_ascii=False,indent=2));return
    if args.music_action=='prefer':
        from ..service import save
        config=read(ROOT/'config/music.json');config.update(default_mode=args.mode,audition_preference=args.comparison)
        if args.comparison in ('A','B'):config['original_engine']='tone' if args.comparison=='B' else 'native'
        save(ROOT/'config/music.json',config)
        print(json.dumps(config,ensure_ascii=False,indent=2));return
    library=AssetLibrary()
    try:
        if args.music_action=='import':result=library.import_asset(args.file,read(args.metadata),args.evidence)
        elif args.music_action=='history':result=library.history()
        elif args.music_action=='search':result=library.search(kind=args.kind,moods=args.mood,genres=args.genre,limit=args.limit,professional_only=args.kind=='music' and not args.include_originals,target_platform=args.platform if args.kind=='music' else None)
        else:
            import shutil
            asset=library.get(args.asset_id);p=ROOT/'logs/music-analysis'/asset['id'];(p/'audio').mkdir(parents=True,exist_ok=True);(p/'logs').mkdir(exist_ok=True)
            dest=p/'audio'/Path(asset['absolute_path']).name;shutil.copy2(asset['absolute_path'],dest)
            beats=SkillAudioEngine().beats(p,dest.relative_to(p));result=library.record_analysis(asset['id'],beats)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:library.close()
