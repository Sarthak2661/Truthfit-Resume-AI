from contextvars import ContextVar
from contextlib import contextmanager

meter = ContextVar("meter", default=None)


@contextmanager
def metering(provider, model):
    callback = meter.get()
    yield callback(provider, model) if callback else lambda response: None
