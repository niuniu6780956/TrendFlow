"""Editable recommendations and checks; subjective quality is not a numeric score."""
from ..studio.components import COMPONENTS
from ..collaboration.store import digest

STRATEGIES={
 'knowledge':{'name':'精品知识解说','keywords':['知识','原理','计算机','为什么'],'structure':['核心问题','可追溯解释','视觉例子','结论边界'],'components':['dynamic_title','flowchart','comparison'],'music':'克制节奏、人声优先','focus':['事实来源','信息层级','图文安全区']},
 'technology':{'name':'科技纪录片','keywords':['科技','芯片','技术'],'structure':['技术现场','机制分层','影响与限制'],'components':['chapter_open','flowchart','image_motion'],'music':'空间感、渐进层次','focus':['证据与推测分开','空间层次']},
 'analysis':{'name':'热点深度分析','keywords':['热点','分析','新闻'],'structure':['已知事件','来源对照','不同解释','未知边界'],'components':['dynamic_title','comparison','chart'],'music':'低干扰','focus':['日期','来源差异','不确定性']},
 'biography':{'name':'人物故事','keywords':['人物','传记','Ada','Lovelace'],'structure':['人物处境','关键行动','来源限定'],'components':['chapter_open','timeline','image_motion'],'music':'叙事推进','focus':['人物事实','避免无证据心理描写']},
 'history':{'name':'历史事件解说','keywords':['历史','年代','事件'],'structure':['时间与地点','事件关系','史料边界'],'components':['timeline','image_motion','comparison'],'music':'克制叙事','focus':['年代','史料归属']},
 'data':{'name':'数据可视化','keywords':['数据','统计','增长','图表'],'structure':['问题','数据来源','尺度对比','局限'],'components':['number_roll','chart','comparison'],'music':'清晰重音','focus':['坐标尺度','单位','不夸大差异']},
 'programming':{'name':'编程知识教学','keywords':['代码','编程','Python','函数','缓存'],'structure':['问题输入','执行步骤','结果对照','适用边界'],'components':['code_demo','flowchart','comparison'],'music':'轻量无突兀音效','focus':['真实代码结果','逐步解释']},
 'product':{'name':'产品介绍','keywords':['产品','功能','使用'],'structure':['用户问题','实际功能','操作结果','限制'],'components':['dynamic_title','image_motion','flowchart'],'music':'简洁现代','focus':['实际功能','不虚构性能']}}


def choose(topic,kind=None):
    if kind and kind not in STRATEGIES:raise ValueError('Unknown creative strategy')
    key=kind or max(STRATEGIES,key=lambda k:sum(w.casefold() in topic.casefold() for w in STRATEGIES[k]['keywords']))
    return {'id':key,**STRATEGIES[key],'origin':'repository_editorial_recommendation','user_approved':False,'fixed_template':False}


def sequence(strategy,duration,*,width=1920,height=1080):
    if not 1<=duration<=3600:raise ValueError('Invalid composition duration')
    names=strategy['components'];step=duration/len(names)
    return {'status':'candidate','source':'existing D.4 component catalog','formal_production_requires_approval':True,
        'shots':[{'id':f'proposal-{i+1}','component':name,'start':round(i*step,6),'end':duration if i==len(names)-1 else round((i+1)*step,6),
            'purpose':strategy['structure'][min(i,len(strategy['structure'])-1)],'params':{'size':round(height*.089),'easing':'sine','entry':'slide','exit':'slide'},
            'layout':{'primary':[width*.06,height*.18,width*.87,height*.54],'caption':[width*.06,height*.84,width*.88,height*.12]},
            'production_state':'candidate; not Agent source'} for i,name in enumerate(names) if name in COMPONENTS]}


def rules(preferences,width=1920,height=1080):
    result=[]
    for p in preferences:
        text=p.get('text','');base={'source':{k:p[k] for k in ('id','version','source','origin') if k in p},'text':text,'priority':p.get('priority',0),
            'scope':p.get('scope','current'),'category':'ai_candidate' if p.get('origin')=='ai_inferred' else 'project_temporary' if p.get('priority',0)>=2 else 'explicit_prohibition' if any(w in text for w in ('禁止','不得','不要','不允许')) else 'explicit_requirement' if p.get('polarity')=='requirement' else 'general_preference',
            'applied':p.get('status','active')=='active' and p.get('origin')!='ai_inferred'}
        if any(w in text for w in ('大字','字太小','字号','字体')):base.update(check='title_hierarchy',parameters={'recommended_title_min_px':round(height*.075),'caption_min_px':round(height*.035),'reference_resolution':[width,height]})
        elif any(w in text for w in ('遮挡','安全区','重叠')):base.update(check='geometry',parameters={'caption_safe_top':height*.84,'screen_margin':min(width,height)*.05,'require_actual_motion_bounds':True})
        elif any(w in text for w in ('开场','铺垫','冲击')):base.update(check='editorial_goal',parameters={'goal':'首段及时呈现主题与信息焦点；由真实审片核验','mechanical_pass':False})
        elif any(w in text for w in ('转场','动画','自然')):base.update(check='motion_goal',parameters={'goal':'连续位置/速度与适当缓动；完整运动轨迹需核验','mechanical_pass':False})
        else:base.update(check='editorial_goal',parameters={'goal':text,'mechanical_pass':False})
        base['enforcement']='explicit_constraint' if base['category'] in ('explicit_prohibition','explicit_requirement') else 'scoped_requirement' if base['category']=='project_temporary' else 'advisory'
        base['id']=digest(base)[:24];result.append(base)
    for r in result:
        if any(x['check']==r['check'] and x['priority']>r['priority'] and x['applied'] for x in result):
            r.update(applied=False,superseded_by='higher-priority current/project requirement')
    return result


def check_design(layout,width,height):
    """Only supplied actual geometry is checked. Missing motion evidence stays unknown."""
    if not 64<=width<=8192 or not 64<=height<=8192:raise ValueError('Invalid design resolution')
    items=layout.get('elements',[])
    if len(items)>100:raise ValueError('Too many geometry elements')
    problems=[]
    for item in items:
        x,y,w,h=item['box']
        if any(type(v) not in (int,float) or not __import__('math').isfinite(v) for v in (x,y,w,h)) or w<=0 or h<=0:raise ValueError('Invalid geometry')
        if x<0 or y<0 or x+w>width or y+h>height:problems.append({'type':'outside_frame','element':item['id']})
        if item.get('role')=='title' and item.get('font_size',0)<height*.075:problems.append({'type':'title_hierarchy','element':item['id'],'recommendation_px':round(height*.075)})
    for i,a in enumerate(items):
        for b in items[i+1:]:
            if a.get('role')==b.get('role'):continue
            x,y,w,h=a['box'];u,v,s,t=b['box']
            if min(x+w,u+s)>max(x,u) and min(y+h,v+t)>max(y,v):problems.append({'type':'overlap','elements':[a['id'],b['id']]})
    return {'method':'supplied_geometry_only','source':layout.get('source'),'issues':problems,
        'static_status':'issues' if problems else 'no_issues_in_supplied_geometry' if items else 'unknown',
        'full_motion_validation':'unknown','aesthetic_quality':'requires_real_review_and_user_evidence'}
