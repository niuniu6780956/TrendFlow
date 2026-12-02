"""Summarize only actual licensed files, renders, measurements and SDK events."""
import json,math,shutil
from pathlib import Path
from trendflow.config import ROOT
from trendflow.service import save,now
from trendflow.music.engine import read,sha
from trendflow.music.openings import BASE
from trendflow.music.library import AssetLibrary


def event_summary(p):
    threads={};turns={};sessions=[];handshakes=[]
    for line in (p/'logs/events.jsonl').read_text(encoding='utf-8').splitlines():
        row=json.loads(line);e=row['event'];params=e.get('params',{})
        if 'app_server_handshake' in e:handshakes.append(e['app_server_handshake'])
        if e.get('session_id') and e['session_id'] not in sessions:sessions.append(e['session_id'])
        if e.get('method')=='thread/tokenUsage/updated':threads[params['threadId']]={'thread_id':params['threadId'],'recorded_at':row['time'],**params['tokenUsage']['total']}
        if e.get('method')=='turn/completed':
            turn=params['turn'];turns[turn['id']]={'thread_id':params.get('threadId'),'turn_id':turn['id'],'status':turn['status'],'recorded_at':row['time'],'duration_ms':turn.get('durationMs')}
    fields=['inputTokens','outputTokens','cachedInputTokens','cacheWriteInputTokens','reasoningOutputTokens','totalTokens']
    return {'sessions':sessions,'handshakes':handshakes,'actual_turns':list(turns.values()),'thread_cumulative_usage':list(threads.values()),
        'usage_totals':{f:sum(t.get(f,0) for t in threads.values()) for f in fields},
        'accounting_basis':'Latest cumulative usage per distinct App Server thread, including the first D2 requirements response rejected by schema; never sum cumulative notifications. Cached input is a subset of input, reasoning output a subset of output.',
        'cash_cost':None,'cash_cost_reason':'ChatGPT login/subscription execution; SDK does not provide currency billing. No invented dollar amount.'}


def beat_report(p):
    design=read(p/'src/timeline.json');music=read(p/'narration/music-timeline.json');analysis=music['music_analysis'];rows=[]
    for event in design.get('events',[]):
        t=next((event[k] for k in ('onset','time','at','start') if isinstance(event.get(k),(int,float))),None)
        if t is None:rows.append({'authored_event':event,'status':'No numeric timing field; retained without invented timing'});continue
        actual=event.get('first_changed_time',event.get('visible',event.get('visual_time',math.ceil(t*30-1e-9)/30)))
        nearest=lambda xs:min(xs,key=lambda b:abs(t-b)) if xs else None
        onset=nearest(analysis.get('hits',[]));beat=nearest(analysis.get('beats',[]))
        rows.append({'authored_event':event,'animation_scheduled_seconds':t,'first_frame_grid_seconds':actual,'frame_grid_delta_ms':round((actual-t)*1000,3),
            'nearest_final_music_onset':onset,'onset_distance_ms':round(abs(t-onset)*1000,3) if onset is not None else None,
            'nearest_estimated_beat':beat,'beat_distance_ms':round(abs(t-beat)*1000,3) if beat is not None else None})
    return {'duration':15,'fps':30,'events':rows,'speech_anchors':design.get('speech_anchors',[]),'semantic_timeline':music['semantic_events'],
        'actual_music_bpm_estimate':analysis.get('bpm'),'music_plan':read(p/'narration/music-plan.json'),
        'limits':['Native downbeats are groups of four estimated beats, not verified musical meter.',
            'Event/frame deltas compare authored schedules to decoded audio estimates; sampled decoded contact sheets support visual presence but do not establish every perceptual impact onset.',
            'Speech is fixed. A speech emphasis may differ from nearest musical beat; these offsets are reported, not relabeled perfect sync.',
            'A -14dB BGM dip is attenuation, not silence of the voice/full mix. Potential climaxes are energy-derived, not human-confirmed.']}


