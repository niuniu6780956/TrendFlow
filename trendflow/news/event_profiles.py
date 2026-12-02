"""Small auditable entity/time constraints; unknown entities never imply equality."""
from dataclasses import dataclass,asdict
from datetime import datetime
import re
from urllib.parse import urlsplit

from .cleaning import parse_date

COMPANIES={
 'nvidia':r'英伟达|\bnvidia\b','amd':r'\bamd\b','anthropic':r'\banthropic\b|\bclaude\b',
 'openai':r'\bopenai\b|\bgpt[- ]?\d|chatgpt|codex','google':r'谷歌|\bgoogle\b|\bgemini\b|antigravity',
 'microsoft':r'微软|\bmicrosoft\b|\bcopilot\b','baidu':r'百度|\bbaidu\b|\bernie\b','alibaba':r'阿里|\bqwen\b|通义',
 'huawei':r'华为|\bhuawei\b|鸿蒙|\bharmonyos\b','xiaomi':r'小米|\bxiaomi\b',
 'allenai':r'\ballenai\b|\bolmicro\b','thinkingmachines':r'thinking.?machines|\binkling\b',
 'huggingface':r'\bhugging ?face\b','apple':r'苹果|\bapple\b|\biphone\b',
 'samsung':r'三星|\bsamsung\b','skhynix':r'海力士|\bsk ?hynix\b','netflix':r'\bnetflix\b',
 'gigachat':r'\bgigachat\b|\bai-sage\b','github':r'\bgithub\b', 'baichuan':r'百川|\bbaichuan\b'}
PRODUCTS={
 'inkling':r'\binkling[- ]?2[- ]?mini\b','olmicro':r'\bolmicro\b','gigachat':r'\bgigachat[- ]?4\b',
 'xing':r'\bxing[- ]?4[.]1\b','ternary_bonsai':r'\bternary[- ]bonsai[- ]?2[.]5',
 'geonemo':r'\bgeonemo\b','model_risk_bench':r'model risk bench','rtx_spark':r'rtx spark',
 'rtx_60':r'rtx\s*60|\bgr20[2-6]\b','xiaomi_18':r'小米\s*18|xiaomi\s*18',
 'pura_x_max':r'pura\s*x\s*max','m7':r'问界新?\s*m7','aion':r'\baion[- ]?1[.]0',
 'ernie':r'\bernie[- ]?5[.]5','geforce':r'geforce','copilot_review':r'copilot code review',
 'docling':r'\bdocling\b','glownet':r'\bglownet\b','nemotron':r'\bnemotron[- ]?3[.]5',
 'qwen_38':r'\bqwen[- ]?3[.]8','znand':r'\bzNAND[- ]O\b','flowopen':r'\bflowopen\b',
 'git_agent_host':r'agent host protocol','harness_adapters':r'harness adapters?'}
ACTION_RULES=[
 ('sales',r'销量|交付量|营收|\brevenue\b|\bsales\b'),
 ('policy',r'政府|法律|交通法|监管|\bregulation\b'),
 ('security',r'漏洞|越狱|泄密|\bvulnerability\b|\bjailbreak\b|\bleak\b'),
 ('benchmark',r'评估|测评|上手|\bbenchmark\b|\bassess|\bevaluation\b'),
 ('manufacturing',r'制造|投产|供应链|\bmanufactur'),
 ('research',r'论文|定理|密码学|\bresearch\b|\bcryptograph|\btheorem\b'),
 ('release',r'发布|推出|开源|预售|上线|\breleas|\bintroduc|\bwelcome\b'),
 ('analysis',r'\bhow\b|\bwhy\b|\bguide\b|\binside\b|\bstate of\b')]


@dataclass
class EventProfile:
    companies:list[str]
    products:list[str]
    versions:dict[str,str]
    action:str|None
    observed_event_time:str|None
    time_basis:str
    explicit_date:str|None
    evidence_scope:str='headline only; rule extraction, not verified NER'


