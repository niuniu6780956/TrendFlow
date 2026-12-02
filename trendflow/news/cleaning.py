from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
import hashlib
import html
import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from difflib import SequenceMatcher
from bs4 import BeautifulSoup

from .models import Category

TRACKING={'fbclid','gclid','mc_cid','mc_eid','igshid','msclkid','spm'}


def normalize_url(value):
    parts=urlsplit(value.strip())
    if parts.scheme.lower() not in ('https','http') or not parts.hostname or parts.username or parts.password:
        raise ValueError('Only public HTTP(S) URLs without credentials are supported')
    host=parts.hostname.encode('idna').decode().lower()
    if host=='localhost' or host.endswith(('.localhost','.local','.internal')):raise ValueError('Local URLs are forbidden')
    try:
        if not ipaddress.ip_address(host).is_global:raise ValueError('Non-public IP is forbidden')
    except ValueError as exc:
        if 'forbidden' in str(exc):raise
    port=parts.port
    if port not in (None,80,443):raise ValueError('Nonstandard network port is forbidden')
    netloc=('['+host+']') if ':' in host else host
    if port is not None and (parts.scheme.lower(),port) not in (('https',443),('http',80)):netloc+=':'+str(port)
    query=urlencode(sorted((key,value) for key,value in parse_qsl(parts.query,keep_blank_values=True) if not key.lower().startswith('utm_') and key.lower() not in TRACKING))
    path=parts.path or '/'
    path=re.sub(r'%([0-9A-Fa-f]{2})',lambda match:chr(int(match[1],16)) if chr(int(match[1],16)) in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~' else '%'+match[1].upper(),path)
    return urlunsplit((parts.scheme.lower(),netloc,path,query,''))


def plain_text(value):
    if not value:return None
    soup=BeautifulSoup(str(value),'html.parser')
    for node in soup(['script','style','noscript','iframe','form']):node.decompose()
    return re.sub(r'\s+',' ',html.unescape(soup.get_text(' ',strip=True))).strip() or None


def extract_body(markup):
    soup=BeautifulSoup(markup,'html.parser')
    if soup.select_one('input[type=password], .g-recaptcha, #challenge-form, .cf-turnstile'):
        return None,'access_control_detected'
    for node in soup(['script','style','noscript','nav','header','footer','aside','form']):node.decompose()
    main=soup.find('article') or soup.find('main')
    if main is None:return None,'no_article_element'
    text=plain_text(str(main))
    return (text[:40000],'html_article') if text and len(text)>=100 else (None,'insufficient_body')


def parse_date(value):
    if value is None:return None
    try:
        if isinstance(value,(int,float)):return datetime.fromtimestamp(value,timezone.utc)
        text=str(value).strip()
        try:parsed=datetime.fromisoformat(text.replace('Z','+00:00'))
        except ValueError:parsed=parsedate_to_datetime(text)
        if parsed.tzinfo is None:return None
        return parsed.astimezone(timezone.utc)
    except (ValueError,TypeError,OverflowError,OSError):return None


def normalize_title(title):
    text=unicodedata.normalize('NFKC',html.unescape(title)).casefold()
    return ''.join(char for char in text if char.isalnum())


def content_hash(title,summary,body):
    text=normalize_title(title)+'\n'+re.sub(r'\s+',' ',unicodedata.normalize('NFKC',body or summary or '')).strip()
    return hashlib.sha256(text.encode()).hexdigest()


def text_similarity(a,b):
    a,b=normalize_title(a),normalize_title(b)
    if not a or not b:return 0
    tokens=lambda value:{value[i:i+2] for i in range(max(1,len(value)-1))}
    x,y=tokens(a),tokens(b)
    return round(.6*SequenceMatcher(None,a,b).ratio()+.4*len(x&y)/max(1,len(x|y)),4)


RULES={
 Category.LLM:r'\b(llm|gpt|gemini|claude|qwen|deepseek|llama|transformer|language model|chatgpt)\b|大模型|语言模型|通义|文心',
 Category.AGENT:r'\b(agents?|agentic|mcp|multi-agent)\b|智能体|代理式|多智能体',
 Category.OPEN_SOURCE:r'\b(open.source|github|gitlab|hugging face)\b|开源|开放权重',
 Category.APPLICATION:r'\b(ai|artificial intelligence|machine learning|diffusion|chatbot|image generation|text.to.speech)\b|人工智能|智能助手|生成式|文生图|视频生成|语音合成|AI应用|机器人',
 Category.PROGRAMMING:r'\b(python|javascript|typescript|rust|compiler|programming|developer|software|database|linux|kubernetes|vscode|code|api|coding|copilot|codex)\b|编程|程序员|开发者|数据库|编译器|代码|软件工程',
 Category.RESEARCH:r'\b(arxiv|neurips|icml|iclr|training|neural|reinforcement|inference|benchmark)\b|论文|神经网络|机器学习|强化学习|模型训练|推理性能',
 Category.COMPUTE:r'\b(gpu|cpu|nvidia|cuda|amd|tsmc|semiconductor|chip|hbm|data.center)\b|芯片|算力|半导体|英伟达|晶圆|制程|数据中心|显卡',
 Category.INDUSTRY:r'\b(openai|anthropic|microsoft|google|meta|apple|amazon|funding|acquisition)\b|科技产业|融资|收购|微软|谷歌|苹果|阿里|腾讯|华为|小米|百度'
}


def classify(title,summary,defaults=()):
    text=title+' '+(summary or '')
    return sorted(set(defaults)|{category for category,pattern in RULES.items() if re.search(pattern,text,re.I)},key=lambda category:category.value)
