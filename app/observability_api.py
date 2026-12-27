"""Member-only metrics API and opt-in HTTP execution boundary instrumentation."""
from time import perf_counter_ns

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from .observability import Operation, WorkspaceMetrics, TraceEvent, append_event, failure_code, load_metrics, log
from .workspace_api import authorized
from .workspace_store import AuthenticationError

router=APIRouter(prefix="/api/workspace")

@router.get("/metrics",response_model=WorkspaceMetrics)
def workspace_metrics(request: Request):
    with authorized(request) as (_,cursor,_):
        return load_metrics(cursor)

def request_operation(request: Request) -> Operation | None:
    if request.method!="POST":
        return None
    path=request.url.path
    if path=="/api/workspace/documents":
        return Operation.CORPUS_INGEST
    if path=="/api/workspace/search":
        return Operation.CORPUS_SEARCH
    return None

def trace_outcome(response_status: int):
    if 200 <= response_status < 300:
        return "ok", None
    return failure_code(type("Status",(),{"status_code":response_status})())

def record_http_trace(request: Request, operation: Operation, duration_ms: float, status: str, error_code):
    # Authentication must still be valid at persistence time. No raw input,
    # response, headers, IDs from the URL, or error detail is stored.
    store=getattr(request.app.state,"workspace",None)
    headers=request.headers.getlist("authorization")
    if store is None or len(headers)!=1:
        return
    scheme, _, token=headers[0].partition(" ")
    if scheme.lower()!="bearer" or not token:
        return
    try:
        trace=TraceEvent(operation=operation,status=status,error_code=error_code,duration_ms=duration_ms)
        with store.scoped(token) as (cursor,principal):
            append_event(cursor,principal,trace)
    except AuthenticationError:
        pass
    except Exception:
        log.warning("Workspace request trace could not be persisted")

async def traced_response(request: Request, call_next):
    operation=request_operation(request)
    if operation is None:
        return await call_next(request)
    start=perf_counter_ns()
    attributable=False
    try:
        response=await call_next(request)
        status,error_code=trace_outcome(response.status_code)
        attributable=True
        return response
    except Exception as exc:
        status,error_code=failure_code(exc)
        attributable=True
        raise
    finally:
        if attributable:
            elapsed=(perf_counter_ns()-start)/1_000_000
            # DB I/O runs off the event loop. Its failure cannot retry or mask
            # primary execution; response delivery itself isn't measured.
            await run_in_threadpool(record_http_trace,request,operation,elapsed,status,error_code)
