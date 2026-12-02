"""Layout Guardian: measured transformed geometry, relation checks and limits."""
import hashlib,json,math,subprocess
from pathlib import Path
from .config import ROOT
from .service import save
from .render_bridge import host_runtime
from .resource_gate import HeavyWorkGate
from .mcp_client import clean_env

ROLES={'headline','body-text','chart','critical-graphic','annotation','subtitle','source-label','decorative'}
TEXT={'headline','body-text','annotation','subtitle','source-label'}
MIN_FONT={'headline':48,'body-text':36,'annotation':30,'subtitle':40,'source-label':28}


def area(poly):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1])))/2 if len(poly)>2 else 0


def intersect(subject,clip):
    """Convex polygon clipping avoids AABB-only false overlap after rotation."""
    output=list(subject)
    signed=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(clip,clip[1:]+clip[:1]));sign=1 if signed>=0 else -1
    cross=lambda a,b,p:sign*((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))
    for a,b in zip(clip,clip[1:]+clip[:1]):
        points=output;output=[]
        if not points:break
        prev=points[-1];pv=cross(a,b,prev)
        for point in points:
            cv=cross(a,b,point)
            if (cv>=-1e-6)!=(pv>=-1e-6):
                ratio=pv/(pv-cv);output.append([prev[0]+ratio*(point[0]-prev[0]),prev[1]+ratio*(point[1]-prev[1])])
            if cv>=-1e-6:output.append(point)
            prev,pv=point,cv
    return output


def polygon(region):
    quad=region.get('quad')
    if quad and len(quad)>=3 and all(len(p)==2 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in p) for p in quad):return quad
    b=region['bounds'];return [[b['left'],b['top']],[b['right'],b['top']],[b['right'],b['bottom']],[b['left'],b['bottom']]]


def analyze_layout(samples,*,width=1920,height=1080,fps=30,duration=None):
    occurrences={};approved=[];visible_text={};crops={};coverage={'sampled_frames':len(samples),'canvas_metadata_frames':0}
    def issue(code,severity,t,ids,observation,repair):
        key=(code,tuple(sorted(ids)));row=occurrences.setdefault(key,{'code':code,'severity':severity,'start':t,'end':t,'elements':ids,'observation':observation,'repair':repair,'sample_count':0,'observed_times':[]});row['end']=t;row['sample_count']+=1;row['observed_times'].append(t)
    for frame in samples:
        t=frame['time'];items=[]
        if not isinstance(t,(int,float)) or not math.isfinite(t):raise ValueError('Layout sample requires finite actual time')
        for region in frame.get('regions',[]):
            b=region.get('bounds',{})
            valid=isinstance(region.get('id'),str) and isinstance(region.get('role'),str) and all(isinstance(b.get(k),(int,float)) and math.isfinite(b[k]) for k in ('left','top','right','bottom'))
            valid=valid and b['right']>b['left'] and b['bottom']>b['top']
            if valid and 'quad' in region:valid=len(region['quad'])>=3 and all(len(q)==2 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in q) for q in region['quad'])
            if not valid:issue('invalid_geometry','major',t,[str(region.get('id','unnamed'))],'Missing or nonfinite visible geometry','Provide actual finite transformed viewport bounds');continue
            items.append(region)
        if frame.get('uncovered_surfaces'):issue('missing_surface_metadata','major',t,frame['uncovered_surfaces'],'Visible Canvas/WebGL surface lacks critical-region metadata','Declare transformed critical regions and supply actual-frame visual review; no automatic pass for an opaque surface')
        if frame.get('metadata_errors'):issue('invalid_surface_metadata','major',t,['surface-metadata'],str(frame['metadata_errors']),'Return finite viewport polygons with semantic roles from window.layoutRegions(t)')
        coverage['canvas_metadata_frames']+=bool(frame.get('surface_metadata_count'))
        if not items:issue('missing_semantics','major',t,[],'No visible semantic regions','Mark actual important text and graphics; decorative surfaces cannot replace semantic coverage')
        for item in items:
            identifier=item['id'];role=item['role'];b=item['bounds']
            if item.get('intentional_crop'):
                key=identifier;entry=crops.setdefault(key,{'element':identifier,'start':t,'end':t,'declaration':item['intentional_crop'],'requires_visual_review':True});entry['end']=t
            if role not in ROLES:issue('unknown_role','major',t,[identifier],f'Unrecognized role {role}','Use the documented semantic roles');continue
            if role=='decorative':continue
            if min(b['left'],b['top'])<0 or b['right']>width or b['bottom']>height:issue('outside_frame','major',t,[identifier],'Transformed visible bounds exceed frame','Move/resize this element or define an explicit transient entrance with reason')
            if item.get('clipped') or item.get('overflow'):issue('text_overflow','major',t,[identifier],'Text is clipped or has scroll overflow','Use natural phrase lines, sufficient line-height and a correctly sized text container')
            if role in TEXT and item.get('text','').strip():
                text=item['text'].strip();key=(identifier,text);entry=visible_text.setdefault(key,{'first':t,'last':t,'count':0,'role':role,'text':text});entry['last']=t;entry['count']+=int(frame.get('counts_for_duration',True))
                if item.get('font_size',0)<MIN_FONT[role]:issue('small_text','minor',t,[identifier],f"Measured font {item.get('font_size')}px is below role minimum {MIN_FONT[role]}px",'Increase the actual font or shorten the secondary text')
                tr=item.get('text_transform',{})
                if abs(tr.get('scale_ratio',1)-1)>.08 or abs(tr.get('rotation',0))>3 or abs(tr.get('skew',0))>3:issue('distorted_text','major',t,[identifier],'Readable text is anisotropically scaled, rotated or skewed','Keep text shapes undistorted; animate position/opacity or its containing graphic')
                lines=item.get('lines',[])
                if any(line and (line[0] in '，。！？；：、）》】' or line[-1] in '（《【') for line in lines) or (len(lines)>1 and any(len(s.strip())==1 for s in lines)):
                    issue('unnatural_line_break','minor',t,[identifier],'Punctuation or a single-character orphan appears on its own line','Keep semantic phrases intact; break only at natural clause boundaries')
                if item.get('split_latin_word'):issue('split_technical_term','minor',t,[identifier],'A technical Latin term is split across lines','Keep AI, AutoFA and other complete technical terms on one line')
        for index,a in enumerate(items):
            for b in items[index+1:]:
                if 'decorative' in (a['role'],b['role']):continue
                if a['id'] in b.get('ancestors',[]) or b['id'] in a.get('ancestors',[]):continue
                ab=a['bounds'];bb=b['bounds']
                if min(ab['right'],bb['right'])-max(ab['left'],bb['left'])<=2 or min(ab['bottom'],bb['bottom'])-max(ab['top'],bb['top'])<=2:continue
                amount=area(intersect(polygon(a),polygon(b)))
                if amount<=16:continue
                allowed=(b['id'] in a.get('allow_overlap',[]) and a.get('overlap_reason')) or (a['id'] in b.get('allow_overlap',[]) and b.get('overlap_reason'))
                if allowed:
                    key=(a['id'],b['id'],str(allowed))
                    if key not in [tuple(r) for r in approved]:approved.append(list(key))
                    continue
                protected=any(g['role'] in ('chart','critical-graphic') and (o['role'] in TEXT or o.get('obstacle')) for g,o in ((a,b),(b,a)))
                if protected:issue('critical_graphic_overlap','major',t,[a['id'],b['id']],f'Text/card intersects a protected graphic by {amount:.1f}px²','Separate the graphic and text/card into non-overlapping regions; keep the crossing and curves exposed')
                elif a['role'] in TEXT and b['role'] in TEXT:issue('text_overlap','major',t,[a['id'],b['id']],f'Unapproved transformed text regions overlap by {amount:.1f}px²','Move the conflicting text, shorten it or explicitly declare a justified design overlap')
    for (identifier,text),row in visible_text.items():
        actual=row['count']/fps;minimum=min(3,max(1,.45+len(text)/12)) if row['role']!='source-label' else 2
        if actual+.04<minimum:issue('insufficient_reading_time','minor',row['first'],[identifier],f'Visible for {actual:.2f}s; heuristic minimum {minimum:.2f}s for this text','Hold this complete phrase longer or reduce the text; this is a reading-time proxy, not a viewer study')
    issues=[]
    for row in occurrences.values():
        row['end']=round(row['end']+1/fps,4);row['start']=round(row['start'],4);issues.append(row)
    return {'schema_version':1,'passed':not any(i['severity'] in ('major','minor') for i in issues),'issues':issues,'declared_design_overlaps':approved,'declared_graphic_crops':list(crops.values()),'coverage':coverage,
        'dimensions':{'width':width,'height':height,'fps':fps,'duration':duration},
        'limits':['Geometry checks inspect the deterministic source page, not OCR of every encoded pixel. Actual MP4 frames require independent visual review.',
            'SVG/path and Canvas metadata use transformed region envelopes; transparent holes and unusual nonconvex shapes can cause conservative overlap warnings.',
            'Chinese natural phrasing and comfortable whitespace require visual/semantic review; punctuation/orphan rules are only proxies.',
            'Minimum reading times are heuristics, not real audience retention or readability measurements.']}


