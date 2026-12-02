"""Independent wire formats and parsers, with explicit unsupported capability errors."""
import copy
import json
import math
from .types import Result, ModelEvent
from .security import GatewayError

PARAMETERS = {
    'chat': {'top_p', 'seed', 'stop', 'presence_penalty', 'frequency_penalty', 'reasoning_effort'},
    'responses': {'top_p', 'reasoning', 'store'},
    'anthropic': {'top_p', 'top_k', 'stop_sequences', 'thinking'},
    'gemini': {'topP', 'topK', 'stopSequences', 'thinkingConfig'},
    'custom': set(),
}
SUPPORT = {
    'chat': {'text', 'stream', 'multi_turn', 'system', 'json', 'json_schema', 'tools', 'images', 'audio', 'reasoning'},
    'responses': {'text', 'stream', 'multi_turn', 'system', 'json', 'json_schema', 'tools', 'images', 'files', 'reasoning'},
    'anthropic': {'text', 'stream', 'multi_turn', 'system', 'tools', 'images', 'files', 'reasoning'},
    'gemini': {'text', 'stream', 'multi_turn', 'system', 'json', 'json_schema', 'tools', 'images', 'audio', 'video', 'files', 'reasoning'},
    'custom': {'text'},
}


def require(protocol, capability):
    if capability not in SUPPORT[protocol]: raise GatewayError('capability_unsupported:' + capability)


def media_kinds(value):
    kinds = set()
    if isinstance(value, dict):
        kind = value.get('type', '')
        mime = value.get('mimeType', value.get('mime_type', ''))
        if kind in ('image', 'image_url', 'input_image'): kinds.add('images')
        if kind in ('input_audio', 'audio'): kinds.add('audio')
        if kind in ('video', 'video_url'): kinds.add('video')
        if kind in ('file', 'input_file', 'document'): kinds.add('files')
        for prefix, cap in (('image/', 'images'), ('audio/', 'audio'), ('video/', 'video')):
            if mime.startswith(prefix): kinds.add(cap)
        if mime and not mime.startswith(('image/', 'audio/', 'video/')): kinds.add('files')
        for v in value.values(): kinds |= media_kinds(v)
    elif isinstance(value, list):
        for v in value: kinds |= media_kinds(v)
    return kinds


