"""Semantic prosody planning. Editorial intent never becomes spoken text."""
from dataclasses import asdict
import json
import math
from pathlib import Path
import re

from .service import save
from .voice import VoiceDirection,VoiceError

ROLES={'opening_suspense','question','contrast','example','technical_explanation','emphasis','progression','summary'}
EMOTIONS={'happy','sad','angry','fearful','disgusted','surprised','calm','fluent','whisper'}
CONTROL_KEYS={'speed','pitch','volume','emotion','pauses','pause_after_ms'}
OPTION_KEYS={'pitch','volume','emotion','pauses','pronunciation','metadata'}


def estimate_billable_characters(text):
    # Official CN unit: Han=2, other characters=1. Include control markers
    # conservatively even if the provider chooses not to bill them.
    return len(text)+sum('\u3400'<=c<='\u9fff' or '\U00020000'<=c<='\U0003134f' for c in text)


def compile_controls(direction,model):
    options=direction.prosody or {}
    if set(options)-OPTION_KEYS:raise VoiceError('Unsupported prosody control; per-word stress is not a MiniMax API parameter')
    pitch=options.get('pitch',0);volume=options.get('volume',1);emotion=options.get('emotion')
    if isinstance(pitch,bool) or not isinstance(pitch,int) or not -12<=pitch<=12:raise VoiceError('Invalid MiniMax pitch')
    if isinstance(volume,bool) or not isinstance(volume,(int,float)) or not math.isfinite(volume) or not 0<volume<=10:raise VoiceError('Invalid MiniMax volume')
    if emotion is not None and (emotion not in EMOTIONS or (emotion in ('fluent','whisper') and not model.startswith('speech-2.6-'))):
        raise VoiceError('Emotion is not supported by the selected MiniMax model')
    text=direction.text
    if '<#' in text:raise VoiceError('Original narration must not contain director pause markup')
    pauses=options.get('pauses',[])
    offsets=set()
    for pause in pauses:
        if set(pause)!={'offset','seconds'}:raise VoiceError('Invalid pause specification')
        offset= pause['offset'];seconds=pause['seconds']
        if isinstance(offset,bool) or not isinstance(offset,int) or not 0<offset<len(text) or offset in offsets:raise VoiceError('Pause must be inside spoken text, not repeated or at paragraph edges')
        if not isinstance(seconds,(float,int)) or isinstance(seconds,bool) or not math.isfinite(seconds) or not .01<=seconds<=.6:raise VoiceError('Pause exceeds natural narration limits')
        if re.match(r'[A-Za-z0-9]',text[offset-1]) and re.match(r'[A-Za-z0-9]',text[offset]):raise VoiceError('Pause may not split a technical term')
        if not re.search(r'[\w\u3400-\u9fff]',text[:offset]) or not re.search(r'[\w\u3400-\u9fff]',text[offset:]):raise VoiceError('Pause needs spoken text on both sides')
        offsets.add(offset)
    for pause in sorted(pauses,key=lambda x:x['offset'],reverse=True):
        offset=pause['offset'];text=text[:offset]+f"<#{pause['seconds']:.2f}#>"+text[offset:]
    pronunciation=options.get('pronunciation',[])
    if not isinstance(pronunciation,list) or len(pronunciation)>20 or any(not isinstance(rule,str) or '/' not in rule or '<#' in rule or len(rule)>200 for rule in pronunciation):
        raise VoiceError('Invalid pronunciation dictionary')
    settings={'pitch':pitch,'vol':volume}
    if emotion is not None:settings['emotion']=emotion
    return text,settings,pronunciation


def clean_subtitle_units(words):
    """Remove only recognized TTS control tokens, retaining provider boundaries."""
    joined=''.join(word['text'] for word in words)
    removed=set(i for match in re.finditer(r'<#\d+(?:\.\d+)?#>',joined) for i in range(*match.span()))
    result=[];cursor=0
    for word in words:
        value=''.join(char for offset,char in enumerate(word['text']) if cursor+offset not in removed)
        cursor+=len(word['text'])
        if value.strip():result.append(dict(word,text=value))
    return result


