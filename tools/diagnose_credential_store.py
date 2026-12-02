"""Probe credential storage using non-secret text, never real provider credentials."""
import json
import uuid
import win32cred
target='TrendFlow/diagnostic/'+uuid.uuid4().hex
try:
    win32cred.CredWrite({'Type':win32cred.CRED_TYPE_GENERIC,'TargetName':target,
        'UserName':'diagnostic','CredentialBlob':'nonsecret-probe',
        'Persist':win32cred.CRED_PERSIST_LOCAL_MACHINE},0)
    data=win32cred.CredRead(target,win32cred.CRED_TYPE_GENERIC)
    print(json.dumps({'ok':True,'blob_type':type(data['CredentialBlob']).__name__}))
    win32cred.CredDelete(target,win32cred.CRED_TYPE_GENERIC)
except Exception as error:
    print(json.dumps({'ok':False,'type':type(error).__name__,'winerror':getattr(error,'winerror',None),'message':str(error)}))
