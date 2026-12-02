"""Package the real V0.3.2 production artifacts; no network or synthesis calls."""
import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def main():
    tid = read(ROOT/'logs/v032-current.json')['task_id']
    task = ROOT/'workspaces'/tid
    state = read(task/'task.json')
    assert state['state'] == 'succeeded'
    assert read(task/'qa/technical-report.json')['passed']
    assert read(task/'qa/narration-sync-and-mix.json')['passed']
    # A prior turn timed out. Preserve its event evidence, clear only stale current status.
    state.update(error=None, error_category=None)
    write(task/'task.json', state)
    usage_by_thread = {}
    turns = {}
    models = set()
    for line in (task/'logs/events.jsonl').read_text(encoding='utf-8').splitlines():
        event = json.loads(line).get('event', {})
        params = event.get('params', {})
        if event.get('method') == 'thread/tokenUsage/updated':
            usage_by_thread[params['threadId']] = params['tokenUsage']['total']
        if event.get('method') in ('turn/started', 'turn/completed'):
            turn = params.get('turn', {})
            turns[turn.get('id', 'unknown')] = turn.get('status')
        if params.get('model'):
            models.add(params['model'])
    totals = {key: sum(v.get(key, 0) for v in usage_by_thread.values()) for key in
              ('inputTokens', 'outputTokens', 'cachedInputTokens', 'cacheWriteInputTokens', 'reasoningOutputTokens', 'totalTokens')}
    voice = read(task/'narration/voice-usage.json')
    voice['selection_note'] = 'User subsequently delegated free-tier female voice selection; Sarah selected and cached production audio reused. Lily synthesis requests: 0.'
    write(task/'narration/voice-usage.json', voice)
    usage = {'model': 'gpt-6.1-sol', 'transport': 'official Python openai-codex SDK / WSL2 Codex App Server / ChatGPT subscription login',
             'observed_models': sorted(models), 'latest_cumulative_usage_per_thread': usage_by_thread,
             'total': totals, 'turn_statuses': turns,
             'turn_status_note': 'Raw last observed server status; the earlier visual turn lost its terminal event when the local 240-second timeout stopped it. No turn remains actively running. The resumed final turn completed successfully.',
             'model_source': 'Explicit executor/task configuration; token usage events do not include a model field.',
             'accounting_note': 'Use latest cumulative snapshot per distinct thread, never sum event snapshots. Cached input is a subset of input; reasoning output is a subset of output. Parent chat and independent review usage are not exposed here.',
             'model_monetary_cost': None, 'model_cost_note': 'Subscription usage; server does not return a monetary charge. No OpenAI paid API key used.',
             'elevenlabs': voice, 'voice_additional_requests_during_animation': 0}
    write(task/'qa/actual-usage.json', usage)
    dest = ROOT/'output/TrendFlow-GPU-vs-CPU'
    dest.mkdir(parents=True, exist_ok=True)
    files = {'out/final.mp4': 'GPU-vs-CPU-1080p.mp4', 'audio/elevenlabs-0.mp3': 'Sarah-Chinese.mp3',
             'audio/narration.wav': 'Sarah-Chinese.wav', 'narration/script.md': '解说稿.txt',
             'narration/captions.srt': '中文字幕.srt', 'storyboard/shots.md': '分镜.md',
             'src/timeline.js': 'timeline.js', 'qa/keyframes-final.png': '关键帧联系表.png',
             'qa/technical-report.json': 'technical-report.json', 'qa/narration-sync-and-mix.json': 'narration-sync-and-mix.json',
             'qa/actual-usage.json': 'actual-usage.json'}
    for source, target in files.items():
        shutil.copy2(task/source, dest/target)
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-y',
                    '-ss', '20', '-i', str(task/'out/final.mp4'), '-frames:v', '1', str(dest/'poster.png')], check=True)
    report = f'''# TrendFlow V0.3.2 交付与真实验收

主题：为什么 GPU 比 CPU 更适合训练 AI？任务 {tid}。

## 结果
已真实导出 39 秒、1920×1080、30fps、1170 帧的 H.264/AAC MP4。WSL2 隔离、文件限制、固定跨环境渲染桥接保持不变；没有读取或复制账号凭据，没有修改渲染引擎。

先完成 164 字符解说稿和配音导演，Sarah / eleven_multilingual_v2 实际语音为 36.8733 秒。按原始字符时间戳生成 16 段字幕及动画事件。动画修订复用缓存，独立配音、背景音乐、音效和混音分轨均保留。

## 实际检查
完整视频解码、分辨率、帧率、时长、帧数、音轨、黑帧、确定性检查通过。独立复核原始配音哈希、字幕全文和时间戳通过；最终混音 -14.51 LUFS、真峰值 -1.49 dBTP。动态镜头和关键帧有人工抽帧检查，但未逐帧人工观看、未进行人工耳机试听。数值检测不能证明配音自然或达到参考片的审美水平。

本地回归测试含真实渲染检查：TRENDFLOW_TEST_RENDER=1，41项通过。

## 实际消耗
ElevenLabs 只提交一次、164 字符，官方 character-cost=131；额度计数 15→146，差额131，免费额度内，无套餐购买或升级。Lily 没有发送生成请求。Sarah 是后续由用户授权选择的免费档内置女声，动画修改没有重合成。

App Server 模型 gpt-6.1-sol；输入 {totals['inputTokens']:,}、输出 {totals['outputTokens']:,}、其中缓存输入 {totals['cachedInputTokens']:,} Token。统计以各线程最后累计快照去重；父聊天/独立审片没有可取的消费数值，不包含。服务端没有返回模型金额，不能将订阅用量写成零成本。

## 问题与限制
首次视觉任务受旧240秒上限中断；已将该任务超时调整为1800秒，恢复同一线程完成视觉修订和实际渲染，没有通过扩大权限解决。旧草稿没有生成MP4，归档的是源码与静帧。当前成功状态已清理历史超时类别，完整历史仍保留在事件日志。

Lily 音色库API受免费套餐限制；本次使用实际成功的Sarah。中文口音、英文缩写读法、自然度、视觉质量和主观音画同步仍由用户终审。视觉采用连续二维矩阵/芯片空间，不包含Three.js三维场景；不宣称已达到参考片主观质量。

## 文件和重建
成片、独立MP3/WAV、解说稿、字幕、分镜、统一时间轴、关键帧、技术与消费JSON在本目录。制作源码和分轨在 animation-source.zip；解压后读 BUILD.md。固定渲染桥接依赖当前TrendFlow项目，源码包不包含登录数据、密钥、用户配置或Codex运行状态。

独立审片未发现阻断性知识错误；仍有GPU底部标签贴近引脚、横移期间次要标签出画的视觉瑕疵，保留给用户终审。交付海报已改从最终视频20秒处提取，避免原海报停在横移中途。

字体与素材授权见源码包assets及制作说明；技术知识来源见 requirements/facts.md。自主生成音乐/音效，无额外素材API消费。
'''
    (dest/'验收与消耗报告.md').write_text(report, encoding='utf-8')
    with zipfile.ZipFile(dest/'animation-source.zip', 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for folder in ('src', 'assets', 'audio', 'narration', 'storyboard', 'requirements', 'qa'):
            for file in sorted((task/folder).rglob('*')):
                if file.is_file() and file.resolve().is_relative_to(task.resolve()):
                    archive.write(file, file.relative_to(task))
        for name in ('BUILD.md', 'build.sh', 'tools/request_render.py'):
            file = task/name
            if file.exists():
                archive.write(file, name)
    manifest = {file.name: {'bytes': file.stat().st_size, 'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}
                for file in sorted(dest.iterdir()) if file.is_file() and file.name != 'manifest.json'}
    write(dest/'manifest.json', manifest)
    (ROOT/'docs/V0.3.2-status.md').write_text(report, encoding='utf-8')
    print(json.dumps({'delivery': str(dest), 'usage': totals, 'files': list(manifest)}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