def main():
    delivery=read(BASE/'delivered-openings.json');assert len(delivery['outputs'])==2
    imports=read(BASE/'imported-professional-assets.json');catalog=read(BASE/'professional-candidates.json')
    library=AssetLibrary()
    try:
        professional=library.search(professional_only=True,limit=100);history=library.history()
        catalog['professional_audio_imported']=len(professional);catalog['import_updated_at']=now()
        for item in catalog['candidates']:
            match=next((r for r in imports if r['title']==item['name'] and r['author']==item['author']),None)
            if match:item.update(audio_imported=True,asset_id=match['asset_id'],sha256=match['sha256'],license_receipt_obtained=True,license_receipt_kind='Actual public publisher license snapshot + matching listing + manually supplied file; not a personalized certificate',rights_status='Source/file/license evidence recorded; generic social-video scope, no individual platform clearance',status='real_audio_imported_pending_user_audition')
        for category in catalog['classification_targets']:
            category['audio_imported_count']=sum(bool(c['audio_imported']) for c in catalog['candidates'] if c['category']==category['category'])
            category['status']='partial_real_audio' if category['audio_imported_count'] else 'metadata_only'
        save(BASE/'professional-candidates.json',catalog);save(BASE/'music-use-history.json',history)
        # Read-only metadata snapshot, not a new model or a source audio archive.
        save(BASE/'professional-library-analysis.json',[{'id':a['id'],'sha256':a['sha256'],'metadata':a['metadata']} for a in professional])
    finally:library.close()
    results=[];calls=[]
    for row in delivery['outputs']:
        p=Path(row['workspace']);target=Path(row['video']).parent;variant=row['variant'];qa=read(p/'qa/review-delivery/technical-review.json');sync=read(p/'qa/review-delivery/narration-sync-and-mix.json')
        beats=beat_report(p);save(target/'beat-alignment-report.json',beats)
        usage=event_summary(p);save(target/'model-usage.json',usage);calls.append({'variant':variant,**usage})
        for name in ('events.jsonl','opening-model-calls.json'):
            if (p/'logs'/name).exists():
                (target/'logs').mkdir(exist_ok=True);shutil.copy2(p/'logs'/name,target/'logs'/name)
        proof=read(BASE/'license-evidence'/variant/'provenance.json');assert proof['sha256']==read(target/'license-proof.json')['sha256']==sha(p/'audio/library-source.wav')
        shutil.copytree(BASE/'license-evidence'/variant,target/'license-evidence',dirs_exist_ok=True)
        independent=p/'qa'/('independent-visual-'+variant+'.json')
        if independent.exists():shutil.copy2(independent,target/'qa'/independent.name)
        recheck=p/'qa'/('independent-visual-'+variant+'-recheck.json')
        if recheck.exists():shutil.copy2(recheck,target/'qa'/recheck.name)
        old_html=ROOT/'output/TrendFlow-AutoFA-V0.5/src/index.html';new_html=p/'src/index.html'
        assert sha(old_html)!=sha(new_html),'Historical visual source reused'
        assert sha(p/'audio/narration.wav')==read(p/'narration/production-ready.json')['audio_sha256']
        assert row['video_sha256']==sha(Path(row['video']))
        result={**row,'professional_track':proof['title'],'author':proof['author'],'source_url':proof['source_url'],'license_url':proof['license_url'],'licensed_file_sha256':proof['sha256'],
            'technical_checks_passed':sum(qa['checks'].values()),'technical_checks_total':len(qa['checks']),'decoded_frames':qa['actual_decoded_frames'],
            'loudness_lufs':float(qa['loudness']['input_i']),'true_peak_dbtp':float(qa['loudness']['input_tp']),
            'voice_duration':sync['speech_duration'],'unchanged_voice_sha256':sha(p/'audio/narration.wav'),'median_voice_to_residual_db':sync['median_voice_to_residual_db'],
            'new_visual_source_sha256':sha(new_html),'historical_visual_source_sha256':sha(old_html),'same_source':False,
            'anomaly_diagnostics':qa['anomaly_diagnostics'],'independent_sampled_visual_review':str(independent) if independent.exists() else None,
            'independent_recheck':str(recheck) if recheck.exists() else None,
            'stems':{name:str(target/'audio'/name) for name in ('music.wav','sfx.wav','narration.wav','final.wav')},
            'source':str(target/'src'),'joint_timeline':str(target/'narration/music-timeline.json'),'beat_report':str(target/'beat-alignment-report.json')}
        results.append(result)
    fields=['inputTokens','outputTokens','cachedInputTokens','cacheWriteInputTokens','reasoningOutputTokens','totalTokens'];totals={k:sum(r['usage_totals'][k] for r in calls) for k in fields}
    usage={'execution':'Official openai-codex Python SDK / WSL2 Codex App Server / gpt-6.1-sol, existing ChatGPT login; no credentials read or copied',
        'variants':calls,'totals':totals,'actual_app_server_threads':sum(len(c['thread_cumulative_usage']) for c in calls),'completed_outer_turns':sum(len(c['actual_turns']) for c in calls),'minimax_requests':0,'minimax_billed_characters':0,'music_purchases':0,'subscriptions_purchased':0,'paid_api_requests':0,
        'cash_cost':None,'scope':'Counts this D1/D2 generation including initial D2 requirements schema failure. Main-chat tools/independent reviewer usage unavailable and not fabricated.'}
    save(BASE/'actual-usage-report.json',usage)
    report={'version':'0.5.2','reported_at':now(),'status':'delivered_pending_user_audition','outputs':results,'real_professional_tracks':len(professional),
        'library_target':30,'real_metadata_candidates':len(catalog['candidates']),'classification':catalog['classification_targets'],'cost':usage,
        'default_policy':'Professional external library BGM; native/Tone for SFX. Original BGM only explicit fallback; ABC rejection retained.',
        'rights_scope':'Public Mixkit Stock Music Free License/item evidence plus manually supplied exact audio files; intended Douyin/Bilibili/Xiaohongshu personal video use inferred from general online/social-video scope, not a personalized certificate or platform-specific approval.',
        'safety':'Existing WSL root deny/offline sandbox and allowlisted host render bridge retained; no creative-agent network permission expansion.',
        'render_engine_sha256':sha(ROOT/'trendflow/render.mjs'),
        'automated_tests':{'result_file':str(BASE/'automated-tests.txt'),'result':(BASE/'automated-tests.txt').read_text(encoding='utf-8').strip().splitlines()[-1]},
        'known_limits':['Only two actual music files acquired; 25 metadata candidates and 30-track goal are not a completed 30-track audio library.',
            'Voice naturalness, preferred music style, continuous motion quality and subjective synchronization await user audition.',
            'Source vocals remain unknown until listening; do not claim human-confirmed instrumental status.',
            'Beat/section/climax inference is approximate; near-static ending holds are reported explicitly.',
            'License snapshots are genuine public publisher evidence; no individualized download certificate was provided. Stems are private production deliverables, not music for standalone republication.']}
    save(BASE/'acceptance-report.json',report)
    lines=['# TrendFlow V0.5.2 实际交付','', '两版均为新建工作空间、新编写动画、新渲染 MP4，专业外部音乐先于视觉设计；等待用户观看试听。','',
        '|版本|真实音乐 / 作者|源曲片段|全片解码|技术检查|响度 / 真峰值|','|---|---|---|---|---|---|']
    for r in results:lines.append(f"|{r['variant']}|{r['professional_track']} / {r['author']}|{r['clip']['start']}–{r['clip']['end']}s|{r['decoded_frames']}帧|{r['technical_checks_passed']}/{r['technical_checks_total']}|{r['loudness_lufs']} LUFS / {r['true_peak_dbtp']} dBTP|")
    lines+=['','1920×1080 / 30FPS / 15秒。原 MiniMax 完整首段12.4575秒复用，两版人声哈希一致，尾部留有收束时间；未重新配音。',
        '', '## 素材与许可','', '已入库2首真实MP3；目标30首，实际网页候选25条，未把链接当成音频。Top5只使用已取得授权证据且实际分析的本地音频，不足5首如实保留。',
        '', '[Deep Urban 原始列表](https://mixkit.co/free-stock-music/tag/technology/)；[Fright Night 原始列表](https://mixkit.co/free-stock-music/mood/mysterious/)；[Mixkit Stock Music Free License](https://mixkit.co/license/modal/musicFree/)。',
        '', '许可快照、列表、作者/编号、实际文件哈希已记录于 license-evidence。按通用社交视频范围记录抖音、B站、小红书个人账号用途；不是逐平台批准书或私人授权证书。独立BGM与混音轨供本项目制作审听，不作为音乐单独再发布。',
        '', '## 真实消耗与验证','',f"Codex累计输入{totals['inputTokens']}，输出{totals['outputTokens']}，其中缓存输入{totals['cachedInputTokens']}；缓存是输入的子集。MiniMax新调用0、计费字符0；音乐购买/订阅0。ChatGPT登录执行未返回人民币/美元账单，金额未知。完整线程与失败调用记录见 actual-usage-report.json。",
        '', 'D2首轮需求返回了文字型重点时间，严格校验拒绝后，使用原MiniMax逐词时间戳中的精确原文锚点恢复；该次Codex消耗包含在统计中。D1增加转场/冲击音与220ms背景音乐衰减，保留先前版本，视频包哈希不变；未重做口播。',
        '', 'D2首轮程序检查发现字幕DOM内部溢出和响度-15.52 LUFS，已修正并重新渲染。独立审片随后发现开场“交叉之后”与整图判断口径不一致，已改为“两条曲线，哪条始终在上？”，保留修订前视频、原声音轨，并对实际重渲结果重新执行21项技术检查。修复依据及实际帧见每版qa目录；初审保留，不改写历史检查结果。',
        '', '## 验收边界','', '程序检查通过不代表试听通过。拍点/重拍/潜在高潮来自实际解码的估计；帧量化与口播偏移见 beat-alignment-report.json，不声称完美卡点。联系表来自实际最终MP4解码；独立视觉审片只覆盖所见抽帧。',
        '', 'D1结尾约2秒的近静止区是收束停留；所有近静止/异常诊断原样保留。请实际试听人声清晰度、音乐风格及观看连续运动，再选择D1或D2方向；不自动开展完整视频制作。',
        '', '完整源码在项目 trendflow/music；每版目录内含 src、music、narration、audio、storyboard、qa、requirements、license-evidence、logs。统一报告 acceptance-report.json；回归测试结果见 automated-tests.txt。']
    (BASE/'实际采集与制作报告.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'outputs':[{k:r[k] for k in ('variant','professional_track','technical_checks_passed','video')} for r in results],'usage':totals},ensure_ascii=False))


if __name__=='__main__':main()
