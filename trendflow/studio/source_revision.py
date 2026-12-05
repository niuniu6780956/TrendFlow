"""Hash-bound chapter source patches under the existing render sandbox."""
from pathlib import Path
from .imports import ImportedFile


def source_files(app,ch,patch=None):
    revision=app.state()['revisions'].get(ch.id,{}) if patch is None else patch
    result=dict(ch.source_files)
    for relative,value in revision.get('source_files',{}).items():
        p=Path(relative)
        if p.is_absolute() or '..' in p.parts or not p.parts or p.parts[0] not in ('src','assets'):
            raise ValueError('Source patch escapes render input directories')
        if p.suffix.lower() not in ('.js','.mjs','.html','.css','.json','.svg','.png','.jpg','.jpeg','.webp','.ttf','.otf','.woff2','.txt'):
            raise ValueError('Unsupported source patch file')
        ref=ImportedFile.model_validate(value);ref.verify();result[relative]=ref
    return result


def effective_chapter(app,ch):
    return ch.model_copy(update={'source_files':source_files(app,ch)}) if app.manifest.entry_stage=='source' else ch
