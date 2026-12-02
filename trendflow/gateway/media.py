"""Short synthetic fixtures: actual image, speech audio, and complete audio/video."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
from .config import atomic_json
from .security import GatewayError
from .types import Request


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def create_fixtures(directory):
    from PIL import Image
    import imageio_ffmpeg
    import win32com.client
    root = Path(directory).resolve(); root.mkdir(parents=True, exist_ok=True)
    image = root / 'red.png'; audio = root / 'number-seven.wav'; video = root / 'red-blue-with-speech.mp4'
    Image.new('RGB', (256, 256), (255, 0, 0)).save(image)
    voice = win32com.client.Dispatch('SAPI.SpVoice')
    for candidate in voice.GetVoices():
        if '409' in candidate.GetAttribute('Language').lower().split(';'):
            voice.Voice = candidate; break
    stream = win32com.client.Dispatch('SAPI.SpFileStream')
    stream.Open(str(audio), 3, False)  # SSFMCreateForWrite; only local Windows speech.
    try:
        voice.AudioOutputStream = stream
        voice.Speak('The number is seven.')
    finally: stream.Close()
    command = [imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-y',
               '-f', 'lavfi', '-i', 'color=c=red:s=320x240:r=10:d=2',
               '-f', 'lavfi', '-i', 'color=c=blue:s=320x240:r=10:d=2', '-i', str(audio),
               '-filter_complex', '[0:v][1:v]concat=n=2:v=1:a=0[v]', '-map', '[v]', '-map', '2:a',
               '-af', 'apad', '-t', '4', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(video)]
    result = subprocess.run(command, capture_output=True, timeout=45)
    if result.returncode: raise GatewayError('local_media_generation_failed')
    records = {
        'images': {'file': image.name, 'mime': 'image/png', 'expected': {'color': 'red'}},
        'audio': {'file': audio.name, 'mime': 'audio/wav', 'expected': {'number': 7}},
        'video': {'file': video.name, 'mime': 'video/mp4', 'expected': {'colors': ['red', 'blue'], 'spoken_number': 7}},
        'video_timestamps': {'file': video.name, 'mime': 'video/mp4', 'expected': {'blue_start_seconds': 2, 'spoken_number': 7}},
    }
    for row in records.values(): row.update(sha256=digest(root / row['file']), bytes=(root / row['file']).stat().st_size)
    manifest = {'origin': 'locally_generated_synthetic_media_no_paid_TTS', 'video_duration_seconds': 4,
                'speech_script': 'The number is seven.', 'fixtures': records}
    atomic_json(root / 'manifest.json', manifest)
    return manifest


def load_fixture(directory, kind):
    root = Path(directory).resolve()
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    row = dict(manifest['fixtures'][kind]); path = (root / row['file']).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > 10_000_000:
        raise GatewayError('invalid_or_oversized_test_fixture')
    if digest(path) != row['sha256']: raise GatewayError('test_fixture_hash_changed')
    row['path'] = str(path); return row


def media_request(protocol, kind, fixture):
    path = Path(fixture['path'])
    if path.stat().st_size > 10_000_000 or digest(path) != fixture['sha256']: raise GatewayError('test_fixture_hash_changed')
    data = base64.b64encode(path.read_bytes()).decode(); mime = fixture['mime']
    if protocol == 'gemini': media = {'inlineData': {'mimeType': mime, 'data': data}}
    elif protocol == 'chat' and kind == 'images': media = {'type': 'image_url', 'image_url': {'url': f'data:{mime};base64,{data}'}}
    elif protocol == 'responses' and kind == 'images': media = {'type': 'input_image', 'image_url': f'data:{mime};base64,{data}'}
    elif protocol == 'anthropic' and kind == 'images': media = {'type': 'image', 'source': {'type': 'base64', 'media_type': mime, 'data': data}}
    elif protocol == 'chat' and kind == 'audio': media = {'type': 'input_audio', 'input_audio': {'data': data, 'format': 'wav'}}
    else: raise GatewayError('capability_unsupported:' + kind)
    prompts = {
        'images': 'Inspect the actual image. Reply only JSON {"color":"the dominant color in English"}.',
        'audio': 'Listen to this recording. Reply only JSON {"number":integer spoken in the recording}.',
        'video': 'Watch AND LISTEN to the complete video. Reply only JSON {"colors":["first color","second color"],"spoken_number":integer spoken in audio}. Use English color names.',
        'video_timestamps': 'Watch AND LISTEN to the complete video. Locate when the scene changes to blue. Reply only JSON {"blue_start_seconds":number,"spoken_number":integer spoken in audio}.',
    }
    text = {'text': prompts[kind]} if protocol == 'gemini' else {'type': 'text', 'text': prompts[kind]}
    request = Request(messages=[{'role': 'user', 'content': [text, media]}], max_tokens=128)
    metadata = {k: fixture[k] for k in ('mime', 'sha256', 'bytes')}
    metadata['file'] = str(path)
    return request, fixture['expected'], metadata


def matches(kind, text, expected):
    try:
        value = text.strip()
        if value.startswith('```'): value = value.split('\n', 1)[1].rsplit('```', 1)[0]
        value = json.loads(value)
        if kind == 'video_timestamps':
            return type(value['blue_start_seconds']) in (int, float) and abs(value['blue_start_seconds'] - expected['blue_start_seconds']) <= 0.75 and value['spoken_number'] == expected['spoken_number']
        return all(value.get(k) == v for k, v in expected.items())
    except (ValueError, KeyError, TypeError, AttributeError): return False
