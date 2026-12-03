"""Task-local host diagnostics hook; no observation unless a caller explicitly installs one."""
from contextvars import ContextVar

response_observer = ContextVar('gateway_response_observer',default=None)
request_observer = ContextVar('gateway_request_observer',default=None)
