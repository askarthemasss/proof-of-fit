"""Request-local bounded model metadata collection, no payloads and no fake usage."""
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from threading import Lock
from time import perf_counter_ns

from .observability import Operation, TraceEvent, log

MAX_BATCH_EVENTS=64

class ModelTraceCollector:
    def __init__(self):
        self._events=[]
        self._lock=Lock()
    def append(self,event:TraceEvent):
        with self._lock:
            if len(self._events)<MAX_BATCH_EVENTS:
                self._events.append(event)
            else:
                log.warning("Model trace per-request limit reached")
    def snapshot(self):
        with self._lock:
            return tuple(self._events)

_current: ContextVar[ModelTraceCollector|None]=ContextVar("workspace_model_traces",default=None)

@contextmanager
def collect_request_model_traces(collector:ModelTraceCollector):
    token=_current.set(collector)
    try:
        yield
    finally:
        _current.reset(token)

@contextmanager
def observe_local_model_batch(operation:Operation,model_version:str):
    """Record actual local inference batch latency and optional tokenized inputs.

    The caller supplies a measured count after tokenization, not an estimate.
    Embeddings and rerank logits are non-generative: output tokens stay null.
    No provider charge means local execution makes no provider API charge;
    CPU/memory/hosting cost is not measured.
    """
    collector=_current.get()
    if collector is None:
        yield lambda count:None
        return
    started=perf_counter_ns()
    input_tokens=None
    def measured_tokens(count):
        nonlocal input_tokens
        if type(count) is int and 0<=count<=1_000_000_000:
            input_tokens=count
    attributable=False
    status,error_code="ok",None
    try:
        yield measured_tokens
        attributable=True
    except Exception:
        status,error_code="error","adapter_error"
        attributable=True
        raise
    finally:
        if attributable:
            try:
                item=TraceEvent(operation=operation,model_version=model_version,
                    status=status,error_code=error_code,duration_ms=(perf_counter_ns()-started)/1_000_000,
                    input_tokens=input_tokens,output_tokens=None,
                    cost_usd=Decimal(0),cost_provenance="no_provider_charge")
                collector.append(item)
            except Exception:
                log.warning("Local model trace could not be collected")
