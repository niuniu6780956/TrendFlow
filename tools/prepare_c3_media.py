"""Locally generate known-answer media and serialization evidence; never upload."""
import base64,hashlib,json,math,struct,subprocess,wave
from pathlib import Path
from PIL import Image,ImageDraw
from trendflow.config import ROOT
from trendflow.gateway.config import Registry,atomic_json
from trendflow.gateway.types import Request
from trendflow.gateway.adapters import payload


def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def contract(kind):
    answers={
        'images':{'upper_left':'red circle','upper_right':'blue square','lower_center':'green triangle'},
        'audio':{'spoken_number':7,'high_beep_seconds':3.0,'low_beeps_seconds':[4.0,4.2],'silence_start_seconds':4.3},
        'video':{'colors':['red','blue','green'],'shapes':['circle','square','triangle'],'positions':['left','right','center'],'labels':['A','B','C']},
        'audio_video_joint':{'spoken_number':7,'speech_shape':'red circle','single_beep_shape':'blue square','double_beep_shape':'green triangle'},
        'video_timestamps':{'blue_start_seconds':2.0,'green_start_seconds':4.0,'high_beep_seconds':3.0,'low_beeps_seconds':[4.0,4.2]}}
    expected=answers[kind]
    def schema(v):
        if isinstance(v,str):return {'type':'string'}
        if isinstance(v,list):return {'type':'array','items':schema(v[0]),'minItems':len(v),'maxItems':len(v)}
        return {'type':'integer'} if isinstance(v,int) else {'type':'number'}
    return expected,{'type':'object','additionalProperties':False,'properties':{k:schema(v) for k,v in expected.items()},'required':list(expected)}


def validate_answer(kind,answer):
    import jsonschema
    expected,schema=contract(kind)
    try:jsonschema.validate(answer,schema)
    except jsonschema.ValidationError:return False
    def matches(actual,want):
        if isinstance(want,list):return len(actual)==len(want) and all(matches(a,b) for a,b in zip(actual,want))
        if isinstance(want,float):return abs(actual-want)<=.5
        if isinstance(want,str):return actual.lower().strip()==want.lower()
        return actual==want
    return all(matches(answer[k],v) for k,v in expected.items())


