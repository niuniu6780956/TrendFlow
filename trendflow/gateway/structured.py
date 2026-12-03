"""Strict Gemini-only JSON fence compatibility; Schema validation stays mandatory."""
import json
import math
import re


def gemini_json(text):
    if not isinstance(text,str) or len(text.encode('utf-8'))>1_000_000:
        raise ValueError('Invalid or oversized structured response')
    content=text.strip()
    if content.startswith('```'):
        match=re.fullmatch(r'```json[ \t]*\r?\n(.*?)\r?\n```',content,re.IGNORECASE|re.DOTALL)
        if not match:raise ValueError('A single complete JSON fence is required')
        content=match.group(1)
    def object_pairs(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate JSON key')
            result[key]=value
        return result
    def constant(_):raise ValueError('Non-finite JSON number')
    def number(value):
        parsed=float(value)
        if not math.isfinite(parsed):raise ValueError('Non-finite JSON number')
        return parsed
    return json.loads(content,object_pairs_hook=object_pairs,parse_constant=constant,parse_float=number)
