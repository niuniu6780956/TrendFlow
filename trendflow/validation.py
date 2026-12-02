"""Independent service-side full decode and actual stream validation."""
import re
import subprocess
from .service import save

def validate_video(p,spec,ffmpeg):
    video = p/"out/final.mp4"
    if not video.resolve().is_relative_to(p) or not video.is_file() or video.stat().st_size<1000:
        raise RuntimeError("No rendered MP4")
    cmd = [ffmpeg,"-hide_banner","-v","info","-i",str(video),"-map","0:v:0","-map","0:a:0","-vf","blackdetect=d=0.4:pix_th=0.02","-f","null","-"]
    result = subprocess.run(cmd,capture_output=True,timeout=300,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    log = result.stderr.decode("utf-8",errors="replace")
    (p/"logs/decode.log").write_text(log,encoding="utf-8")
    if result.returncode:
        raise RuntimeError("Video/audio full decode failed; see logs/decode.log")
    size = re.search(r"Video:.*?\b(\d{3,5})x(\d{3,5})\b",log)
    fps = re.search(r"Video:.*?([\d.]+) fps",log)
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)",log)
    frames = re.findall(r"frame=\s*(\d+)",log)
    actual_duration = sum(float(x)*m for x,m in zip(duration.groups(),(3600,60,1))) if duration else -1
    checks = {"size":bool(size and tuple(map(int,size.groups()))==(spec['width'],spec['height'])),
              "fps":bool(fps and abs(float(fps[1])-spec['fps'])<.01),
              "duration":abs(actual_duration-spec['duration'])<max(.1,1/spec['fps']),
              "frames":bool(frames and abs(int(frames[-1])-round(spec['duration']*spec['fps']))<=1),
              "audio": "Audio:" in log,"no_sustained_black": "black_start:" not in log}
    required = ["requirements/brief.md","narration/script.md","storyboard/shots.md","src/index.html","audio/final.wav","qa/review_log.md","out/poster.png"]
    checks["production_files"] = all((p/f).is_file() and (p/f).stat().st_size>0 and (p/f).resolve().is_relative_to(p) for f in required)
    report = {"checks":checks,"actual_duration":actual_duration,"passed":all(checks.values()),"subjective_review":"See qa/review_log.md; metadata does not establish visual quality."}
    save(p/"qa/service-validation.json",report)
    if not report["passed"]:
        raise RuntimeError("Artifact validation failed: "+str(checks))
    return report
