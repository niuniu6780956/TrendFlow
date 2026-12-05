"""Strict local-file capabilities; no browser-supplied absolute download path."""
import hashlib
import os
import re
from pathlib import Path

MEDIA={'.mp4','.webm','.mov','.wav','.mp3','.m4a','.flac','.png','.jpg','.jpeg','.webp'}
TEXT={'.json','.md','.txt','.srt','.vtt','.js','.mjs','.css','.html','.svg'}
UPLOAD=MEDIA|TEXT|{'.ttf','.otf','.woff2'}


def bounded_path(path,roots,*,exists=True,directory=False):
    p=Path(os.path.abspath(path));allowed=None
    for root in roots:
        root=Path(os.path.abspath(root))
        if p.is_relative_to(root):allowed=root;break
    if allowed is None:raise ValueError('File outside approved local storage')
    # Windows junctions can fail realpath. Refuse all reparse components first.
    cursor=allowed
    for part in (Path(),*p.relative_to(allowed).parts):
        if part!=Path():cursor=cursor/part
        try:s=cursor.lstat()
        except FileNotFoundError:
            if exists:raise ValueError('Local file missing') from None
            continue
        if cursor.is_symlink() or getattr(s,'st_file_attributes',0)&0x400:raise ValueError('Reparse path denied')
    resolved=p.resolve(strict=exists)
    if not any(resolved.is_relative_to(Path(r).resolve()) for r in roots):raise ValueError('Resolved path escaped approved storage')
    if exists and not (resolved.is_dir() if directory else resolved.is_file()):raise ValueError('Expected a local directory' if directory else 'Expected a local file')
    return resolved


def redacted(value):
    """Never return raw provider errors/logs or credential-like fields."""
    if isinstance(value,dict):return {k:redacted(v) for k,v in value.items() if not re.search(r'(?i)api.?key|secret|password|credential|authorization|access.?token',k)}
    if isinstance(value,list):return [redacted(x) for x in value]
    if isinstance(value,str):
        value=re.sub(r'(?i)\b(?:sk-|ghp_|github_pat_)[A-Za-z0-9_\-]{12,}','[redacted]',value)
        return re.sub(r'(?i)(Bearer\s+)[^\s"\']+',r'\1[redacted]',value)
    return value


def identity(path):return hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest()[:24]
