"""Durable control requests; cancellation is acknowledged only at a safe boundary."""
import contextvars
import json
import time
from pathlib import Path
from .jobs import connect,load,transition

CURRENT=contextvars.ContextVar('studio_job_control',default=None)


class Cancelled(BaseException):pass


def checkpoint():
    control=CURRENT.get()
    if control:control.checkpoint()


def request(db,jid,action):
    if action not in ('pause','resume','cancel'):raise ValueError('Unknown job control')
    job=load(db,jid)
    if not job:raise ValueError('Unknown job')
    from .jobs import TERMINAL
    if job['status'] in TERMINAL:raise ValueError('Final job cannot change; resume needs a new checkpoint run')
    if job.get('desired')=='cancel' and action!='cancel':raise ValueError('Cancellation cannot be revoked')
    if action=='resume' and job['status'] not in ('paused','pause_requested'):raise ValueError('Only a paused worker can resume scheduling')
    return transition(db,jid,{'pause':'pause_requested','resume':'running','cancel':'cancel_requested'}[action],
        desired={'pause':'pause','resume':'run','cancel':'cancel'}[action],_control_ack=True,
        control_requested_at=time.time(),control_note='暂停在操作边界生效；远程请求在途取消不能保证免计费。')


class JobControl:
    def __init__(self,db_path,jid):self.db_path=Path(db_path);self.jid=jid;self.app=None
    def __enter__(self):self.token=CURRENT.set(self);return self
    def __exit__(self,*args):CURRENT.reset(self.token)
    def desired(self):
        db=connect(self.db_path)
        try:
            row=load(db,self.jid)
            return row.get('desired','run') if row else 'cancel'
        finally:db.close()
    def mark(self,status,**details):
        db=connect(self.db_path)
        try:return transition(db,self.jid,status,**details)
        finally:db.close()
    def checkpoint(self):
        desired=self.desired()
        if desired=='cancel':raise Cancelled('用户请求取消；已到安全边界，未启动下一任务。')
        if desired=='pause':
            self.mark('paused',_control_ack=True,reason='当前操作已结束，后续调度已暂停。')
            while self.desired()=='pause':time.sleep(.2)
            if self.desired()=='cancel':raise Cancelled('用户取消已暂停任务。')
            self.mark('running',_control_ack=True,reason=None)
