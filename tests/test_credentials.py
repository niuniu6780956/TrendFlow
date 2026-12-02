import sys
from types import SimpleNamespace
from trendflow import credentials

def test_windows_credential_write_uses_unicode(monkeypatch):
    stored={}
    fake=SimpleNamespace(CRED_TYPE_GENERIC=1,CRED_PERSIST_LOCAL_MACHINE=2,
        CredWrite=lambda value,flags:stored.update(value))
    monkeypatch.setitem(sys.modules,'win32cred',fake)
    monkeypatch.setattr(credentials.os,'name','nt')
    credentials.store_elevenlabs_key('  nonsecret-test  ')
    assert stored['CredentialBlob']=='nonsecret-test'
    assert isinstance(stored['CredentialBlob'],str)

def test_windows_credential_read_decodes_without_printing(monkeypatch):
    fake=SimpleNamespace(CRED_TYPE_GENERIC=1,CredRead=lambda *args:{'CredentialBlob':'nonsecret-test'.encode('utf-16-le')})
    monkeypatch.setitem(sys.modules,'win32cred',fake)
    monkeypatch.setattr(credentials.os,'name','nt')
    monkeypatch.delenv('ELEVENLABS_API_KEY',raising=False)
    assert credentials.elevenlabs_key()=='nonsecret-test'
