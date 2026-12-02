"""Rebuild commissioned sources with locked existing audio, no model/API calls."""
import argparse
import hashlib
from pathlib import Path

from trendflow.config import ROOT
from trendflow.render_bridge import RenderBridge
from trendflow.production.services import read
from trendflow.validation import validate_video


def main():
    parser=argparse.ArgumentParser();parser.add_argument('workspace',type=Path);args=parser.parse_args();p=args.workspace.resolve()
    if not p.is_relative_to(ROOT):raise ValueError('Rebuild workspace must remain inside the project')
    engine=p/'tools/render.mjs'
    if hashlib.sha256(engine.read_bytes()).digest()!=hashlib.sha256((ROOT/'trendflow/render.mjs').read_bytes()).digest():raise ValueError('Renderer must match the supervisor-owned validated engine')
    import uuid,imageio_ffmpeg
    result=RenderBridge(p).render({'id':uuid.uuid4().hex,'mode':'final'})
    if not result['passed']:raise RuntimeError('Render failed; see workspace logs')
    print(validate_video(p,read(p/'requirements/request.json'),imageio_ffmpeg.get_ffmpeg_exe()))


if __name__=='__main__':main()
