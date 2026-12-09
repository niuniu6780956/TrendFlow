"""Visual-only edits cannot smuggle text, facts, timing or speech changes."""
import math
import re


def validate_visual_patch(chapter,patch):
    known={s['id'] for s in chapter.scenes}
    for sid,value in patch.get('scenes',{}).items():
        if sid not in known or set(value)-{'component','params'}:raise ValueError('Unknown shot or nonvisual patch')
        if value.get('component'):
            from .components import COMPONENTS
            if value['component'] not in COMPONENTS:raise ValueError('Unknown replacement component')
        params=value.get('params',{})
        if set(params)-{'position','easing','colors','entry','exit','size','caption_size','font'}:raise ValueError('Patch cannot change content, numbers, voice or timing')
        for k in ('entry','exit'):
            if k in params and params[k] not in ('slide','fade','none'):raise ValueError('Invalid entry/exit')
        if 'easing' in params and params['easing'] not in ('linear','cubic','sine'):raise ValueError('Invalid easing')
        if 'position' in params:
            if set(params['position'])-{'x','y'}:raise ValueError('Invalid position field')
            if any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>600 for v in params['position'].values()):raise ValueError('Position outside bounded visual range')
        if 'size' in params and (type(params['size']) not in (int,float) or not 32<=params['size']<=180):raise ValueError('Invalid text size')
        if 'caption_size' in params and (type(params['caption_size']) not in (int,float) or not 32<=params['caption_size']<=80):raise ValueError('Invalid subtitle size')
        if 'font' in params and not re.fullmatch('[A-Za-z0-9 _-]{1,60}',params['font']):raise ValueError('Invalid font')
        if 'colors' in params and (not 4<=len(params['colors'])<=8 or any(not re.fullmatch('#[0-9a-fA-F]{6}',c) for c in params['colors'])):raise ValueError('Invalid palette')
