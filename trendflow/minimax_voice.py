"""Official MiniMax synchronous speech API; no retries or implicit provider fallback."""
from dataclasses import asdict
import hashlib
import json
import math
import os
import re
from pathlib import Path
from urllib.parse import urlparse
import uuid

import httpx

from .config import ROOT
from .credentials import minimax_key
from .service import save
from .voice import VoiceDirection, VoiceError, VoiceConfigurationError, VoiceBudgetError

BASE_URLS = {'cn': 'https://api.minimax.cn/v1', 'global': 'https://api.minimax.io/v1'}
MODELS = ('speech-2.8-hd', 'speech-2.8-turbo', 'speech-2.6-hd', 'speech-2.6-turbo', 'speech-02-hd', 'speech-02-turbo')
# Exact bucket returned by the authenticated official CN T2A response. Do not
# authorize arbitrary Aliyun buckets or relax the offline Codex sandbox.
SUBTITLE_STORAGE_HOSTS = {'minimax-algeng-chat-tts.oss-cn-wulanchabu.aliyuncs.com'}


def subtitle_timing(items):
    """Use only provider boundaries, never interpolate word/character timing."""
    if not isinstance(items, list) or not items:
        raise VoiceError('MiniMax returned no subtitle timing')
    normalized=[]
    for row in items:
        if not isinstance(row,dict):raise VoiceError('Invalid MiniMax subtitles')
        parts=[]
        for part in row.get('timestamped_words') or []:
            if not isinstance(part,dict):raise VoiceError('Invalid MiniMax word timing')
            # Pronunciation dictionaries can emit one event per phonetic piece,
            # each labelled with the SAME original source span (e.g. GPU).
            # Merge that span using its real outer bounds, never guessed times.
            span=(part.get('word_begin'),part.get('word_end'))
            valid_span=all(isinstance(value,int) and not isinstance(value,bool) for value in span) and span[1]>span[0]
            previous=parts[-1] if parts else None
            if valid_span and previous and span==(previous.get('word_begin'),previous.get('word_end')) and part.get('word')==previous.get('word'):
                try:
                    if not previous['time_begin']<=part['time_begin']<=part['time_end']:raise ValueError()
                    previous['time_end']=max(previous['time_end'],part['time_end'])
                except (KeyError,TypeError,ValueError):raise VoiceError('Invalid MiniMax pronunciation timing') from None
            else:parts.append(dict(part))
        normalized.append(dict(row,timestamped_words=parts))
    items=normalized
    words = []
    all_word_timing = all(isinstance(row, dict) and row.get('timestamped_words') for row in items)
    # Some responses omit punctuation from word units. Keep the provider's full
    # sentence boundary rather than assigning punctuation invented word times.
    if all_word_timing:
        canonical=lambda text:re.sub(r'\s+','',re.sub(r'<#\d+(?:\.\d+)?#>','',text))
        all_word_timing=all(canonical(''.join(w.get('word','') for w in row['timestamped_words']))
                            ==canonical(row.get('text','')) for row in items)
    for row in items:
        if not isinstance(row, dict): raise VoiceError('Invalid MiniMax subtitles')
        for part in (row['timestamped_words'] if all_word_timing else [row]):
            try:
                text = part['word' if all_word_timing else 'text']
                start, end = float(part['time_begin'])/1000, float(part['time_end'])/1000
                if not isinstance(text, str) or not text or not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start:
                    raise ValueError()
                if words and start < words[-1]['start']: raise ValueError()
            except (KeyError, TypeError, ValueError, OverflowError):
                raise VoiceError('Invalid MiniMax subtitle boundaries') from None
            words.append({'text': text, 'start': start, 'end': end})
    return words, 'minimax-word' if all_word_timing else 'minimax-sentence'