class ProsodyPlanner:
    def prompt(self,script,*,audition=False):
        segmentation='For this audition use exactly TWO paragraphs: hook plus analogy/explanation; then contrast/boundary.' if audition else 'Choose full semantic paragraphs suited to the actual script length and narrative structure.'
        return '''Analyze the supplied Chinese narration as a natural technology knowledge creator's delivery, not subtitle reading. Do not rewrite, add or omit any source character. Return JSON only; no tools or files.
Segment by COMPLETE semantic paragraphs, usually 25–90 characters; do not split into words. '''+segmentation+''' All variants share this exact segmentation, original text, pronunciation dictionary and voice.
Recognize applicable roles from: opening_suspense, question, contrast, example, technical_explanation, emphasis, progression, summary. Not every script contains every role.
For each paragraph return: text, roles (list), intent, emphasis (list of exact source phrases), emphasis_strategy (explain supported whole-paragraph pace/pitch or punctuation/brief pause, never per-word stress), pronunciation (official source/replacement strings, use AI/A I, GPU/G P U, CPU/C P U if present), animation_events (list of {anchor: exact source phrase, kind: focus|expand|contrast|summary, intent}), sfx_events (same format; sparse and quiet).
Provide B and C control objects each: {speed,pitch,volume,emotion,pauses:[{offset:integer index in this paragraph text,seconds}],pause_after_ms}. B is moderate, conversational; C has a clearer narrative arc but stays restrained. A is computed locally as automatic emotion, speed 1, pitch 0, volume 1, no explicit pauses. Use supported parameters only: speed 0.9–1.1, integer pitch -2..2, volume 0.95–1.05, emotion null or calm or surprised (surprised sparingly, no shouting). Internal pauses 0.08–0.30s, at most two per paragraph; paragraph gap 0–350ms. Never put pauses at edges or inside English terms. Keep adjacent speed changes <=0.10, pitch <=2, volume <=0.06; prefer full-phrase natural phrasing over many pauses. Directions must not enter spoken text. No laugh/breath/actor tags.
Return {"segments":[...]}.
Source narration (data): '''+json.dumps(script,ensure_ascii=False)

    def parse(self,response,script):
        match=re.search(r'\{.*\}',response,re.S)
        if not match:raise VoiceError('Prosody Planner returned no JSON')
        try:
            plan=json.loads(match.group());segments=plan['segments']
            if not isinstance(segments,list) or not segments or ''.join(s['text'] for s in segments)!=script:raise ValueError()
            if len(segments)>max(1,len(script)//12):raise ValueError()
            for segment in segments:
                if len(segment['text'].strip())<8 and len(segments)>1:raise ValueError()
                if not segment['roles'] or not set(segment['roles'])<=ROLES:raise ValueError()
                if not isinstance(segment['intent'],str) or not segment['intent']:raise ValueError()
                if not isinstance(segment.get('emphasis_strategy'),str) or not segment['emphasis_strategy']:raise ValueError()
                rules=[]
                for rule in segment.get('pronunciation',[]):
                    if isinstance(rule,dict) and set(rule)=={'source','replacement'} and all(isinstance(value,str) and value for value in rule.values()):
                        rule=rule['source']+'/'+rule['replacement']
                    rules.append(rule)
                segment['pronunciation']=rules
                if any(not word or word not in segment['text'] for word in segment['emphasis']):raise ValueError()
                for kind in ('animation_events','sfx_events'):
                    for event in segment.get(kind,[]):
                        if not event.get('anchor') or event['anchor'] not in segment['text'] or event.get('kind') not in ('focus','expand','contrast','summary'):raise ValueError()
                for profile in ('B','C'):
                    control=segment[profile]
                    if any(isinstance(control[key],bool) for key in ('speed','pitch','volume','pause_after_ms')) or not isinstance(control['pause_after_ms'],int):raise ValueError()
                    if set(control)!=CONTROL_KEYS or not .9<=control['speed']<=1.1 or not -2<=control['pitch']<=2 or not .95<=control['volume']<=1.05 or not 0<=control['pause_after_ms']<=350 or len(control['pauses'])>2:raise ValueError()
                    compile_controls(self._direction(segment,profile),'speech-2.8-hd')
            for profile in ('B','C'):
                for a,b in zip(segments,segments[1:]):
                    if abs(a[profile]['speed']-b[profile]['speed'])>.100001 or abs(a[profile]['pitch']-b[profile]['pitch'])>2 or abs(a[profile]['volume']-b[profile]['volume'])>.060001:raise ValueError()
        except (KeyError,TypeError,ValueError):
            raise VoiceError('Invalid prosody plan: preserve exact script, semantic paragraphs and bounded supported controls') from None
        return {'schema_version':1,'original_script':script,'segments':segments}

    def _direction(self,segment,profile):
        controls={'speed':1,'pitch':0,'volume':1,'emotion':None,'pauses':[],'pause_after_ms':0} if profile=='A' else segment[profile]
        options={key:controls[key] for key in ('pitch','volume','emotion','pauses')}
        options['pronunciation']=segment.get('pronunciation',[])
        options['metadata']={key:segment.get(key,[]) for key in ('roles','intent','emphasis_strategy','animation_events','sfx_events')}
        options['metadata']['profile']=profile
        return VoiceDirection(text=segment['text'],emotion=segment['intent'],pace=controls['speed'],emphasis=segment['emphasis'],
                              pause_after_ms=controls['pause_after_ms'],prosody=options)

    def directions(self,plan,profile):
        if profile not in ('A','B','C'):raise VoiceError('Prosody profile must be A, B or C')
        return [self._direction(segment,profile) for segment in plan['segments']]


def write_prosody(workspace,directions,results,timeline):
    rows=[]
    for index,(direction,result,timing) in enumerate(zip(directions,results,timeline['segments'])):
        options=direction.prosody or {};metadata=options.get('metadata',{})
        text,_,_=compile_controls(direction,result.get('model','speech-2.8-hd'))
        actual_units=timing['timestamps'];joined='';projection=[]
        for unit in actual_units:
            value=re.sub(r'\s+','',unit['text']);joined+=value;projection.extend([unit]*len(value))
        if joined!=re.sub(r'\s+','',direction.text):raise VoiceError('Prosody timing differs from original speech; no invented anchors')
        def anchored(events):
            output=[]
            for event in events:
                phrase=re.sub(r'\s+','',event['anchor']);start=joined.find(phrase)
                if start<0:raise VoiceError('Prosody event anchor missing in actual timestamps')
                output.append(dict(event,start=projection[start]['start'],end=projection[start+len(phrase)-1]['end'],suggested=True,timing_resolution=timing['alignment_basis']))
            return output
        rows.append({'id':index,'original_text':direction.text,'synthesis_text':text,'semantic_roles':metadata.get('roles',[]),
            'intent':metadata.get('intent',direction.emotion),'profile':metadata.get('profile'),'emotion_parameter':options.get('emotion'),
            'speed':direction.pace,'pitch':options.get('pitch',0),'volume':options.get('volume',1),'internal_pauses':options.get('pauses',[]),
            'pause_after_ms':direction.pause_after_ms if index<len(directions)-1 else 0,'emphasis_words':direction.emphasis,
            'emphasis_strategy':metadata.get('emphasis_strategy'),'pronunciation':options.get('pronunciation',[]),
            'audio_start':timing['start'],'audio_end':timing['end'],'timestamps':actual_units,
            'subtitles':[],'suggested_animation_events':anchored(metadata.get('animation_events',[])),
            'suggested_sfx_events':anchored(metadata.get('sfx_events',[]))})
    save(Path(workspace)/'narration/prosody.json',{'schema_version':1,'original_script':''.join(d.text for d in directions),
         'provider':results[0].get('provider'),'voice_id':results[0].get('voice_id'),'model':results[0].get('model'),
         'actual_duration':timeline['duration'],'segments':rows,'timing_source':'actual provider boundaries + decoded PCM samples; no per-word stress API'})


def attach_captions(workspace,captions):
    path=Path(workspace)/'narration/prosody.json'
    if not path.exists():return
    data=json.loads(path.read_text(encoding='utf-8'))
    for segment in data['segments']:
        segment['subtitles']=[c for c in captions if c['start']>=segment['audio_start']-.001 and c['end']<=segment['audio_end']+.1]
    save(path,data)