def profile(row):
    # Avoid feed footers and unrelated recommendations polluting entity matches.
    title=row['title'];text=title+' '+(row.get('summary') or '')[:500]
    companies=sorted(key for key,pattern in COMPANIES.items() if re.search(pattern,title,re.I))
    products=sorted(key for key,pattern in PRODUCTS.items() if re.search(pattern,title,re.I))
    if row.get('source_id')=='github_projects':
        owner=title.split('/')[0].lower();companies=sorted(set(companies)|({owner} if owner in COMPANIES else set()))
        products=products or ['repo:'+title.lower()]
    if row.get('source_id')=='hf_models':
        name=title.split('/')[-1].lower()
        if not products:products=['model:'+name]
    versions={}
    if row.get('source_id')=='hf_models':
        variants=[name for name in ('gguf','nvfp4','uncensored','abliterated','gsq','base','instruct') if re.search(r'(?<![a-z])'+name+r'(?![a-z])',title,re.I)]
        versions['repository_variant']=','.join(variants) or 'original'
    # Capacity and explicit model generation matter even when vendors match.
    sizes=re.findall(r'(?<!\w)(\d+(?:[.]\d+)?)[- ]?[bB](?![a-zA-Z])',title)
    if sizes:versions['parameter_sizes']=','.join(sizes)
    for family,pattern in [('gpt',r'\bgpt[- ]?(\d+(?:[.]\d+)*)'),('qwen',r'\bqwen[- ]?(\d+(?:[.]\d+)*)'),('gigachat',r'\bgigachat[- ]?(\d+(?:[.]\d+)*)'),('xing',r'\bxing[- ]?(\d+(?:[.]\d+)*)'),('inkling',r'\binkling[- ]?(\d+(?:[.]\d+)*)')]:
        match=re.search(pattern,title,re.I)
        if match:versions[family]=match[1]
    event_time=parse_date(row.get('source_updated_at') if row.get('source_id') in ('hf_models','github_projects') else row.get('published_at'))
    explicit=None;match=re.search(r'(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日',title)
    if match and event_time:
        try:explicit=datetime(int(match[1] or event_time.year),int(match[2]),int(match[3])).date().isoformat()
        except ValueError:pass
    action=next((kind for kind,pattern in ACTION_RULES if re.search(pattern,title,re.I)),None)
    return EventProfile(companies,products,versions,action,event_time.isoformat() if event_time else None,
        'repository last update (not original event publication)' if row.get('source_id') in ('hf_models','github_projects') else 'source publication or HN submission; not independently verified event time',explicit)


def constraints(a,b,max_hours=72):
    pa,pb=profile(a),profile(b);reasons=[]
    if pa.companies and pb.companies and not set(pa.companies)&set(pb.companies):reasons.append('different_companies')
    if pa.products and pb.products and not set(pa.products)&set(pb.products):reasons.append('different_products')
    for key in pa.versions.keys()&pb.versions.keys():
        if pa.versions[key]!=pb.versions[key]:reasons.append('different_model_version:'+key)
    if pa.explicit_date and pb.explicit_date and pa.explicit_date!=pb.explicit_date:reasons.append('different_explicit_event_date')
    time_a,time_b=parse_date(pa.observed_event_time),parse_date(pb.observed_event_time)
    if time_a and time_b and abs((time_a-time_b).total_seconds())>max_hours*3600:reasons.append('outside_event_time_window')
    incompatible={frozenset(pair) for pair in [('sales','release'),('manufacturing','release'),('policy','release'),('security','sales'),('manufacturing','benchmark')]}
    if pa.action and pb.action and frozenset((pa.action,pb.action)) in incompatible:reasons.append('different_event_action')
    shared_company=sorted(set(pa.companies)&set(pb.companies));shared_product=sorted(set(pa.products)&set(pb.products))
    return {'blocked':bool(reasons),'reasons':reasons,'shared_companies':shared_company,'shared_products':shared_product,
            'time_known':bool(time_a and time_b),'automatic_anchor':bool(shared_product and time_a and time_b),
            'profile_a':asdict(pa),'profile_b':asdict(pb)}