def payload(protocol, model, request, defaults=None, custom=None):
    r = request; messages = copy.deepcopy(r.messages)
    params = dict(defaults or {}, **r.parameters)
    if set(params) - PARAMETERS[protocol]: raise GatewayError('parameter_not_allowed')
    allowed_blocks = {'chat': {'text', 'image_url', 'input_audio'},
                      'responses': {'text', 'input_text', 'input_image', 'input_file', 'output_text'},
                      'anthropic': {'text', 'image', 'document', 'tool_use', 'tool_result', 'thinking', 'redacted_thinking'}}
    for message in messages:
        if isinstance(message.get('content'), list):
            for block in message['content']:
                if not isinstance(block, dict): raise GatewayError('invalid_content_block')
                if protocol in allowed_blocks and block.get('type') not in allowed_blocks[protocol]:
                    raise GatewayError('foreign_protocol_content_block')
                if protocol == 'gemini' and not (set(block) & {'text', 'inlineData', 'fileData', 'functionCall', 'functionResponse', 'type'}):
                    raise GatewayError('foreign_protocol_content_block')
    for cap in media_kinds(messages): require(protocol, cap)
    if r.tools: require(protocol, 'tools')
    if protocol == 'chat':
        if r.system: messages.insert(0, {'role': 'system', 'content': r.system})
        out = dict(model=model, messages=messages, max_completion_tokens=r.max_tokens, **params)
        if r.tools: out['tools'] = r.tools
        if r.schema_: out['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'result', 'schema': r.schema_, 'strict': True}}
    elif protocol == 'responses':
        items = []
        for msg in messages:
            if msg['role'] == 'tool':
                items.append({'type': 'function_call_output', 'call_id': msg['tool_call_id'], 'output': msg['content']}); continue
            for call in msg.get('tool_calls', []):
                items.append({'type': 'function_call', 'call_id': call['id'], **call['function']})
            if msg.get('content') is not None:
                content = msg['content']
                if isinstance(content, list):
                    content = [dict(b, type=('output_text' if msg['role'] == 'assistant' else 'input_text') if b.get('type') == 'text' else b.get('type')) for b in content]
                items.append({'role': msg['role'], 'content': content})
        out = dict(model=model, input=items, max_output_tokens=r.max_tokens, **params)
        if r.system: out['instructions'] = r.system
        if r.tools: out['tools'] = [dict(type='function', **t['function']) for t in r.tools]
        if r.schema_: out['text'] = {'format': {'type': 'json_schema', 'name': 'result', 'schema': r.schema_, 'strict': True}}
    elif protocol == 'anthropic':
        converted = []
        for msg in messages:
            role = msg['role']; content = msg.get('content') or []
            if role == 'system': raise GatewayError('use_top_level_system')
            if role == 'tool':
                converted.append({'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': msg['tool_call_id'], 'content': content}]}); continue
            if msg.get('tool_calls'):
                content = ([{'type': 'text', 'text': content}] if isinstance(content, str) and content else list(content))
                for call in msg['tool_calls']:
                    content.append({'type': 'tool_use', 'id': call['id'], 'name': call['function']['name'], 'input': json.loads(call['function']['arguments'])})
            converted.append({'role': role, 'content': content})
        out = dict(model=model, messages=converted, max_tokens=r.max_tokens, **params)
        if r.system: out['system'] = r.system
        if r.tools: out['tools'] = [{'name': t['function']['name'], 'description': t['function'].get('description', ''), 'input_schema': t['function']['parameters']} for t in r.tools]
        if r.schema_: raise GatewayError('native_schema_unsupported_use_explicit_prompt_json')
    elif protocol == 'gemini':
        contents = []
        for msg in messages:
            if msg['role'] == 'system': raise GatewayError('use_top_level_system')
            if msg['role'] == 'tool':
                parts = [{'functionResponse': {'name': msg.get('name', msg['tool_call_id']), 'response': {'result': msg['content']}}}]
            else:
                content = msg.get('content') or []
                parts = [{'text': content}] if isinstance(content, str) else [({'text': b['text']} if b.get('type') == 'text' else b) for b in content]
                for call in msg.get('tool_calls', []):
                    parts.append({'functionCall': {'name': call['function']['name'], 'args': json.loads(call['function']['arguments'])}})
            contents.append({'role': 'model' if msg['role'] == 'assistant' else 'user', 'parts': parts})
        generation = dict(maxOutputTokens=r.max_tokens, **params)
        if r.temperature is not None: generation['temperature'] = r.temperature
        if r.schema_: generation.update(responseMimeType='application/json', responseJsonSchema=r.schema_)
        out = {'contents': contents, 'generationConfig': generation}
        if r.system: out['systemInstruction'] = {'parts': [{'text': r.system}]} if isinstance(r.system, str) else {'parts': r.system}
        if r.tools: out['tools'] = [{'functionDeclarations': [t['function'] for t in r.tools]}]
    else:
        cfg = custom or {}
        if set(cfg) - {'request_fields', 'response_text_path', 'discovery_list_path', 'discovery_id_field'}: raise GatewayError('custom_mapping_not_supported')
        fields = cfg.get('request_fields', {'model': 'model', 'messages': 'messages', 'max_tokens': 'max_tokens'})
        source = {'model': model, 'messages': messages, 'max_tokens': r.max_tokens, 'system': r.system}
        if r.tools or r.schema_ or media_kinds(messages): raise GatewayError('custom_capability_unsupported')
        if set(fields) - source.keys() or any(not isinstance(v, str) or not v.isidentifier() for v in fields.values()): raise GatewayError('invalid_custom_mapping')
        out = {dest: source[src] for src, dest in fields.items()}
    if r.temperature is not None and protocol not in ('gemini', 'custom'): out['temperature'] = r.temperature
    return out


def usage(raw, protocol):
    raw = raw if isinstance(raw,dict) else {}
    if protocol == 'gemini':
        names = ('promptTokenCount', 'candidatesTokenCount', 'cachedContentTokenCount')
    elif protocol == 'chat': names = ('prompt_tokens', 'completion_tokens', None)
    else: names = ('input_tokens', 'output_tokens', 'cache_read_input_tokens')
    details=raw.get('prompt_tokens_details') or {}
    cached = raw.get(names[2]) if names[2] else details.get('cached_tokens') if isinstance(details,dict) else None
    if protocol == 'responses':
        details=raw.get('input_tokens_details') or {}
        cached = details.get('cached_tokens') if isinstance(details,dict) else None
    def count(value):
        return value if isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and value>=0 else None
    return {'input_tokens': count(raw.get(names[0])), 'output_tokens': count(raw.get(names[1])), 'cached_tokens': count(cached),
            'cache_creation_tokens': count(raw.get('cache_creation_input_tokens')), 'cost': None}


