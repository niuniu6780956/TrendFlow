"""Semantic Chinese captions anchored only to verified original character timing."""
import json,re
from pathlib import Path
from .service import save
from .voice import VoiceError

def srt_time(seconds):
    ms=round(seconds*1000);hours,ms=divmod(ms,3600000);minutes,ms=divmod(ms,60000);secs,ms=divmod(ms,1000)
    return f'{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}'

def semantic_captions(captions,*,max_characters=18):
    """Join complete clauses using original boundaries; never interpolate timing."""
    output=[];pending=[]
    def flush():
        if pending:
            output.append({'id':len(output)+1,'text':''.join(c['text'] for c in pending),'start':pending[0]['start'],'end':pending[-1]['end'],
                'timing_source':pending[0]['timing_source'],'original_caption_ids':[c['id'] for c in pending],'phrasing':'Complete sentence where it fits; otherwise complete natural clauses'})
            pending.clear()
    for caption in captions:
        if pending and sum(len(c['text']) for c in pending)+len(caption['text'])>max_characters:flush()
        pending.append(caption)
        if re.search('[。！？；]$',caption['text']):flush()
    flush();return output


def build_captions(workspace,*,semantic=False):
    p=Path(workspace);manifest=json.loads((p/'narration/timeline.json').read_text(encoding='utf8'))
    captions=[]
    for segment in manifest['segments']:
        original=segment['text'];timestamps=segment['timestamps']
        aligned=''.join(c['text'] for c in timestamps)
        basis=segment.get('alignment_basis','')
        if basis in ('minimax-word','minimax-sentence'):
            if re.sub(r'\s+','',aligned)!=re.sub(r'\s+','',original):
                raise VoiceError('MiniMax subtitle text differs from narration; do not invent original-text timing')
            # Preserve actual sentence or word units; never invent character offsets/timing.
            group=[]
            for unit in timestamps:
                if unit['start']<segment['start'] or unit['end']>segment['end']+.1 or unit['end']<unit['start']:
                    raise VoiceError('MiniMax caption timing exceeds actual audio')
                group.append(unit)
                if basis=='minimax-sentence' or re.search('[，。！？；：]',unit['text']) or sum(len(x['text']) for x in group)>=22:
                    captions.append({'id':len(captions)+1,'text':''.join(x['text'] for x in group).strip(),'start':group[0]['start'],'end':group[-1]['end'],'timing_source':basis+' provider boundaries'})
                    group=[]
            if group:captions.append({'id':len(captions)+1,'text':''.join(x['text'] for x in group).strip(),'start':group[0]['start'],'end':group[-1]['end'],'timing_source':basis+' provider boundaries'})
            continue
        if segment.get('alignment_basis')!='original' or aligned!=original or any(len(c['text'])!=1 for c in timestamps):
            raise VoiceError('Subtitle generation requires exact original character alignment; normalized phonetic timing is insufficient')
        for match in re.finditer(r'[^，。！？；：]+[，。！？；：]*',original):
            start,end=match.span()
            while start<end and original[start].isspace():start+=1
            while end>start and original[end-1].isspace():end-=1
            if start==end:continue
            captions.append({'id':len(captions)+1,'text':original[start:end],
                'start':timestamps[start]['start'],'end':timestamps[end-1]['end'],
                'character_start':start,'character_end':end,'timing_source':'ElevenLabs original character timestamps'})
    if not captions:raise VoiceError('No verified captions')
    if semantic:captions=semantic_captions(captions)
    save(p/'narration/captions.json',{'source':sorted(set(c['timing_source'] for c in captions)),'captions':captions})
    from .prosody import attach_captions
    attach_captions(p,captions)
    (p/'narration/captions.srt').write_text('\n\n'.join(f"{c['id']}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}" for c in captions)+'\n',encoding='utf8')
    return captions
