"""Offline audition QC and equal playback loudness. Never calls a speech API."""
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import wave

import imageio_ffmpeg
from trendflow.config import ROOT
from trendflow.service import save


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def compact(text):return re.sub(r'\s+','',text)


def main():
    info=read(ROOT/'logs/prosody-current.json');p=Path(info['workspace']);dest=ROOT/'output/Prosody-ABC'
    budget=read(p/'requirements/audition-budget.json');ff=imageio_ffmpeg.get_ffmpeg_exe()
    def measure(path):
        run=subprocess.run([ff,'-hide_banner','-i',str(path),'-af','loudnorm=I=-18:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,timeout=60)
        if run.returncode:raise RuntimeError('Audition audio decode failed')
        match=re.search(r'\{\s*"input_i".*?\}',run.stderr.decode(errors='replace'),re.S)
        if not match:raise RuntimeError('Missing measured audition loudness')
        data=json.loads(match.group())
        if not all(math.isfinite(float(data[key])) for key in ('input_i','input_tp')):raise RuntimeError('Invalid audio measurement')
        return data
    before={profile:measure(p/profile/'audio/narration.wav') for profile in 'ABC'}
    # A single constant gain per version leaves its internal prosody intact.
    common_target=math.floor(min([-18]+[float(row['input_i'])-1.7-float(row['input_tp']) for row in before.values()])*10)/10
    reports={};billed=0
    for profile in 'ABC':
        folder=p/profile;timing=read(folder/'narration/timeline.json');prosody=read(folder/'narration/prosody.json')
        captions=read(folder/'narration/captions.json')['captions'];checks={}
        checks['same_original_script']=prosody['original_script']==budget['original_script']
        checks['same_voice_and_model']=prosody['voice_id']==budget['voice_id'] and prosody['model']==budget['model']
        checks['caption_text_complete']=compact(''.join(row['text'] for row in captions))==compact(budget['original_script'])
        checks['no_control_markup_in_subtitles']=not any('<#' in row['text'] or '#>' in row['text'] for row in captions)
        checks['caption_order_and_bounds']=all(0<=row['start']<row['end']<=timing['duration']+.01 for row in captions) and all(a['end']<=b['start']+.001 for a,b in zip(captions,captions[1:]))
        checks['provider_words_match_script']=all(compact(''.join(unit['text'] for unit in row['timestamps']))==compact(row['text']) for row in timing['segments'])
        checks['real_word_timing']=all(row['alignment_basis']=='minimax-word' for row in timing['segments'])
        checks['events_within_measured_segments']=all(row['audio_start']<=event['start']<=event['end']<=row['audio_end']+.01 for row in prosody['segments'] for key in ('suggested_animation_events','suggested_sfx_events') for event in row[key])
        expected_gap=budget['variants'][profile]['directions'][0]['pause_after_ms']/1000
        checks['paragraph_gap_matches_plan']=abs(timing['segments'][1]['start']-timing['segments'][0]['end']-expected_gap)<1/48000
        gain=common_target-float(before[profile]['input_i']);target=dest/f'{profile}.wav'
        subprocess.run([ff,'-v','error','-y','-i',str(folder/'audio/narration.wav'),'-af',f'volume={gain:.5f}dB','-ar','48000','-ac','1','-c:a','pcm_s16le',str(target)],capture_output=True,check=True,timeout=60)
        after=measure(target)
        with wave.open(str(target),'rb') as stream:
            actual_duration=stream.getnframes()/stream.getframerate()
        checks['no_time_stretch_or_padding']=abs(actual_duration-timing['duration'])<1/48000
        checks['matched_playback_loudness']=abs(float(after['input_i'])-common_target)<=.2
        checks['true_peak_safe']=float(after['input_tp'])<=-1.5
        continuity=read(folder/'narration/segment-continuity.json')
        checks['paragraph_level_matching_not_limited']=not any(row['level_match_limited'] for row in continuity['segments'])
        providers=[read(folder/f'narration/provider-{i}.json') for i in range(2)]
        actual_billed=sum(row['billed_characters'] for row in providers);billed+=actual_billed
        reports[profile]={'passed':all(checks.values()),'checks':checks,'duration':actual_duration,'billed_characters':actual_billed,
            'loudness_before':before[profile]['input_i'],'playback_gain_db':gain,'playback_loudness':after['input_i'],'true_peak':after['input_tp'],
            'target_duration_seconds':15,'duration_target_met':12<=actual_duration<=20,
            'duration_note':'Actual complete original-speed speech retained; no padding, stretching or automatic regeneration.',
            'timestamp_resolution':'actual provider word/source-span boundaries','audio_sha256':sha(target),
            'subjective_review':'Awaiting user listening; no naturalness, pronunciation or emotional-quality score inferred from metrics.'}
        delivery=dict(prosody,audition_playback={'audio':str(target),'gain_db':gain,'loudness':after['input_i'],'true_peak':after['input_tp'],'no_rate_change':True})
        save(dest/f'{profile}-prosody.json',delivery)
        complete=read(folder/'narration/complete.json');complete.update(audition_qc_passed=reports[profile]['passed'],delivery_audio=str(target));save(folder/'narration/complete.json',complete)
    ledger=[json.loads(line) for line in (ROOT/'.voice-cache'/p.name/'usage.jsonl').read_text(encoding='utf-8').splitlines()]
    checks={'requests_within_authorization':len(ledger)<=budget['maximum_synthesis_requests'],
            'submitted_within_authorization':sum(row['characters'] for row in ledger)<=budget['maximum_submitted_characters'],
            'actual_billed_within_authorization':billed<=budget['maximum_billable_characters'],'all_audio_and_timing_checks':all(row['passed'] for row in reports.values())}
    report={'passed':all(checks.values()),'checks':checks,'versions':reports,'tts_requests':len(ledger),
        'total_submitted_characters':sum(row['characters'] for row in ledger),'total_actual_billed_characters':billed,
        'reference_cny':round(billed*budget['price_cny_per_10000']/10000,4),'actual_monetary_deduction':None,
        'accounting_note':'Reference price only; actual free-credit or monetary deduction is not returned by the speech API. Planner usage is recorded in the approved budget; no new planner/App Server invocation during synthesis/QC.',
        'common_playback_loudness_target':common_target,'default_selected':False,'duration_target_warning':'A and C are shorter than the planned preview range; no unapproved additional synthesis.',
        'naturalness_acceptance':'Pending user listening and profile choice.'}
    save(dest/'comparison-report.json',report)
    save(dest/'manifest.json',{file.name:{'bytes':file.stat().st_size,'sha256':sha(file)} for file in dest.iterdir() if file.is_file() and file.name!='manifest.json'})
    print(json.dumps({'passed':report['passed'],'versions':{key:{field:value[field] for field in ('duration','playback_loudness','true_peak','billed_characters','duration_target_met')} for key,value in reports.items()},
        'tts_requests':len(ledger),'billed_characters':billed,'reference_cny':report['reference_cny'],'common_playback_target':common_target},ensure_ascii=False,indent=2))
    if not report['passed']:raise SystemExit('Audition QC failed; see comparison-report.json')


if __name__=='__main__':main()
