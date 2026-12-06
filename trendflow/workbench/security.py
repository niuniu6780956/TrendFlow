"""Strict local-file capabilities; no browser-supplied absolute download path."""
import hashlib
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

MEDIA={'.mp4','.webm','.mov','.wav','.mp3','.m4a','.flac','.png','.jpg','.jpeg','.webp'}
TEXT={'.json','.md','.txt','.srt','.vtt','.js','.mjs','.css','.html','.svg'}
UPLOAD=MEDIA|TEXT|{'.ttf','.otf','.woff2'}


def storage_roots(root):
    root=Path(root)
    roots=[root/'reports',root/'output',root/'data/creative',root/'data/studio']
    if os.name=='nt':
        managed=Path('D:/TrendFlowWorkspace')
        if (managed/'.trendflow-owned-workspace').is_file():
            # Explicitly created application storage, never a junction permission.
            bounded_path(managed,[managed],directory=True);roots.append(managed)
    return roots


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


def public_name(path,root):
    parts=[p.casefold() for p in Path(path).relative_to(root).parts]
    if any(p in ('logs','config','.git') or p.startswith('.env') for p in parts) or parts[-1] in ('auth.json','credentials.json'):
        raise ValueError('Private file denied')


@contextmanager
def verified_stream(path,roots,expected=None):
    """Verify the opened object, not just its earlier pathname.

    Windows denies write/delete sharing until streaming completes. POSIX uses an
    anonymous disk snapshot so later in-place changes cannot alter served bytes.
    """
    path=bounded_path(path,roots);stream=None;snapshot=None
    try:
        if os.name=='nt':
            import ctypes,msvcrt
            from ctypes import wintypes
            kernel=ctypes.WinDLL('kernel32',use_last_error=True)
            kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];kernel.CreateFileW.restype=wintypes.HANDLE
            handle=kernel.CreateFileW(str(path),0x80000000,1,None,3,0x00200000,None)
            if handle==wintypes.HANDLE(-1).value:raise OSError('Local file is busy or unavailable')
            kernel.CloseHandle.argtypes=[wintypes.HANDLE]
            kernel.GetFinalPathNameByHandleW.argtypes=[wintypes.HANDLE,wintypes.LPWSTR,wintypes.DWORD,wintypes.DWORD]
            buffer=ctypes.create_unicode_buffer(32768)
            if not kernel.GetFinalPathNameByHandleW(handle,buffer,len(buffer),0):
                kernel.CloseHandle(handle);raise OSError('Cannot verify opened file')
            actual=buffer.value
            # Native extended path prefix is four characters: \\?\.
            if actual.startswith('\\\\?\\'):actual=actual[4:]
            try:bounded_path(actual,roots)
            except BaseException:kernel.CloseHandle(handle);raise
            stream=os.fdopen(msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY),'rb')
        else:
            fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0));stream=os.fdopen(fd,'rb')
            actual=Path('/proc/self/fd')/str(fd)
            if actual.exists():bounded_path(actual.resolve(),roots)
            snapshot=tempfile.TemporaryFile('w+b')
        if os.fstat(stream.fileno()).st_nlink>1:raise ValueError('Hard-linked media is not exposed; import an independent copy')
        h=hashlib.sha256()
        while chunk:=stream.read(1024*1024):
            h.update(chunk)
            if snapshot:snapshot.write(chunk)
        value=h.hexdigest()
        if expected and value!=expected:raise ValueError('文件内容已变化，请刷新并选择明确的新版本。')
        output=snapshot or stream;output.seek(0);yield output,value,Path(path)
    finally:
        if snapshot:snapshot.close()
        if stream:stream.close()
