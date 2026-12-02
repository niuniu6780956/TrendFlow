"""Bounded real MiniMax audition, only with --synthesize; never prints credentials."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import wave

import imageio_ffmpeg

from trendflow.config import ROOT
from trendflow.minimax_voice import MiniMaxProvider
from trendflow.service import save
from trendflow.voice import VoiceError


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthesize',action='store_true')
    parser.add_argument('--text',default='CPU 负责组织流程，GPU 并行推进计算。')
    args=parser.parse_args()
    if not 0<len(args.text)<=100:parser.error('Audition is limited to 100 characters')
    provider=MiniMaxProvider(ROOT/'.voice-cache/minimax-preview',allow_paid=args.synthesize,character_budget=300)
    try:
        if not args.synthesize:
            print(json.dumps({'voice_id':provider.voice_id,'model':provider.model,'region':provider.region,'synthesis_requests':0},ensure_ascii=False));return
        provider.check_configuration()
        result=provider.preview(args.text)
        # Keep each voice/model/text audition independently, reuse original audio cache.
        folder=ROOT/'output/MiniMax-试听'/hashlib.sha256((str(provider.voice_id)+provider.model+args.text).encode()).hexdigest()[:12]
        folder.mkdir(parents=True,exist_ok=True)
        audio=folder/'试听.mp3';shutil.copy2(result['audio'],audio)
        pcm=folder/'试听.wav'
        run=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-i',str(audio),'-ar','48000','-ac','1','-c:a','pcm_s16le',str(pcm)],capture_output=True,timeout=60)
        if run.returncode:raise VoiceError('MiniMax audition audio decode failed; cached original preserved, no retry')
        with wave.open(str(pcm),'rb') as stream:duration=stream.getnframes()/stream.getframerate()
        if result['words'][-1]['end']>duration+.1:raise VoiceError('MiniMax timestamps exceed decoded audition audio')
        report={key:result.get(key) for key in ('provider','voice_id','model','region','text','provider_request_id','requested_characters','billed_characters','billed_voice_count','cache_hit','alignment_basis','words')}
        report.update(decoded_duration=duration,actual_new_synthesis_requests=int(not result['cache_hit']),monetary_cost=None,
                      actual_synthesis_requests_for_this_audio=1,
                      cost_note='Inspect MiniMax account console for free-credit usage or monetary balance; no balance endpoint assumed.')
        save(folder/'实测报告.json',report)
        print(json.dumps({'audio':str(audio),'report':str(folder/'实测报告.json'),**report},ensure_ascii=False,indent=2))
    except VoiceError as exc:
        print(json.dumps({'passed':False,'error':str(exc),'automatic_retry':False},ensure_ascii=False))
        raise SystemExit(1)
    finally:provider.client.close()


if __name__=='__main__':main()
