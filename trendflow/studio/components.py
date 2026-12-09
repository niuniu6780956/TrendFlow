"""Candidate component catalog and deterministic scene source generation."""
import json
import shutil
from pathlib import Path
from ..config import ROOT
from ..collaboration.store import digest
from ..collaboration.artifacts import file_hash

COMPONENTS=('dynamic_title','chapter_open','text_reveal','number_roll','image_motion','timeline','chart','flowchart','comparison','code_demo','transition','background','subtitle_safe')


def catalog():
    return {'version':1,'source_sha256':file_hash(ROOT/'trendflow/studio/components/renderers.js'),'status':'candidate',
        'origin':'D.4 repository development; no production Agent call',
        'components':[{'id':name,'status':'candidate','parameters':['text','colors','font','size','caption_size','position','duration','easing','entry','exit','asset_refs','scenario'],
            'safety':'time-only Canvas/DOM; no remote assets or evaluation'} for name in COMPONENTS]}


def generate(workspace,config,chapters,brief,*,fixture,approved=False):
    root=Path(workspace);(root/'src').mkdir(parents=True,exist_ok=True)
    for ch in chapters:
        for scene in ch['scenes']:
            if scene['component'] not in COMPONENTS:raise ValueError('Unknown component')
            if not 0<=scene['start']<scene['end']<=ch['duration']:raise ValueError('Invalid component time interval')
    if not fixture and not approved:raise ValueError('Candidate components require explicit user approval before formal production; use fixture preview only')
    shutil.copyfile(ROOT/'trendflow/studio/components/renderers.js',root/'src/components.js')
    value={'width':config.width,'height':config.height,'fps':config.fps,'duration':sum(ch['duration'] for ch in chapters),'brief':brief.model_dump(),'chapters':chapters,'fixture':fixture}
    (root/'src/data.js').write_text('export default '+json.dumps(value,ensure_ascii=False)+';\n',encoding='utf8')
    (root/'src/index.html').write_text('''<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:Noto;src:url('/assets/NotoSansSC.ttf')}*{box-sizing:border-box}html,body{margin:0;background:#0b1721;overflow:hidden}canvas{display:block;width:100vw;height:100vh}#caption{position:fixed;left:6%;right:6%;bottom:5%;font-family:Noto,sans-serif;text-align:center;font-size:46px;line-height:1.4;color:#fff;text-shadow:0 2px 10px #000;background:#09141be8;padding:8px 20px;border-radius:14px;display:none}
</style><canvas id="scene"></canvas><div id="caption" data-role="caption"></div><script type="module">
import data from './data.js';import {renderProject,prepare} from './components.js';
const canvas=document.querySelector('canvas');canvas.width=data.width;canvas.height=data.height;
document.querySelector('#caption').style.fontSize=(data.brief.caption_size*data.height/1080)+'px';
window.DUR=data.duration;window.render=t=>renderProject(canvas,document.querySelector('#caption'),data,t);
await prepare(data);await document.fonts.load('100px Noto');await document.fonts.ready;window.render(0);window.READY=true;
</script>''',encoding='utf8')
    return {'source_sha256':file_hash(root/'src/components.js'),'data_sha256':file_hash(root/'src/data.js'),'fixture':fixture,'formal_agent_source':False}