def incomplete(protocol,data,reason):
    error=GatewayError('incomplete_response')
    permitted={'length','max_tokens','max_output_tokens','content_filter','MAX_TOKENS','SAFETY','incomplete','failed','cancelled','refusal'}
    error.diagnostic['finish_reason']=reason if isinstance(reason,str) and reason in permitted else 'unknown'
    error.usage=usage(data.get('usageMetadata') if protocol=='gemini' else data.get('usage'),protocol)
    return error


def at_path(value, path):
    if not isinstance(path, str) or len(path) > 200: raise GatewayError('invalid_custom_mapping')
    for key in path.split('.'):
        value = value[int(key)] if isinstance(value, list) and key.isdigit() else value[key]
    return value


def parse(protocol, data, custom=None):
    if data.get('error'):
        if 'no available accounts' in json.dumps(data['error']).lower(): raise GatewayError('upstream_no_available_accounts')
        raise GatewayError('provider_error')
    result = Result()
    if protocol == 'chat':
        c = data['choices'][0]
        if c.get('finish_reason') not in ('stop', 'tool_calls', 'function_call'): raise incomplete(protocol,data,c.get('finish_reason'))
        m = c['message']; result.text = m.get('content') or ''; result.tools = m.get('tool_calls') or []
        result.usage = usage(data.get('usage'), protocol)
    elif protocol == 'responses':
        if data.get('status') != 'completed': raise incomplete(protocol,data,(data.get('incomplete_details') or {}).get('reason',data.get('status')))
        for item in data.get('output', []):
            if item['type'] == 'message': result.text += ''.join(x.get('text', '') for x in item.get('content', []) if x['type'] == 'output_text')
            elif item['type'] == 'function_call': result.tools.append(item)
        result.usage = usage(data.get('usage'), protocol)
    elif protocol == 'anthropic':
        if data.get('stop_reason') not in ('end_turn', 'tool_use', 'stop_sequence'): raise incomplete(protocol,data,data.get('stop_reason'))
        for block in data['content']:
            if block['type'] == 'text': result.text += block['text']
            elif block['type'] == 'tool_use': result.tools.append(block)
        result.usage = usage(data.get('usage'), protocol)
    elif protocol == 'gemini':
        c = data['candidates'][0]
        if c.get('finishReason') != 'STOP': raise incomplete(protocol,data,c.get('finishReason'))
        for part in c.get('content', {}).get('parts', []):
            if 'text' in part and not part.get('thought'): result.text += part['text']
            if 'functionCall' in part: result.tools.append(part['functionCall'])
        result.usage = usage(data.get('usageMetadata'), protocol)
    else:
        result.text = at_path(data, (custom or {}).get('response_text_path', 'text'))
        if not isinstance(result.text, str): raise GatewayError('invalid_custom_response')
        result.usage = usage({}, protocol)
    for tool in result.tools:
        if protocol == 'chat': args = json.loads(tool['function']['arguments'])
        elif protocol == 'responses': args = json.loads(tool['arguments'])
        elif protocol == 'anthropic': args = tool['input']
        else: args = tool['args']
        if not isinstance(args, dict): raise GatewayError('invalid_tool_arguments')
    return result


async def sse(response):
    """httpx incremental UTF-8/line decoder handles arbitrary network chunk boundaries."""
    data = []; event = ''; size = 0
    async for line in response.aiter_lines():
        if not line:
            if data:
                yield event, '\n'.join(data)
            data = []; event = ''; size = 0
        elif line.startswith('data:'):
            value = line[5:].lstrip(' '); size += len(value)
            if size > 4_000_000: raise GatewayError('stream_event_too_large')
            data.append(value)
        elif line.startswith('event:'): event = line[6:].strip()
    # An unterminated SSE frame cannot be treated as a successful terminal frame.
    if data: raise GatewayError('stream_interrupted')


