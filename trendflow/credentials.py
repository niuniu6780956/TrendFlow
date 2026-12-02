"""Provider credentials stay in the current user's OS vault, never in task JSON."""
import os

TARGET='TrendFlow/ElevenLabs/API-Key'
MINIMAX_TARGET='TrendFlow/MiniMax/API-Key'

def elevenlabs_key():
    value=os.getenv('ELEVENLABS_API_KEY')
    if value: return value
    if os.name!='nt': return None
    try:
        import win32cred
        blob=win32cred.CredRead(TARGET,win32cred.CRED_TYPE_GENERIC)['CredentialBlob']
        return blob.decode('utf-16-le') if isinstance(blob,bytes) else blob
    except Exception:
        return None

def store_elevenlabs_key(value):
    if os.name!='nt': raise RuntimeError('Windows Credential Manager is required')
    if not value.strip(): raise ValueError('Empty API Key')
    import win32cred
    win32cred.CredWrite({'Type':win32cred.CRED_TYPE_GENERIC,'TargetName':TARGET,
                        'UserName':'ElevenLabs API','CredentialBlob':value.strip(),
                        'Persist':win32cred.CRED_PERSIST_LOCAL_MACHINE},0)

def minimax_key():
    value=os.getenv('MINIMAX_API_KEY')
    if value: return value
    if os.name!='nt': return None
    try:
        import win32cred
        blob=win32cred.CredRead(MINIMAX_TARGET,win32cred.CRED_TYPE_GENERIC)['CredentialBlob']
        return blob.decode('utf-16-le') if isinstance(blob,bytes) else blob
    except Exception:
        return None

def store_minimax_key(value):
    if os.name!='nt': raise RuntimeError('Windows Credential Manager is required')
    if not value.strip(): raise ValueError('Empty API Key')
    import win32cred
    win32cred.CredWrite({'Type':win32cred.CRED_TYPE_GENERIC,'TargetName':MINIMAX_TARGET,
                        'UserName':'MiniMax API','CredentialBlob':value.strip(),
                        'Persist':win32cred.CRED_PERSIST_LOCAL_MACHINE},0)
