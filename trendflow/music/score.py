"""A bounded score data adapter, not a new synthesizer or fixed arrangement."""
import json,math,re
from pathlib import Path
from ..service import save

NATIVE={'kick','snare','hat','rim','shaker','bass','sub','pad','keys','organ','pluck','mallet','lead','bell','click','tick','pop','blip','whoosh','swipe','ambience','impact','boom','riser','downlifter'}
TONE={'Synth','FMSynth','AMSynth','MonoSynth','MembraneSynth','MetalSynth'}
PARAMS={'cutoff','decay','attack','release','bright','damp','material','wave','tone','open','harm','sub','index','ratio','drive','kind','amount','peak','seed','noise','voices','cents','vibrato','size','from','to'}

def validate_score(score,duration):
    if score.get('engine') not in ('native','tone'):raise ValueError('Unknown score engine')
    if not isinstance(score.get('bpm'),(int,float)) or not math.isfinite(score['bpm']) or not 40<=score['bpm']<=180:raise ValueError('Score BPM must be40–180')
    if not score.get('direction') or not score.get('arc'):raise ValueError('Content-specific composition direction and arc required')
    tracks=score.get('tracks',[])
    if not 1<=len(tracks)<=8:raise ValueError('Bounded1–8 independent score tracks required')
    count=0
    names=set()
    for track in tracks:
        if not isinstance(track.get('name'),str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,48}',track['name']) or track['name'] in names:raise ValueError('Track names must be unique safe identifiers')
        names.add(track['name'])
        if track.get('instrument') not in (NATIVE if score['engine']=='native' else TONE):raise ValueError('Unsupported real Skill instrument')
        if not isinstance(track.get('gain'),(int,float)) or not math.isfinite(track['gain']) or not 0<=track['gain']<=1:raise ValueError('Invalid gain')
        params=track.get('parameters',{})
        if set(params)-PARAMS:raise ValueError('Unsupported synth parameter')
        for value in params.values():
            if isinstance(value,(int,float)) and (not math.isfinite(value) or abs(value)>20000):raise ValueError('Nonfinite or excessive synth control')
            if not isinstance(value,(str,int,float,bool)):raise ValueError('Synth controls must be literal values')
        if score['engine']=='native' and any(k in params for k in ('osc','noise','mul')):raise ValueError('Only bounded instrument settings')
        for note in track.get('events',[]):
            count+=1
            if set(note)-{'at','duration','notes','velocity','pan'}:raise ValueError('Unknown note field')
            at=note.get('at');length=note.get('duration',.2)
            if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in (at,length)) or not 0<=at<duration or not .01<=length<=min(30,duration):raise ValueError('Note time out of bounds')
            notes=note.get('notes',[])
            if len(notes)>6 or any(not isinstance(n,str) or not re.fullmatch(r'[A-G][#b]?[0-7]',n) for n in notes):raise ValueError('Invalid musical pitches')
            if not 0<=note.get('velocity',1)<=1 or not -1<=note.get('pan',0)<=1:raise ValueError('Invalid note amplitude or pan')
            pitched=track['instrument'] in {'bass','sub','pad','keys','organ','pluck','mallet','lead','bell','pop','blip'} or score['engine']=='tone'
            if pitched and not notes:raise ValueError('Pitched instrument needs notes')
        if score['engine']=='tone':
            sounding={}
            for event in sorted(track.get('events',[]),key=lambda item:item['at']):
                for pitch in event.get('notes',[]):
                    if event['at']<sounding.get(pitch,-1)-.000001:raise ValueError('Overlapping same-pitch Tone notes need separate tracks')
                    sounding[pitch]=event['at']+event.get('duration',.2)
    if not 1<=count<=320:raise ValueError('Score event count outside bounded MVP range')
    return score


def write_score(project,score,duration,*,filename='score.mjs'):
    project=Path(project);validate_score(score,duration);save(project/(filename+'.json'),score)
    literal=json.dumps(score,ensure_ascii=False)
    if score['engine']=='native':
        code='''export const DUR=DURATION;
const plan=PLAN;
export default function score(S){
 S.tempo(plan.bpm);S.space({room:.5,damp:.58,width:.7});
 for(const track of plan.tracks){const bus=S.bus(track.name,{gain:track.gain,reverb:track.instrument==='pad'?.14:.04});
  for(const e of track.events){const p=track.parameters||{},n=e.notes||[],d=e.duration||.2;let sound;
   if(['pad','keys','organ'].includes(track.instrument))sound=S[track.instrument](n,d,p);
   else if(['bass','sub','pluck','mallet','lead','bell'].includes(track.instrument))sound=S[track.instrument](n[0],d,p);
   else if(['pop','blip'].includes(track.instrument))sound=S[track.instrument](n[0],p);
   else if(['whoosh','swipe','ambience','riser','downlifter'].includes(track.instrument))sound=S[track.instrument](d,p);
   else sound=S[track.instrument](p);
   bus.add(sound,e.at,{gain:e.velocity??1,pan:e.pan??0});
  }
 }
}
'''
    else:
        code='''export const DUR=DURATION;
const plan=PLAN;
export default async function score(Tone,kit){
 kit.transport.bpm.value=plan.bpm;
 const limit=new Tone.Limiter(-3).toDestination();
 for(const track of plan.tracks){
  const filter=new Tone.Filter({frequency:track.parameters?.cutoff||4200,type:'lowpass'}).connect(limit);
  const options={volume:20*Math.log10(Math.max(.001,track.gain)),envelope:{attack:track.parameters?.attack??.012,decay:track.parameters?.decay??.22,sustain:.18,release:track.parameters?.release??.45}};
  const voices=[];
  for(let k=0;k<6;k++)voices.push(new Tone[track.instrument](options).connect(filter));
  for(const e of track.events)for(let i=0;i<(e.notes||[]).length;i++)voices[i].triggerAttackRelease(e.notes[i],e.duration,e.at,e.velocity??.6);
 }
 await kit.loaded();
}
'''
    code=code.replace('DURATION',str(float(duration))).replace('PLAN',literal)
    target=project/filename;target.write_text(code,encoding='utf-8');return target