def review_layout(workspace):
    p=Path(workspace).resolve();runtime=host_runtime()
    for name in ('src','assets','audio','qa','logs','requirements'):
        folder=p/name
        for file in (folder,*folder.rglob('*')):
            if file.is_symlink() or not file.resolve().is_relative_to(p):raise ValueError('Layout input/output path escapes workspace')
    spec=json.loads((p/'requirements/request.json').read_text(encoding='utf-8'))
    def source_hash():
        files=sorted(f for f in (p/'src').rglob('*') if f.is_file());h=hashlib.sha256()
        for file in files:h.update(file.relative_to(p).as_posix().encode());h.update(file.read_bytes())
        return h.hexdigest()
    before=source_hash();save(p/'requirements/layout-runtime.json',runtime)
    with HeavyWorkGate('layout-review'):
        result=subprocess.run([runtime['node'],str(ROOT/'trendflow/layout_guardian.mjs')],cwd=p,env=clean_env(),capture_output=True,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    (p/'logs/layout-guardian.log').write_bytes(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError('Layout collector failed; see logs/layout-guardian.log')
    if source_hash()!=before:raise RuntimeError('Animation source changed during layout review')
    data=json.loads((p/'qa/layout-samples.json').read_text(encoding='utf-8'));report=analyze_layout(data['samples'],width=spec['width'],height=spec['height'],fps=spec['fps'],duration=spec['duration'])
    if data['errors']:report['passed']=False;report['collector_errors']=data['errors']
    report['sampling']='Every output-frame time, plus exact declared event boundaries and +/- half a frame; includes entrance, transition, stable and motion frames'
    report['source_tree_sha256']=before
    if (p/'out/final.mp4').is_file():report['video_sha256']=hashlib.sha256((p/'out/final.mp4').read_bytes()).hexdigest()
    report['samples_file']='qa/layout-samples.json';save(p/'qa/layout-review.json',report);return report
