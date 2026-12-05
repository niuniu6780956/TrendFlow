"""Anonymous bounded HTTP in the trusted service. No browser or model execution."""
import asyncio
from datetime import datetime,timezone,timedelta
from email.utils import parsedate_to_datetime
import hashlib
import ipaddress
import json
import socket
import time
from urllib.parse import urlsplit,urljoin
from urllib.robotparser import RobotFileParser

import httpx

from .cleaning import normalize_url

USER_AGENT='TrendFlowNews/0.4.1 (public RSS/API reader; no authenticated crawling)'
# This workstation uses a TUN resolver returning 198.18/15 routing aliases.
# Only these reviewed publisher/API HTTPS hosts may use that route, and only
# after an independent HTTPS DNS response confirms public destination records.
REVIEWED_HOSTS={'huggingface.co','www.ithome.com','www.qbitai.com','github.blog',
                'api.github.com','hacker-news.firebaseio.com','export.arxiv.org','arxiv.org','docs.python.org'}
TUN_ALIAS_NETWORK=ipaddress.ip_network('198.18.0.0/15')


class FetchError(RuntimeError):
    def __init__(self,message,*,retry_at=None):
        super().__init__(message);self.retry_at=retry_at


class PublicHTTP:
    def __init__(self,repository,evidence_dir,*,client=None,resolve_dns=True):
        self.repo=repository;self.evidence=evidence_dir;self.evidence.mkdir(parents=True,exist_ok=True)
        self.client=client or httpx.AsyncClient(timeout=25,follow_redirects=False,headers={'User-Agent':USER_AGENT},limits=httpx.Limits(max_connections=10,max_keepalive_connections=5))
        self.owned=client is None;self.resolve_dns=resolve_dns;self.locks={};self.robots={};self.robot_locks={};self.counter={}
        self.public_dns={};self.dns_locks={}

    async def close(self):
        if self.owned:await self.client.aclose()

    async def validate(self,url):
        normalized=normalize_url(url);parts=urlsplit(normalized)
        if self.resolve_dns:
            try:records=await asyncio.to_thread(socket.getaddrinfo,parts.hostname,parts.port or (443 if parts.scheme=='https' else 80),type=socket.SOCK_STREAM)
            except OSError:raise FetchError('DNS lookup failed') from None
            addresses={ipaddress.ip_address(row[4][0]) for row in records}
            if not addresses:raise FetchError('Blocked empty DNS response')
            if any(not address.is_global for address in addresses):
                if parts.scheme!='https' or parts.hostname not in REVIEWED_HOSTS or not all(address.is_global or (address.version==4 and address in TUN_ALIAS_NETWORK) for address in addresses):
                    raise FetchError('Blocked non-public destination')
                lock=self.dns_locks.setdefault(parts.hostname,asyncio.Lock())
                async with lock:
                    if parts.hostname not in self.public_dns:
                        try:
                            response=await self.client.get('https://cloudflare-dns.com/dns-query',params={'name':parts.hostname,'type':'A'},
                                headers={'Accept':'application/dns-json','User-Agent':USER_AGENT},timeout=15,follow_redirects=False)
                            if response.status_code!=200:raise ValueError()
                            data=response.json()
                            ips=[ipaddress.ip_address(answer['data']) for answer in data.get('Answer',[]) if answer.get('type') in (1,28)]
                            if data.get('Status')!=0 or not ips or not all(address.is_global for address in ips):raise ValueError()
                            self.public_dns[parts.hostname]=True
                            (self.evidence/('dns-'+parts.hostname+'.json')).write_text(json.dumps({'hostname':parts.hostname,'local_routing_aliases':[str(a) for a in addresses],
                                'verified_public_addresses':[str(a) for a in ips],'verification':'HTTPS public DNS for reviewed publisher hostname; TLS certificate verification remains enabled',
                                'verified_at':datetime.now(timezone.utc).isoformat()},indent=2),encoding='utf-8')
                        except (httpx.HTTPError,ValueError,KeyError,TypeError):raise FetchError('Public DNS verification of reviewed TUN hostname failed') from None
        return normalized

    @staticmethod
    def bucket(host):return 'arxiv.org' if host=='arxiv.org' or host.endswith('.arxiv.org') else host

    async def allowed(self,url,source):
        origin=urlsplit(url);base=f'{origin.scheme}://{origin.netloc}'
        lock=self.robot_locks.setdefault(base,asyncio.Lock())
        async with lock:
            if base not in self.robots:
                try:
                    response=await self.get(base+'/robots.txt',source,respect_robots=False,max_bytes=256000)
                    if response.status_code==404:self.robots[base]=None
                    elif response.status_code==200:
                        parser=RobotFileParser();parser.parse(response.text.splitlines());self.robots[base]=parser
                    else:raise FetchError('robots.txt unavailable; HTML/feed crawl declined')
                except FetchError:
                    self.robots[base]=False
            parser=self.robots[base]
        if parser is False:return False
        if parser is None:return True
        return parser.can_fetch(USER_AGENT,url)

    async def get(self,url,source,*,params=None,headers=None,respect_robots=None,max_bytes=4_000_000):
        if params:url=str(httpx.URL(url,params=params))
        url=await self.validate(url)
        obey=source.respect_robots if respect_robots is None else respect_robots
        for _ in range(4):
            if obey and not await self.allowed(url,source):raise FetchError('Blocked by robots policy or unavailable robots.txt')
            host=urlsplit(url).hostname;bucket=self.bucket(host)
            delay=max(source.min_request_interval,3.1 if bucket=='arxiv.org' else 0)
            robot=self.robots.get(f'{urlsplit(url).scheme}://{urlsplit(url).netloc}') if obey else None
            if isinstance(robot,RobotFileParser):
                delay=max(delay,robot.crawl_delay(USER_AGENT) or robot.crawl_delay('*') or 0)
                rate=robot.request_rate(USER_AGENT) or robot.request_rate('*')
                if rate:delay=max(delay,rate.seconds/max(1,rate.requests))
            lock=self.locks.setdefault(bucket,asyncio.Lock())
            async with lock:
                state=self.repo.limit_state(bucket);now=time.time()
                if state['blocked_until']>now:raise FetchError('Host is in provider rate-limit cooldown',retry_at=datetime.fromtimestamp(state['blocked_until'],timezone.utc))
                wait=state['last_request_at']+delay-now
                if wait>0:await asyncio.sleep(wait)
                self.repo.set_limit(bucket,last_request_at=time.time())
                try:
                    async with self.client.stream('GET',url,headers={'User-Agent':USER_AGENT,**(headers or {})},timeout=source.timeout_seconds,follow_redirects=False) as stream:
                        body=bytearray()
                        async for chunk in stream.aiter_bytes():
                            body.extend(chunk)
                            if len(body)>max_bytes:raise FetchError('Response exceeded configured size limit')
                        # aiter_bytes() already decoded transfer/content encoding.
                        decoded_headers={key:value for key,value in stream.headers.items() if key.lower() not in ('content-encoding','content-length','transfer-encoding')}
                        response=httpx.Response(stream.status_code,headers=decoded_headers,content=bytes(body),request=stream.request)
                except httpx.HTTPError as exc:raise FetchError('Network '+type(exc).__name__) from None
                index=self.counter.get(source.id,0)+1;self.counter[source.id]=index
                safe_headers={key:response.headers[key] for key in ('content-type','etag','last-modified','date','retry-after','x-ratelimit-remaining','x-ratelimit-reset','ratelimit') if key in response.headers}
                prefix=self.evidence/f'{source.id}-{index:03d}'
                prefix.with_suffix('.body').write_bytes(response.content)
                prefix.with_suffix('.json').write_text(json.dumps({'url':url,'status':response.status_code,'fetched_at':datetime.now(timezone.utc).isoformat(),
                    'headers':safe_headers,'bytes':len(response.content),'sha256':hashlib.sha256(response.content).hexdigest(),'trust_level':'untrusted_external'},ensure_ascii=False,indent=2),encoding='utf-8')
                retry_at=None
                if response.status_code in (429,503) and response.headers.get('retry-after'):
                    value=response.headers['retry-after']
                    try:retry_at=datetime.now(timezone.utc)+timedelta(seconds=max(0,float(value)))
                    except ValueError:
                        try:retry_at=parsedate_to_datetime(value)
                        except (TypeError,ValueError):pass
                if response.headers.get('x-ratelimit-remaining')=='0' and response.headers.get('x-ratelimit-reset'):
                    try:retry_at=datetime.fromtimestamp(float(response.headers['x-ratelimit-reset']),timezone.utc)
                    except (ValueError,OverflowError):pass
                if response.status_code==429 and retry_at is None:retry_at=datetime.now(timezone.utc)+timedelta(seconds=60)
                if response.headers.get('ratelimit'):
                    import re
                    limited=re.search(r'r=0\b.*?t=(\d+)',response.headers['ratelimit'])
                    if limited:retry_at=max(retry_at or datetime.now(timezone.utc),datetime.now(timezone.utc)+timedelta(seconds=int(limited[1])))
                if response.status_code==403 and retry_at is None:retry_at=datetime.now(timezone.utc)+timedelta(seconds=60)
                if retry_at:self.repo.set_limit(bucket,blocked_until=retry_at.timestamp())
            if response.status_code in (301,302,303,307,308):
                location=response.headers.get('location')
                if not location:raise FetchError('Redirect has no destination')
                url=await self.validate(urljoin(url,location));continue
            if response.status_code in (401,403,429) or response.status_code>=500:
                raise FetchError(f'HTTP {response.status_code}; no login/CAPTCHA/access-control workaround',retry_at=retry_at)
            if response.status_code not in (200,304,404):raise FetchError(f'Unexpected HTTP {response.status_code}')
            return response
        raise FetchError('Redirect limit exceeded')
