"""Non-secret configuration, safe URLs, credential vault, and bounded diagnostics."""
import os
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode


def checked_url(url):
    p = urlsplit(url)
    if p.scheme not in ('https', 'http') or not p.hostname or p.username or p.password or p.fragment:
        raise ValueError('Expected HTTP(S) URL without credentials or fragment')
    if p.scheme == 'http' and p.hostname not in ('localhost', '127.0.0.1', '::1'):
        raise ValueError('Unencrypted HTTP is allowed only for local mock servers')
    if p.query:
        raise ValueError('Configure query authentication through auth, never inside URLs')
    return url


def safe_url(url):
    p = urlsplit(str(url))
    return urlunsplit((p.scheme, p.netloc.split('@')[-1], p.path,
                       urlencode([(k, '[REDACTED]') for k, _ in parse_qsl(p.query)]), ''))


def nonsecret(value):
    """Reject secret-bearing imports rather than silently persisting them."""
    if isinstance(value, dict):
        for k, v in value.items():
            if re.search(r'(?i)(api.?key|authorization|password|secret|access.?token|cookie)', k):
                raise ValueError('Secret-bearing configuration is forbidden; use credential setup')
            nonsecret(v)
    elif isinstance(value, list):
        for v in value: nonsecret(v)
    elif isinstance(value, str):
        if re.search(r'(?i)\b(sk-[\w-]{8,}|bearer\s+\S+)', value):
            raise ValueError('Secret-bearing configuration is forbidden')


class Vault:
    @staticmethod
    def valid_key(value):
        return isinstance(value, str) and bool(value.strip()) and all(32 < ord(c) < 127 for c in value.strip())

    def _target(self, ref):
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', ref):
            raise ValueError('Invalid credential reference')
        return 'TrendFlow/Gateway/' + ref

    def get(self, ref):
        target = self._target(ref)
        if os.name != 'nt': return None
        import win32cred
        try:
            blob = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC)['CredentialBlob']
        except Exception as exc:
            if getattr(exc, 'winerror', exc.args[0] if exc.args else None) == 1168: return None
            raise RuntimeError('Credential vault unavailable') from None
        value = blob.decode('utf-16-le') if isinstance(blob, bytes) else blob
        if not self.valid_key(value): raise GatewayError('invalid_stored_credential_reenter')
        return value

    def set(self, ref, key):
        target = self._target(ref)
        if os.name != 'nt': raise RuntimeError('Windows Credential Manager required')
        if not self.valid_key(key): raise ValueError('Invalid credential; control characters and embedded whitespace forbidden')
        import win32cred
        win32cred.CredWrite({'Type': win32cred.CRED_TYPE_GENERIC, 'TargetName': target,
                            'UserName': 'TrendFlow Gateway', 'CredentialBlob': key.strip(),
                            'Persist': win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)


class GatewayError(RuntimeError):
    def __init__(self, category, status=None, request_id=None, retry=False):
        self.diagnostic = dict(category=category, http_status=status,
                               request_id=request_id if request_id and re.fullmatch(r'[\w.-]{1,160}', request_id) else None,
                               retry_suggestion='Explicit bounded retry after inspection' if retry else 'Inspect configuration or provider response',
                               summary=category)
        self.usage = {}
        super().__init__(category)


def http_error(response):
    # Inspect the body only for classification; never include untrusted body text in diagnostics.
    body = response.text[:32768].lower()
    code = response.status_code
    category = {400: 'request_or_protocol', 401: 'authentication', 403: 'access_restricted',
                404: 'endpoint_or_model_missing', 429: 'rate_or_quota',
                500: 'upstream_failure', 502: 'upstream_failure', 503: 'upstream_failure'}.get(code, 'http_error')
    if 'no available accounts' in body: category = 'upstream_no_available_accounts'
    elif code == 429 and any(x in body for x in ('quota', 'balance', 'credit')): category = 'quota_exhausted'
    elif code == 404 and 'model' in body: category = 'model_resource_missing'
    elif code == 400 and 'unsupported' in body: category = 'protocol_or_capability_unsupported'
    request_id = response.headers.get('x-request-id') or response.headers.get('request-id')
    try:
        request = response.request
        sensitive = list(request.url.params.values())
        sensitive += [v for k, v in request.headers.items() if k.lower() not in ('host', 'accept', 'accept-encoding', 'connection', 'content-length', 'content-type', 'user-agent')]
        sensitive += [v.removeprefix('Bearer ') for v in sensitive]
        if request_id and any(v and v in request_id for v in sensitive): request_id = None
    except RuntimeError: pass
    return GatewayError(category, code, request_id, code in (429, 500, 502, 503))