class StreamParser:
    def __init__(self, protocol):
        self.p = protocol; self.done = False; self.finished = False; self.calls = {}; self.tokens = {}; self.reason = None

    def feed(self, event, data):
        p = self.p; events = []
        def emit(kind, value=None): events.append(ModelEvent(type=kind, data=value))
        if data == '[DONE]':
            if p != 'chat' or not self.finished: raise GatewayError('stream_interrupted')
            self.done = True; emit('completed'); return events
        d = json.loads(data)
        if d.get('error') or event == 'error' or d.get('type') == 'error': raise GatewayError('provider_stream_error')
        if p == 'chat':
            if d.get('usage'): emit('usage', usage(d['usage'], p))
            for c in d.get('choices', []):
                if c.get('index', 0) != 0: continue
                delta = c.get('delta', {})
                if delta.get('content'): emit('text_delta', delta['content'])
                for call in delta.get('tool_calls', []):
                    key = call['index']; acc = self.calls.setdefault(key, {'id': '', 'name': '', 'arguments': ''})
                    acc['id'] += call.get('id', ''); acc['name'] += call.get('function', {}).get('name', '')
                    args = call.get('function', {}).get('arguments', ''); acc['arguments'] += args
                    emit('tool_call_delta', {'index': key, **call})
                if c.get('finish_reason'):
                    if c['finish_reason'] not in ('stop', 'tool_calls', 'function_call'): raise GatewayError('incomplete_response')
                    self.finished = True
                    for acc in self.calls.values():
                        json.loads(acc['arguments']); emit('tool_call_completed', acc)
        elif p == 'responses':
            t = d.get('type', event)
            if t == 'response.output_text.delta': emit('text_delta', d['delta'])
            elif t == 'response.function_call_arguments.delta': emit('tool_call_delta', d)
            elif t == 'response.output_item.done' and d['item']['type'] == 'function_call':
                json.loads(d['item']['arguments']); emit('tool_call_completed', d['item'])
            elif t == 'response.completed':
                if d.get('response', {}).get('status') != 'completed': raise GatewayError('incomplete_response')
                emit('usage', usage(d['response'].get('usage'), p)); self.done = True; emit('completed')
            elif t in ('response.failed', 'response.incomplete'): raise GatewayError('incomplete_response')
        elif p == 'anthropic':
            t = d.get('type', event)
            if t == 'message_start': self.tokens.update(d['message'].get('usage', {}))
            elif t == 'content_block_start' and d['content_block']['type'] == 'tool_use':
                self.calls[d['index']] = dict(d['content_block'], arguments='')
            elif t == 'content_block_delta':
                delta = d['delta']
                if delta['type'] == 'text_delta': emit('text_delta', delta['text'])
                elif delta['type'] == 'input_json_delta':
                    self.calls[d['index']]['arguments'] += delta['partial_json']; emit('tool_call_delta', d)
            elif t == 'content_block_stop' and d['index'] in self.calls:
                acc = self.calls[d['index']]; acc['input'] = json.loads(acc.pop('arguments') or '{}'); emit('tool_call_completed', acc)
            elif t == 'message_delta':
                self.tokens.update(d.get('usage', {})); self.reason = d['delta'].get('stop_reason')
            elif t == 'message_stop':
                if self.reason not in ('end_turn', 'tool_use', 'stop_sequence'): raise GatewayError('incomplete_response')
                emit('usage', usage(self.tokens, p)); self.done = True; emit('completed')
        elif p == 'gemini':
            if d.get('usageMetadata'): emit('usage', usage(d['usageMetadata'], p))
            for c in d.get('candidates', []):
                if c.get('index', 0) != 0: continue
                for part in c.get('content', {}).get('parts', []):
                    if 'text' in part and not part.get('thought'): emit('text_delta', part['text'])
                    if 'functionCall' in part: emit('tool_call_completed', part['functionCall'])
                if c.get('finishReason'):
                    if c['finishReason'] != 'STOP': raise GatewayError('incomplete_response')
                    self.finished = True
        else: raise GatewayError('custom_stream_unsupported')
        return events

    def finish(self):
        if self.p == 'gemini' and self.finished:
            self.done = True
            return [ModelEvent(type='completed')]
        if not self.done: raise GatewayError('stream_interrupted')
        return []
