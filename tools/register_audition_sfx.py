"""Register actual generated cue stem as reusable commissioned local SFX."""
from trendflow.config import ROOT
from trendflow.service import save
from trendflow.music.engine import read,sha
from trendflow.music.library import AssetLibrary

def main():
    base=ROOT/'output/TrendFlow-Music-V0.5.1';proof=base/'sfx-provenance.json'
    save(proof,{'origin':'Actual Motion Showreel native synthesized4 narrative cues for commissioned AutoFA comparison','score':read(base/'composition-plan.json')['C_sfx'],
        'score_sha256':sha(base/'C/sfx.mjs'),'audio_sha256':sha(base/'C/audio/sfx.wav'),'third_party_samples':False,'authorization':'User commissioned programmatic sound effects for this same video project'})
    library=AssetLibrary()
    try:
        result=library.import_asset(base/'C/audio/sfx.wav',{'name':'AutoFA four sparse narrative cue stem','author':'Codex for this user project via Motion Showreel native synth','kind':'sfx','origin':'commissioned_original',
            'license_name':'Original commissioned project SFX, no third-party samples','commercial_conditions':'Reusable/adaptable within this user project; no third-party sample restriction identified; no exclusivity claim',
            'commercial_use_allowed':True,'adaptation_allowed':True,'attribution_required':False,'rights_evidence':'Actual score data, generated source and audio hashes in attached record','genres':['programmatic','knowledge-explainer'],'moods':['restrained','curious'],
            'analysis_basis':'Authored4 cue positions; not a periodic beat or measured music climax'},proof)
        print(result['id'])
    finally:library.close()
if __name__=='__main__':main()
