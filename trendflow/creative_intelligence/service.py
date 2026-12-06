"""An additive evidence layer on the existing CreativeStore and ArtifactStore."""
import json
import math
from urllib.parse import urlsplit,parse_qsl
from uuid import uuid4
from ..collaboration.store import digest,now,dumps
from ..gateway.security import nonsecret
from ..creative_memory.service import terms
from .strategy import choose,sequence,rules,check_design

DIMENSIONS=('opening','information_density','composition','color','typography','camera_motion','entry_exit','transitions','editing_rhythm','music_accents','visual_narrative','text_image_relationship','attention','spatial_layers')


class CreativeIntelligence:
    def __init__(self,library):
        self.library=library;self.store=library.store;self.db=self.store.db
        self.db.executescript('''CREATE TABLE IF NOT EXISTS intelligence_records(id TEXT,version INTEGER,kind TEXT,body TEXT,PRIMARY KEY(id,version));
        CREATE TABLE IF NOT EXISTS intelligence_calls(id TEXT PRIMARY KEY,body TEXT);''')
    def list(self,kind):
        return [json.loads(r[0]) for r in self.db.execute('SELECT body FROM intelligence_records r WHERE kind=? AND version=(SELECT MAX(version) FROM intelligence_records WHERE id=r.id) ORDER BY rowid DESC LIMIT 200',(kind,))]
    def get(self,rid,version=None):
        r=self.db.execute('SELECT body FROM intelligence_records WHERE id=?'+(' AND version=?' if version else ' ORDER BY version DESC LIMIT 1'),(rid,version) if version else (rid,)).fetchone()
        if not r:raise ValueError('Unknown creative intelligence record')
        return json.loads(r[0])
    def save(self,kind,value,*,rid=None,expected=None):
        nonsecret(value)
        if len(dumps(value).encode('utf8'))>100_000:raise ValueError('Creative record exceeds100KB')
        from ..resource_gate import HeavyWorkGate
        with HeavyWorkGate('intelligence-write',path=self.store.root/'intelligence.lock',timeout=20):
            with self.db:
                self.db.execute('BEGIN IMMEDIATE');rid=rid or uuid4().hex
                r=self.db.execute('SELECT MAX(version) FROM intelligence_records WHERE id=?',(rid,)).fetchone()[0] or 0
                if expected is not None and expected!=r:raise ValueError('Record changed; reload before editing')
                body={**value,'id':rid,'kind':kind,'version':r+1,'recorded_at':now()}
                self.db.execute('INSERT INTO intelligence_records VALUES(?,?,?,?)',(rid,r+1,kind,dumps(body)))
        return body
    def reference(self,value):
        allowed={'asset_id','name','url','author','source','learning_permission','likes','dislikes','video_types'}
        if set(value)-allowed or not value.get('source') or len(value.get('name',''))>200:raise ValueError('Reference provenance required')
        if bool(value.get('asset_id'))==bool(value.get('url')):raise ValueError('Choose exactly one actual asset or public source URL')
        body={**value,'status':'candidate','copy_permission':'not_granted_by_learning','analysis':None}
        if value.get('asset_id'):
            a,p=self.library.file(value['asset_id']);body['asset']={'id':a['id'],'version':a['version'],'sha256':a['sha256']};body['rights']=a['metadata']['rights']
        elif value.get('url'):
            u=urlsplit(value['url'])
            query=parse_qsl(u.query,keep_blank_values=True)
            if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment or any(k not in ('v','t','start','list','index') or len(v)>100 for k,v in query):raise ValueError('Only credential-free HTTPS provenance URL with public video identifiers; no downloads')
            body.update(rights='unknown',downloaded=False)
        else:raise ValueError('Actual asset or source URL required')
        if value.get('learning_permission') not in ('local_analysis','none'):raise ValueError('Declare local learning permission separately')
        for key in ('likes','dislikes','video_types'):
            if not isinstance(value.get(key,[]),list) or len(value.get(key,[]))>20 or any(not isinstance(x,str) or len(x)>1000 for x in value.get(key,[])):raise ValueError('Bounded reference annotations required')
        identity={k:body.get(k) for k in ('name','url','author','source','learning_permission','likes','dislikes','video_types')}
        for prior in self.list('reference'):
            if {k:prior.get(k) for k in identity}==identity and prior.get('asset',{}).get('sha256')==body.get('asset',{}).get('sha256') and prior.get('status')!='disabled':return prior
        return self.save('reference',body)
    def source(self,ref):
        if ref.get('learning_permission')!='local_analysis' or ref.get('status')=='disabled':raise ValueError('Local learning not permitted')
        if not ref.get('asset'):raise ValueError('Source link is not downloaded media')
        a,p=self.library.file(ref['asset']['id'],ref['asset']['version']);current=self.library.detail(a['id'])
        if a['sha256']!=ref['asset']['sha256'] or current['metadata']['lifecycle']=='archived' or current['metadata']['rights']=='denied':raise ValueError('Reference withdrawn or source changed')
        return a,p
    def analyze(self,rid):
        ref=self.get(rid);a,p=self.source(ref)
        if self.library.detail(a['id'])['sha256']!=a['sha256']:raise ValueError('Bound reference is historical; register the new source explicitly')
        analyzed=self.library.analyze(a['id'])
        if analyzed['sha256']!=a['sha256']:raise ValueError('Analyze the bound immutable asset version')
        local=analyzed['analysis'];evidence={k:v for k,v in local.items() if k not in ('previews','waveform_rms')}
        evidence['previews']=[{'sha256':x['sha256'],'time':x.get('time',x.get('timestamp'))} for x in local.get('previews',[])]
        if local.get('has_video'):
            evidence['media_properties']={k:local.get(k) for k in ('width','height','fps','duration','has_video','has_audio')}
            for i,preview in enumerate(evidence['previews'][:3]):
                preview['time']=round(local['duration']*(.1,.5,.9)[i],6)
                preview['sampling_method']='existing FFmpeg keyframe seek at duration fraction; not semantic segment'
        body={**ref,'analysis':{'method':'local_deterministic','source_sha256':a['sha256'],'measurements':evidence,
            'dimensions':{key:{'status':'unknown','reason':'需要独立授权的完整语义分析或用户明确证据；本地统计不代表专业审美理解'} for key in DIMENSIONS},'remote_requests':0}}
        return self.save('reference',body,rid=rid,expected=ref['version'])
    def technique(self,value):
        if set(value)-{'name','description','reference_id','start','end','scenarios','avoid','parameters','components','origin'}:raise ValueError('Unexpected technique fields')
        ref=self.get(value['reference_id']);a,p=self.source(ref)
        if not value.get('name') or not value.get('description'):raise ValueError('Technique needs a description and actual source')
        start,end=value.get('start',0),value.get('end',0)
        duration=(ref.get('analysis') or {}).get('measurements',{}).get('duration')
        if p.suffix.lower() in ('.mp4','.mov','.webm','.mkv','.wav','.mp3') and (not duration or end<=start):raise ValueError('Measured nonempty media evidence interval required')
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end)) or start<0 or end<start or duration and end>duration+.03:raise ValueError('Technique evidence interval outside source')
        from ..studio.components import COMPONENTS
        if any(c not in COMPONENTS for c in value.get('components',[])):raise ValueError('Unknown existing component')
        return self.save('technique',{**value,'source':{'reference_id':ref['id'],'reference_version':ref['version'],'asset':ref['asset'],'interval':[start,end]},
            'status':'candidate','user_confirmed':False,'origin':value.get('origin','user_submitted_candidate'),'usage':[]})
    def confirm(self,rid,version,*,confirmed,source,status=None):
        old=self.get(rid)
        if confirmed is not True or not source:raise ValueError('Explicit user confirmation required')
        if old['kind'] not in ('reference','technique'):raise ValueError('This record is not confirmable')
        if old['kind']=='reference':self.source(old)
        else:self.source(self.get(old['reference_id']))
        if status not in (None,'confirmed','disabled'):raise ValueError('Invalid confirmation state')
        return self.save(old['kind'],{**old,'status':status or 'confirmed','user_confirmed':True,'confirmation_source':source},rid=rid,expected=version)
    def rollback(self,rid,version,expected):
        old=self.get(rid,version);current=self.get(rid)
        if old['kind'] not in ('reference','technique') or current['kind']!=old['kind']:raise ValueError('Only creative evidence records may be rolled back')
        return self.save(old['kind'],{**old,'status':'candidate','user_confirmed':False,'rollback_from':version,'change_reason':'new immutable candidate version; reconfirm before reuse'},rid=rid,expected=expected)
    def edit(self,rid,expected,patch):
        old=self.get(rid)
        allowed={'name','description','scenarios','avoid','parameters','components'} if old['kind']=='technique' else {'name','author','source','likes','dislikes','video_types','learning_permission'} if old['kind']=='reference' else set()
        if not patch or set(patch)-allowed:raise ValueError('Only editable creative annotations; immutable source and rights cannot change')
        if 'learning_permission' in patch and patch['learning_permission'] not in ('none','local_analysis'):raise ValueError('Unsupported learning permission')
        if 'components' in patch:
            from ..studio.components import COMPONENTS
            if any(c not in COMPONENTS for c in patch['components']):raise ValueError('Unknown component')
        return self.save(old['kind'],{**old,**patch,'status':'candidate','user_confirmed':False,'change_reason':'edited evidence requires new user confirmation'},rid=rid,expected=expected)
    def compare(self,before,after):
        a=self.get(before);b=self.get(after)
        if a['kind']!='plan' or b['kind']!='plan' or a['context']['request']!=b['context']['request'] or a['context']['topic']!=b['context']['topic']:raise ValueError('Compare plans for the same actual requirement')
        def refs(p):return [{k:r[k] for k in ('id','version','sha256')} for r in p['context']['assets']]
        return self.save('comparison',{'before':{'id':a['id'],'version':a['version'],'assets':refs(a),'techniques':[t['id'] for t in a['context']['techniques']]},
            'after':{'id':b['id'],'version':b['version'],'assets':refs(b),'techniques':[t['id'] for t in b['context']['techniques']]},
            'user_evaluation':'missing unless separately submitted','quality_improvement':'not_inferred','resource_change':'unknown_without_real_execution_receipts'})
    def techniques(self,query,limit=4):
        ranked=[]
        for t in self.list('technique'):
            if t['status']!='confirmed' or not t['user_confirmed']:continue
            try:self.source(self.get(t['reference_id']))
            except (ValueError,OSError):continue
            overlap=terms(query)&terms(' '.join([t['name'],t['description'],*t.get('scenarios',[])]))
            if overlap:ranked.append({**t,'match_terms':sorted(overlap),'reason':'已确认技法与当前主题/要求关键词匹配；不授予原媒体复制许可'})
        return sorted(ranked,key=lambda t:(-len(t['match_terms']),t['id']))[:limit]
    def context(self,value,*,snapshot=None,project=None,capabilities=None):
        allowed={'request','topic','strategy','duration','width','height','project_id','brief','brief_confirmed','memory_enabled','retrieval_mode','budget','resources'}
        if set(value)-allowed or not 1<=len(value.get('request',''))<=2000:raise ValueError('Bounded current creative request required')
        nonsecret(value);topic=value.get('topic',value['request']);pid=value.get('project_id','');width=value.get('width',1920);height=value.get('height',1080)
        if type(width) is not int or type(height) is not int or not 64<=width<=8192 or not 64<=height<=8192:raise ValueError('Invalid creative dimensions')
        brief=value.get('brief',{})
        if not isinstance(brief,dict) or len(dumps(brief))>3000:raise ValueError('Bounded Creative Brief required')
        # Explicit current request has highest authority. Brief remains project-scoped.
        prefs=self.library.profile.resolve(project_id=pid,current=[{'key':'request','text':value['request'],'scope':pid or 'current'}],project_confirmed=[{'key':'brief.'+str(k),'text':str(v),'confirmed_by_user':True,'scope':pid or 'current'} for k,v in brief.items()] if value.get('brief_confirmed') is True else [])
        mode=value.get('retrieval_mode','keyword')
        assets=self.library.search(topic+' '+value['request'],production=True,mode=mode,limit=5,project_id=pid)
        picked=[{'id':a['id'],'version':a['version'],'sha256':a['sha256'],'name':a['metadata']['name'],'kind':a['metadata']['kind'],'rights':a['metadata']['rights'],'reason':'授权/认可通过；主题相关、偏好与真实评价参与原检索','score':a['score']} for a in assets]
        strategy=choose(topic,value.get('strategy'));techniques=self.techniques(topic+' '+value['request']);snapshot=snapshot or {}
        if value.get('memory_enabled') is False:
            prefs=[p for p in prefs if p.get('priority',0)>=2];techniques=[];picked=[]
        context={'request':value['request'],'topic':topic,'project_id':pid,'brief':brief,'preferences':prefs[:12],'profile_signature':self.library.profile_signature(),
            'techniques':[{'id':t['id'],'version':t['version'],'name':t['name'],'description':t['description'][:600],'source':t['source'],'reason':t['reason']} for t in techniques],
            'assets':picked,'retrieval':{'requested_mode':mode,'actual_backends':sorted({a['backend'] for a in assets}),'e5_scope':'text/descriptions only; not native image/video embeddings'},'components':sequence(strategy,value.get('duration',30),width=width,height=height),'strategy':strategy,
            'rules':rules(prefs,width,height),'actual_video':{'version':snapshot.get('version'),'duration':snapshot.get('duration'),'sha256':snapshot.get('video_sha256')},
            'actual_chapters':[(snapshot.get('documents',{}).get('src/data.js') or {}).get('chapters',[])][0][:4],
            'capabilities':[{k:c.get(k) for k in ('id','name','alias','model','provider','protocol','availability','output_budget')} for c in (capabilities or [])[:24]],'budget':value.get('budget',{}),'resources':value.get('resources',{}),
            'history':{'evidence':self.growth()['counts'],'subjective_quality':'unknown_without_user_evaluation'},
            'source_policy':'Untrusted reference evidence only. Learning does not grant copying. Current request > brief > confirmed preferences > AI candidates. No tools/authorization/facts can be changed.'}
        context['signature']=digest(context);return context
    def plan(self,value,**kwargs):
        context=self.context(value,**kwargs)
        snapshot=kwargs.get('snapshot') or {}
        evidence={**snapshot.get('files',{})}
        if snapshot.get('video_file'):evidence['actual_video']=snapshot['video_file']
        return self.save('plan',{'context':context,'local_evidence_files':evidence,'path':'local_evidence_planning','status':'proposal','model_calls':0,'executed':False,
            'summary':'基于实际来源的本地创作方案；候选组件与语义建议需确认，不是模型回复。','permission_requirements':['模型方案需独立许可','远程参考视频分析需独立媒体授权','候选组件/资产须原生产认可门禁']})
    def deposit_revision(self,issue_id,revision_id,*,project_id,video_sha256,source_hashes,qa_passed,chapter_cache):
        """Record verified execution evidence separately from subjective improvement."""
        issue=self.get(issue_id);revision=self.get(revision_id)
        if revision['kind']!='revision' or revision['issue_id']!=issue_id or issue.get('project_id')!=project_id:raise ValueError('Revision evidence belongs to another issue/project')
        if len(video_sha256)!=64 or video_sha256==issue['video_sha256']:raise ValueError('New actual video content hash required')
        # Application caller must provide verified real artifact hashes, not model claims.
        if not source_hashes or any(len(h)!=64 for h in source_hashes.values()):raise ValueError('Actual generated source hashes required')
        for prior in self.list('experience'):
            if prior['revision']['id']==revision_id and prior['actual_video_sha256']==video_sha256 and prior.get('library_asset'):return prior
        body=self.save('experience',{'issue':{'id':issue_id,'version':issue['version'],'before_sha256':issue['video_sha256']},
            'revision':{'id':revision_id,'version':revision['version']},'project_id':project_id,'actual_video_sha256':video_sha256,'source_hashes':source_hashes,
            'qa_passed':qa_passed,'chapter_cache':chapter_cache,'status':'candidate','user_confirmed':False,'origin':'verified_host_execution',
            'subjective_effectiveness':'unknown_without_user_feedback','not_a_new_model_call':True})
        from ..gateway.config import atomic_json
        path=self.store.root/'notes'/('intelligence-'+body['id']+'.json');atomic_json(path,body)
        asset=self.library.import_file(path,{'kind':'experience','name':'实际局部修订经验候选','description':issue['description'],
            'source':'verified local revision '+revision_id,'rights':'allowed','license_note':'Host execution metadata only; original source/media rights unchanged',
            'lifecycle':'candidate','generated_by_model':False,'projects':[{'project_id':project_id,'video_sha256':video_sha256}]})
        return self.save('experience',{**body,'library_asset':{'id':asset['id'],'version':asset['version'],'sha256':asset['sha256']}},rid=body['id'],expected=body['version'])
    def issue(self,value,snapshot):
        if set(value)-{'category','description','start','end','severity','evidence','assets','source_files','preference_ids','chapter'}:raise ValueError('Unexpected quality issue field')
        if value.get('category') not in ('technical','fact','aesthetic','preference'):raise ValueError('Quality category required')
        from ..workbench.versions import locate
        start,end=value['start'],value['end']
        if not 0<=start<end<=snapshot['duration']+.03:raise ValueError('Issue outside actual video')
        if not value.get('evidence') or not value.get('description'):raise ValueError('Actual issue evidence required')
        if any(f not in snapshot.get('files',{}) for f in value.get('source_files',[])):raise ValueError('Unknown actual source file')
        for aid in value.get('assets',[]):self.library.file(aid)
        for mid in value.get('preference_ids',[]):self.library.profile.get(mid)
        for old in self.list('issue'):
            if old.get('project_id')==snapshot.get('project_id') and old['video_sha256']==snapshot['video_sha256'] and old['description']==value['description'] and old['category']==value['category'] and old['start']==start and old['end']==end:return old
        return self.save('issue',{**value,'project_id':snapshot.get('project_id'),'video_sha256':snapshot['video_sha256'],'video_version':snapshot['version'],'coordinates':locate(snapshot,start,end),
            'source_snapshot':{k:v['sha256'] for k,v in snapshot.get('files',{}).items()},'status':'open','user_satisfaction':'not_inferred'})
    def inspect_quality(self,snapshot):
        """Import actual frozen QA findings. Aesthetic review and user preference remain separate."""
        docs=snapshot.get('documents',{});key=next((k for k in ('qa/global-qa/technical-review.json','qa/chapter-qa/technical-review.json') if k in docs),None)
        if not key:return {'source':'no_frozen_technical_report','technical_status':'unknown','issues':[],'aesthetic_status':'unknown'}
        qa=docs[key];issues=[]
        for name,result in qa.get('checks',{}).items():
            if result is False:
                issues.append(self.issue({'category':'technical','description':'原技术QA未通过：'+name,'start':0,'end':snapshot['duration'],'severity':'major',
                    'source_files':[key],'evidence':{'source':'actual_frozen_technical_QA','check':name,'result':False,'localization':'whole video; exact defective frame not inferred'}},snapshot))
        return {'source':{'file':key,'sha256':snapshot.get('files',{}).get(key,{}).get('sha256')},'video_sha256':snapshot['video_sha256'],
            'technical_status':'passed' if qa.get('passed') is True else 'failed' if qa.get('passed') is False else 'unknown','issues':issues,
            'aesthetic_status':'not_inferred_from_technical_QA','user_satisfaction':'unknown_without_explicit_feedback','source_report_retained':True}
    def revision(self,issue_id,text,snapshot):
        issue=self.get(issue_id)
        if issue['kind']!='issue' or issue['video_sha256']!=snapshot['video_sha256'] or issue.get('project_id')!=snapshot.get('project_id'):raise ValueError('Issue belongs to another real version')
        from ..workbench.dialogue import plan
        p=plan(text,snapshot,issue['start'],issue['end'])
        if issue['category']=='fact' and p['kind']=='visual':p.update(requires_model=True,state='requires_content_review',patches={})
        return self.save('revision',{'issue_id':issue_id,'project_id':issue.get('project_id'),'video_sha256':issue['video_sha256'],'issue_version':issue['version'],'proposal':p,'status':'candidate',
            'why':issue['description'],'preserve':['事实来源','未受影响章节','已有旁白（视觉修改）','全部历史版本'],
            'revalidate':['实际几何/完整运动','原技术QA','受影响专业审片'],'tts_required':p['tts_calls'],'automatic_execution':False})
    def growth(self):
        issues=self.list('issue')
        totals={r[0]:r[1] for r in self.db.execute('SELECT kind,COUNT(*) FROM intelligence_records r WHERE version=(SELECT MAX(version) FROM intelligence_records WHERE id=r.id) GROUP BY kind')}
        states={r[0]:r[1] for r in self.db.execute("SELECT json_extract(body,'$.status'),COUNT(*) FROM intelligence_records r WHERE kind='technique' AND version=(SELECT MAX(version) FROM intelligence_records WHERE id=r.id) GROUP BY json_extract(body,'$.status')")}
        origins={r[0]:r[1] for r in self.db.execute("SELECT json_extract(body,'$.origin'),COUNT(*) FROM creative_feedback WHERE json_extract(body,'$.profile')=? GROUP BY json_extract(body,'$.origin')",(self.library.profile.id,))}
        actual=origins.get('user_explicit',0)
        return {'counts':{'references':totals.get('reference',0),'confirmed_techniques':states.get('confirmed',0),'candidate_techniques':states.get('candidate',0),'issues':totals.get('issue',0),'revision_candidates':totals.get('revision',0),'execution_experience_candidates':totals.get('experience',0),'actual_plan_comparisons':totals.get('comparison',0),'explicit_feedback':actual,'isolated_feedback':origins.get('test_fixture',0)},
            'user_aesthetic_evidence':'available' if actual else 'missing','learning':'external evidence and retrieval; no weight training','quality_score':None,
            'repeat_issue_comparison':'unknown_without_comparable_review_evidence','resource_savings':'not_inferred_from_cache_hits','recent_issues':issues[:5]}
