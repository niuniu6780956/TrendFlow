"""Import user-supplied Mixkit files with actual public license/source evidence."""
import json,hashlib,subprocess
from pathlib import Path
from bs4 import BeautifulSoup
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.library import AssetLibrary
from trendflow.music.engine import sha,read

BASE=ROOT/'output/TrendFlow-Music-V0.5.2'

def main():
    source=BASE/'source-review';proofs=BASE/'license-evidence';proofs.mkdir(exist_ok=True)
    license_path=source/'mixkit-license.html';terms=source/'mixkit-terms.html'
    if not license_path.exists() or read(source/'mixkit-license.json')['status']!=200:raise ValueError('Actual publisher license snapshot unavailable')
    pairs=[('D1','mixkit-deep-urban-623.mp3','Deep Urban','Eugenio Mininni','623','catalog-technology_electronic','https://mixkit.co/free-stock-music/tag/technology/',['technology','electronic'],['driving','curious']),
        ('D2','mixkit-fright-night-871.mp3','Fright Night','Michael Ramir C.','871','catalog-cinematic_suspense','https://mixkit.co/free-stock-music/mood/mysterious/',['cinematic','suspense'],['mysterious','dramatic'])]
    library=AssetLibrary();results=[]
    try:
        for variant,filename,title,author,item_id,page_name,url,genres,moods in pairs:
            file=Path('C:/Users/华为/Downloads')/filename
            if not file.is_file():raise FileNotFoundError(file)
            page=source/(page_name+'.html');soup=BeautifulSoup(page.read_text(encoding='utf-8'),'html.parser');card=None
            for heading in soup.select('h2.item-grid-card__title'):
                parent=heading.parent;button=parent.select_one('button[data-algolia-analytics-item-id]')
                if heading.get_text(' ',strip=True)==title and button and button.get('data-algolia-analytics-item-id')==item_id:card=parent;break
            if card is None or author not in card.get_text(' ',strip=True):raise ValueError('User file name/item ID does not match actual publisher title/author card')
            probe=subprocess.run([str(ROOT/'.tools/music-runtime/bin/ffprobe.exe'),'-v','error','-show_format','-show_streams','-of','json',str(file)],capture_output=True,check=True)
            info=json.loads(probe.stdout);length=float(info['format']['duration']);listed=card.select_one('[data-test-id=duration]').get_text(' ',strip=True);minutes,seconds=map(int,listed.split(':'))
            if abs(length-(minutes*60+seconds))>3:raise ValueError('Downloaded duration disagrees with publisher listing; verify identity before use')
            proof={'evidence_type':'Public publisher license snapshot + matching item listing + actual user-supplied manually downloaded file; not a personalized certificate',
                'observed_at':now(),'user_supplied_directory':'C:/Users/华为/Downloads','manual_acquisition_basis':'User answered the manual-download request with the local Downloads path; these exact two matching files are present',
                'title':title,'author':author,'publisher':'Mixkit','publisher_item_id':item_id,'source_url':url,'local_filename':filename,'sha256':sha(file),'duration_seconds':length,
                'license_url':'https://mixkit.co/license/modal/musicFree/','license_snapshot_sha256':sha(license_path),'terms_url':'https://mixkit.co/terms/','terms_sha256':sha(terms),
                'item_listing_sha256':sha(page),'license_observed_status':read(source/'mixkit-license.json'),'commercial_use':'Publisher Stock Music Free License allows commercial/noncommercial web and social-media video uses',
                'target_platforms':['douyin','bilibili','xiaohongshu'],'platform_basis':'These are online social-video platforms within generic license scope; not an individual platform clearance/Content-ID guarantee',
                'restrictions':['No standalone source music redistribution','No music-only remix/release, own-rights claim or Content ID registration','No TV/radio/games/CD/DVD uses under this license'],
                'subjective_audio_quality':'Not yet approved by user; publisher/author identity verified against real listing, not a manufactured listen verdict'}
            bundle=proofs/variant;bundle.mkdir(exist_ok=True)
            for origin in (license_path,terms,page):
                import shutil
                shutil.copy2(origin,bundle/origin.name)
            proof_file=bundle/'provenance.json';save(proof_file,proof);save(bundle/'audio-probe.json',info)
            asset=library.import_asset(file,{'name':title,'author':author,'kind':'music','origin':'external','publisher':'Mixkit','production_class':'professional_external',
                'source_url':url,'license_name':'Mixkit Stock Music Free License','license_url':'https://mixkit.co/license/modal/musicFree/',
                'commercial_conditions':'Commercial/noncommercial online/social video allowed; no standalone music redistribution/remix/Content ID or TV/radio/games/CD/DVD. Original music remains third-party property.',
                'commercial_use_allowed':True,'adaptation_allowed':True,'attribution_required':False,'attribution':f'{title} — {author} / Mixkit',
                'rights_evidence':'Actual publisher license and exact item-name/author/ID listing captured on import; user-supplied matching downloaded file SHA256 and duration',
                'approved_platforms':['online_social_video'],'platform_conditions':'Generic web/social-video license scope covers intended Douyin/Bilibili/Xiaohongshu personal video posts; no claim of platform-specific clearance',
                'vocal_status':'unknown','duration_seconds':length,'genres':genres,'moods':moods},proof_file)
            results.append({'variant':variant,'asset_id':asset['id'],'title':title,'author':author,'professional_eligible':asset['professional_eligible'],'sha256':asset['sha256'],'license_proof':str(proof_file)})
        save(BASE/'imported-professional-assets.json',results)
        catalog=BASE/'professional-candidates.json'
        if catalog.exists():
            candidates=read(catalog);candidates['professional_audio_imported']=len(library.search(professional_only=True,limit=100));candidates['import_updated_at']=now()
            for candidate in candidates['candidates']:
                matching=next((row for row in results if row['title']==candidate['name'] and row['author']==candidate['author']),None)
                if matching:candidate.update(audio_imported=True,asset_id=matching['asset_id'],sha256=matching['sha256'],license_evidence_obtained=True,license_receipt_kind='Actual public license snapshot + matching publisher item + user-provided file; no personalized certificate',status='real_audio_imported_pending_audition')
            save(catalog,candidates)
        print(json.dumps(results,ensure_ascii=False))
    finally:library.close()
if __name__=='__main__':main()