class MiniMaxProvider:
    def __init__(self, cache, voice_id=None, model=None, *, region=None, allow_paid=False, character_budget=2000, billed_character_budget=None, request_budget=None, client=None):
        path = ROOT/'minimax-settings.json'
        local = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        self.voice_id = voice_id or os.getenv('MINIMAX_VOICE_ID') or local.get('voice_id')
        self.model = model or os.getenv('MINIMAX_MODEL') or local.get('model') or 'speech-2.8-hd'
        self.region = region or os.getenv('MINIMAX_REGION') or local.get('region') or 'cn'
        if self.region not in BASE_URLS: raise VoiceConfigurationError('MiniMax region must be cn or global')
        self.base_url = BASE_URLS[self.region]
        self.client = client or httpx.Client(timeout=120, follow_redirects=False)
        self.allow_paid, self.budget, self.used = allow_paid, character_budget, 0
        self.billed_budget=billed_character_budget
        self.request_budget=request_budget
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.ledger = self.cache/'usage.jsonl'

    def check_configuration(self):
        if not minimax_key(): raise VoiceConfigurationError('Missing MINIMAX_API_KEY or secure credential entry; no request sent')
        # Official system IDs contain internal spaces, parentheses and non-ASCII characters.
        if not isinstance(self.voice_id, str) or not self.voice_id.strip() or len(self.voice_id)>256 or any(ord(c)<32 for c in self.voice_id):
            raise VoiceConfigurationError('Missing or invalid MiniMax Voice ID')
        if self.model not in MODELS: raise VoiceConfigurationError('Unsupported MiniMax speech model')
        if not self.allow_paid: raise VoiceConfigurationError('Voice synthesis requires explicit allow_paid_voice=True')

    def _request(self, path, payload, *, api_key=None):
        secret = api_key or minimax_key()
        if not secret: raise VoiceConfigurationError('Missing MINIMAX_API_KEY')
        try:
            response = self.client.post(self.base_url+path, headers={'Authorization': 'Bearer '+secret}, json=payload)
        except httpx.HTTPError:
            raise VoiceError('MiniMax network request failed; no automatic billable retry') from None
        if response.status_code != 200:
            category = {401:'authentication', 402:'balance', 403:'permission', 429:'rate limit or quota'}.get(response.status_code, 'provider')
            raise VoiceError(f'MiniMax {category} error (HTTP {response.status_code}); no provider fallback')
        try:
            data = response.json()
            code = data['base_resp']['status_code']
        except (ValueError, KeyError, TypeError):
            raise VoiceError('MiniMax returned an invalid response') from None
        if code != 0:
            category = {1001:'timeout',1002:'rate limit',1004:'authentication',1008:'balance',1039:'rate limit',2013:'parameters'}.get(code,'provider')
            # Do not echo server status_msg or response bodies; they may contain user secrets.
            safe_code = code if isinstance(code, int) else 'unknown'
            raise VoiceError(f'MiniMax {category} error (code {safe_code}); no automatic retry or provider fallback')
        return data

    def list_voices(self, *, api_key=None):
        data = self._request('/get_voice', {'voice_type':'all'}, api_key=api_key)
        return [dict(voice, category=category) for category in ('system_voice','voice_cloning','voice_generation')
                for voice in data.get(category, []) if isinstance(voice,dict) and voice.get('voice_id')]

    def quota(self):
        # No documented speech balance endpoint is assumed. Never fabricate account balance.
        return {'character_count':None, 'character_limit':None, 'source':'MiniMax balance is not exposed by this integration; local character budget enforced, inspect account console for money/free credits'}

    def _complete(self, target):
        meta = json.loads((target/'metadata.json').read_text(encoding='utf-8'))
        audio = target/'audio.mp3'
        if hashlib.sha256(audio.read_bytes()).hexdigest() != meta['sha256']:
            raise VoiceError('MiniMax audio cache checksum mismatch')
        if not meta.get('subtitle_pending') and meta.get('subtitle_timing_version')!=2 and (target/'subtitles.json').exists():
            from .prosody import clean_subtitle_units
            words,basis=subtitle_timing(json.loads((target/'subtitles.json').read_text(encoding='utf-8')))
            meta.update(words=clean_subtitle_units(words),alignment_basis=basis,subtitle_timing_version=2)
            save(target/'metadata.json',meta)
        if meta.get('subtitle_pending'):
            url = meta.get('subtitle_url', '')
            parsed = urlparse(url)
            host = parsed.hostname or ''
            if (parsed.scheme!='https' or parsed.port not in (None,443) or parsed.username or parsed.password
                    or not (host in SUBTITLE_STORAGE_HOSTS or any(host==suffix or host.endswith('.'+suffix) for suffix in ('minimax.chat','minimax.cn','minimaxi.com','minimax.io')))):
                raise VoiceError('MiniMax subtitle URL is outside approved official hosts; audio cached, no synthesis retry')
            try:
                # Signed download URL needs no account authorization. Never forward the API Key.
                with self.client.stream('GET',url,headers={'Authorization':''},follow_redirects=False) as response:
                    if response.status_code != 200: raise VoiceError('MiniMax subtitle download failed; audio cached, no synthesis retry')
                    content = bytearray()
                    for chunk in response.iter_bytes():
                        content.extend(chunk)
                        if len(content)>2_000_000: raise VoiceError('MiniMax subtitle download exceeds size limit')
                items = json.loads(content)
            except (httpx.HTTPError, ValueError):
                raise VoiceError('MiniMax subtitle download failed; audio cached, no synthesis retry') from None
            words,basis = subtitle_timing(items)
            from .prosody import clean_subtitle_units
            words=clean_subtitle_units(words)
            meta.update(words=words, alignment_basis=basis, subtitle_pending=False,subtitle_timing_version=2)
            save(target/'subtitles.json',items)
            meta.pop('subtitle_url',None)
            save(target/'metadata.json',meta)
        if not meta.get('words'): raise VoiceError('MiniMax audio cached but timestamps missing; no new synthesis sent')
        return {**meta,'audio':str(audio)}

    def payload_for(self,direction):
        if not direction.text.strip() or len(direction.text)>=10000 or not .7<=direction.pace<=1.2:
            raise VoiceConfigurationError('Invalid narration text or pace')
        from .prosody import compile_controls
        synthesis_text,controls,pronunciation=compile_controls(direction,self.model)
        payload = {'model':self.model,'text':synthesis_text,'stream':False,
                   'voice_setting':{'voice_id':self.voice_id,'speed':direction.pace,**controls},
                   'audio_setting':{'sample_rate':44100,'bitrate':128000,'format':'mp3','channel':1},
                   'language_boost':'Chinese','subtitle_enable':True,'subtitle_type':'word','output_format':'hex'}
        if pronunciation:payload['pronunciation_dict']={'tone':pronunciation}
        return payload

    def synthesize_segment(self, direction, *, regenerate=False):
        from .prosody import estimate_billable_characters
        payload=self.payload_for(direction);synthesis_text=payload['text']
        key=hashlib.sha256(json.dumps({'provider':'minimax','region':self.region,'payload':payload},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        pointer=self.cache/(key+'.json')
        target=self.cache/key
        lock=self.cache/'.budget-lock'
        try: lock.mkdir()
        except FileExistsError: raise VoiceBudgetError('MiniMax voice cache is busy') from None
        try:
            if pointer.exists():
                target=self.cache/json.loads(pointer.read_text(encoding='utf-8'))['directory']
                if not target.resolve().is_relative_to(self.cache.resolve()): raise VoiceError('Cache path escapes root')
            if target.is_dir() and not regenerate:
                return {**self._complete(target),'cache_hit':True}
            self.check_configuration()
            entries=[json.loads(line) for line in self.ledger.read_text(encoding='utf-8').splitlines()] if self.ledger.exists() else []
            reservations=[entry for entry in entries if entry['state']=='reserved']
            if self.request_budget is not None and len(reservations)>=self.request_budget:
                raise VoiceBudgetError('Authorized MiniMax synthesis request limit reached')
            if not regenerate and any(entry.get('payload_hash')==key for entry in reservations):
                raise VoiceBudgetError('An earlier request for this payload has unresolved usage; no automatic billable retry')
            if sum(e['characters'] for e in entries if e['state']=='reserved')+len(synthesis_text)>self.budget:
                raise VoiceBudgetError('Local MiniMax character budget exceeded')
            estimated=estimate_billable_characters(synthesis_text)
            if self.billed_budget is not None and sum(e.get('estimated_billable_characters',e['characters']*2) for e in entries if e['state']=='reserved')+estimated>self.billed_budget:
                raise VoiceBudgetError('Authorized MiniMax billable-character budget exceeded')
            request_id=uuid.uuid4().hex
            with self.ledger.open('a',encoding='utf-8') as file:
                file.write(json.dumps({'state':'reserved','request_id':request_id,'payload_hash':key,'characters':len(synthesis_text),'estimated_billable_characters':estimated})+'\n')
            data=self._request('/t2a_v2',payload)
            audio=bytes.fromhex(data['data']['audio'])
            if not audio or data['data'].get('status') != 2: raise VoiceError('MiniMax returned no completed audio')
            if target.exists(): target=self.cache/(key+'-'+request_id)
            target.mkdir()
            (target/'audio.mp3').write_bytes(audio)
            info=data.get('extra_info') or {}
            meta={'provider':'minimax','voice_id':self.voice_id,'model':self.model,'region':self.region,
                  'text':direction.text,'synthesis_text':synthesis_text,'direction':asdict(direction),'sha256':hashlib.sha256(audio).hexdigest(),
                  'request_id':request_id,'provider_request_id':data.get('trace_id'),
                  'requested_characters':len(synthesis_text),'original_characters':len(direction.text),'billed_characters':info.get('usage_characters'),
                  'billed_voice_count':info.get('usage_voice_count'), 'provider_audio_length_ms':info.get('audio_length'),
                  'subtitle_pending':True,'subtitle_url':data['data'].get('subtitle_file')}
            save(target/'metadata.json',meta)
            save(pointer,{'directory':target.name})
            self.used+=len(direction.text)
            return {**self._complete(target),'cache_hit':False}
        except (ValueError, KeyError, TypeError):
            raise VoiceError('MiniMax returned an invalid response; reservation retained, no billable retry') from None
        finally:
            lock.rmdir()

    def preview(self, text):
        return self.synthesize_segment(VoiceDirection(text))

    def regenerate_segment(self, direction):
        return self.synthesize_segment(direction,regenerate=True)
