"""One explicitly authorized, bounded real provider preview; never auto-retry."""
import json
from pathlib import Path
from trendflow.config import ROOT
from trendflow.voice import ElevenLabsProvider,VoiceDirection,assemble_narration
from trendflow.service import save
import imageio_ffmpeg

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--allow-paid',action='store_true')
    parser.add_argument('--budget',type=int,default=100)
    parser.add_argument('text')
    args=parser.parse_args()
    if not args.allow_paid: raise SystemExit('Explicit paid synthesis authorization required')
    if not 1<=len(args.text)<=args.budget<=100: raise SystemExit('Preview exceeds the authorized 100-character bound')
    out=ROOT/'output/voice-preview'
    (out/'audio').mkdir(parents=True,exist_ok=True);(out/'narration').mkdir(exist_ok=True)
    provider=ElevenLabsProvider(ROOT/'.voice-cache',allow_paid=True,character_budget=args.budget)
    try:
        before=provider.quota()
        direction=VoiceDirection(args.text,pause_after_ms=0)
        result=provider.synthesize_segment(direction)
        timeline=assemble_narration([direction],[result],out,imageio_ffmpeg.get_ffmpeg_exe())
        after=provider.quota()
        report={'passed':True,'voice_id':provider.voice_id,'model':provider.model,
                'requested_characters':len(args.text),'cache_hit':result['cache_hit'],'duration_seconds':timeline['duration'],
                'timestamp_count':len(timeline['segments'][0]['timestamps']),
                'quota_before':before,'quota_after':after,'audio_path':str(out/'audio/narration.wav')}
        save(out/'report.json',report)
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally: provider.client.close()

if __name__=='__main__': main()
