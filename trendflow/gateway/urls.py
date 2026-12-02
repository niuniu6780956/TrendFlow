import re
from urllib.parse import urlsplit, urlunsplit, quote
from .security import checked_url


def endpoint(base, protocol, model='', stream=False, override=None, discover=False):
    if override: return checked_url(override)
    checked_url(base)
    p = urlsplit(base); path = p.path.rstrip('/')
    path = re.sub(r'/(chat/completions|responses|messages|models/[^/]+:(?:streamGenerateContent|generateContent))$', '', path)
    if protocol == 'custom' and not discover: raise ValueError('Custom protocol requires explicit endpoint')
    if protocol == 'gemini':
        if not re.search(r'/v\d+(?:beta\d*|alpha\d*)?$', path): path += '/v1beta'
        suffix = '/models' if discover else '/models/' + quote(model.removeprefix('models/'), safe='') + (':streamGenerateContent' if stream else ':generateContent')
    else:
        if not re.search(r'/v\d+(?:beta\d*)?$', path): path += '/v1'
        suffix = '/models' if discover else {'chat': '/chat/completions', 'responses': '/responses', 'anthropic': '/messages'}[protocol]
    return urlunsplit((p.scheme, p.netloc, path + suffix, '', ''))