def main():
    import win32com.client
    root=ROOT/'reports/c3/media';root.mkdir(parents=True,exist_ok=True)
    image=Image.new('RGB',(640,360),'white');d=ImageDraw.Draw(image)
    d.ellipse((60,40,180,160),fill='red');d.rectangle((450,40,570,160),fill='blue');d.polygon([(260,310),(380,310),(320,200)],fill='green')
    image.save(root/'positions.png')
    voice=win32com.client.Dispatch('SAPI.SpVoice')
    for candidate in voice.GetVoices():
        if '409' in candidate.GetAttribute('Language').lower().split(';'):voice.Voice=candidate;break
    stream=win32com.client.Dispatch('SAPI.SpFileStream');stream.Open(str(root/'speech.wav'),3,False)
    try:voice.AudioOutputStream=stream;voice.Speak('Code seven.')
    finally:stream.Close()
    ff=ROOT/'.tools/music-runtime/bin/ffmpeg.exe';probe=ROOT/'.tools/music-runtime/bin/ffprobe.exe'
    subprocess.run([str(ff),'-v','error','-y','-i',str(root/'speech.wav'),'-ac','1','-ar','16000',str(root/'speech16.wav')],check=True,timeout=30)
    with wave.open(str(root/'speech16.wav'),'rb') as w:
        speech=w.readframes(w.getnframes());assert w.getsampwidth()==2
    assert len(speech)/32000<2.5,'Speech does not fit known timeline; stop before plan'
    samples=[0]*(6*16000);values=struct.unpack('<'+'h'*(len(speech)//2),speech);offset=4000
    samples[offset:offset+len(values)]=values
    for start,freq,duration in [(3,880,.25),(4,440,.1),(4.2,440,.1)]:
        for i in range(round(duration*16000)):
            envelope=min(1,i/160,(duration*16000-i)/160)
            samples[round(start*16000)+i]=int(7000*envelope*math.sin(2*math.pi*freq*i/16000))
    with wave.open(str(root/'events.wav'),'wb') as w:
        w.setparams((1,2,16000,0,'NONE','not compressed'));w.writeframes(struct.pack('<'+'h'*len(samples),*samples))
    frames=root/'frames';frames.mkdir(exist_ok=True)
    for i in range(60):
        frame=Image.new('RGB',(320,180),'white');draw=ImageDraw.Draw(frame);phase=i//20
        if phase==0:draw.ellipse((20,50,100,130),fill='red')
        elif phase==1:draw.rectangle((220,50,300,130),fill='blue')
        else:draw.polygon([(120,140),(200,140),(160,40)],fill='green')
        draw.text((145,10),['A','B','C'][phase],fill='black');frame.save(frames/f'{i:03}.png')
    subprocess.run([str(ff),'-v','error','-y','-framerate','10','-i',str(frames/'%03d.png'),'-i',str(root/'events.wav'),'-t','6','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(root/'events.mp4')],check=True,timeout=45)
    measured=json.loads(subprocess.check_output([str(probe),'-v','error','-show_streams','-show_format','-of','json',str(root/'events.mp4')],timeout=20))
    assert {s['codec_type'] for s in measured['streams']}=={'audio','video'} and abs(float(measured['format']['duration'])-6)<.1
    assert all(x==0 for x in samples[5*16000:]),'Final silence expectation is not true'
    tasks=[('images','positions.png','image/png',128,'Name the colors, shapes and positions.','red circle upper left; blue square upper right; green triangle lower center'),
        ('audio','events.wav','audio/wav',256,'Listen to the entire recording. Identify spoken code number, single beep and double beep, and final silence.','code seven; single high beep at3s; two lower beeps at4.0/4.2s; silence5-6s'),
        ('video','events.mp4','video/mp4',256,'Watch the complete video; list ordered shape/color/position changes and A/B/C labels.','0-2 red circle left A;2-4 blue square right B;4-6 green triangle center C'),
        ('audio_video_joint','events.mp4','video/mp4',384,'Watch AND LISTEN to the entire video; associate spoken code and beeps with visible shapes, do not infer absent audio.','seven while red circle; high single beep while blue square; double lower beep while green triangle'),
        ('video_timestamps','events.mp4','video/mp4',384,'Watch AND LISTEN. Return seconds for first blue square, first green triangle, high beep and double beep.','blue2.0;green4.0;single3.0;double4.0/4.2; tolerance0.5s')]
    registry=Registry(ROOT/'config');model=registry.models['gemini_media'];provider=registry.providers[model.provider];protocol=model.protocol or provider.protocol
    assert protocol=='gemini'
    rows=[]
    for kind,file,mime,budget,prompt,expected in tasks:
        data=(root/file).read_bytes();encoded=base64.b64encode(data).decode()
        expected,schema=contract(kind)
        request=Request(messages=[{'role':'user','content':[{'text':prompt+' Return JSON using English names with fields: '+', '.join(expected)},{'inlineData':{'mimeType':mime,'data':encoded}}]}],schema=schema,max_tokens=budget,allow_paid=False,allow_media=False)
        wire_request=request.model_copy(deep=True)
        if model.prompt_json:
            wire_request.schema_=None
            wire_request.messages.append({'role':'user','content':'Return only JSON matching this schema: '+json.dumps(schema)})
        wire=payload(protocol,model.model_id,wire_request,model.parameters,provider.custom)
        blocks=wire['contents'][0]['parts'];block=next(b['inlineData'] for b in blocks if 'inlineData' in b)
        assert block['mimeType']==mime and base64.b64decode(block['data'])==data
        row={'kind':kind,'file':file,'mime':mime,'bytes':len(data),'sha256':digest(root/file),'output_token_parameter':budget,'prompt':prompt,'expected':expected,
            'upload_mode':'Gemini inlineData / base64 of complete original file','serialized_bytes':len(json.dumps(wire).encode()),'serialization_passed':True,'real_request_sent':False}
        atomic_json(root/(kind+'.request.private.json'),request.model_dump(by_alias=True));rows.append(row)
    manifest={'origin':'local PIL/SAPI speech/PCM synthesis/FFmpeg; synthetic no private content','duration':6,'speech_text':'Code seven.',
        'speech_start':.25,'speech_end':.25+len(speech)/32000,'audio_events':{'high_single':3.0,'low_double':[4.0,4.2],'silence':[5,6]},'visual_events':[{'at':0,'shape':'red circle left A'},{'at':2,'shape':'blue square right B'},{'at':4,'shape':'green triangle center C'}],
        'fixtures':rows,'streams':[{'type':s['codec_type'],'codec':s['codec_name']} for s in measured['streams']],
        'model_alias':'gemini_media','model_id':model.model_id,'provider':model.provider,'protocol':protocol,'binding_fingerprint':registry.fingerprint(model.alias,protocol),
        'max_calls':5,'output_tokens_total':sum(x['output_token_parameter'] for x in rows),'automatic_retries':0,'fees':'unknown; input/media billed separately even on failure','authorization_granted':False,
        'real_media_support':'not tested; serialization is not provider acceptance or model understanding','no_frame_substitution':True}
    atomic_json(root/'authorization-preview.json',manifest)
    print(json.dumps({'prepared':True,'real_uploads':0,'max_calls':5,'output_parameter_total':manifest['output_tokens_total'],'speech_seconds':len(speech)/32000,'video_streams':manifest['streams']},ensure_ascii=False))


if __name__=='__main__':main()
