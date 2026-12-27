"""Member-only metrics API and opt-in HTTP execution boundary instrumentation."""
from time import perf_counter_ns
import re

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from .rate_control import reserve_operation
from .trace_context import ModelTraceCollector, collect_request_model_traces

from .observability import Operation, WorkspaceMetrics, TraceEvent, append_event, failure_code, load_metrics, log
from .workspace_api import authorized

router=APIRouter(prefix="/api/workspace")

@router.get("/metrics",response_model=WorkspaceMetrics)
def workspace_metrics(request: Request):
    with authorized(request) as (_,cursor,_):
        return load_metrics(cursor)

def request_operation(request: Request) -> Operation | None:
    if request.method!="POST":
        return None
    path=request.url.path
    if path=="/api/workspace/assessments":
        return Operation.ASSESSMENT_CREATE
    if re.fullmatch(r"/api/workspace/assessments/[^/]+/feedback",path):
        return Operation.ASSESSMENT_FEEDBACK
    if path=="/api/workspace/memory":
        return Operation.MEMORY_SAVE
    if path=="/api/workspace/memory/search":
        return Operation.MEMORY_SEARCH
    if path=="/api/workspace/documents":
        return Operation.CORPUS_INGEST
    if path=="/api/workspace/search":
        return Operation.CORPUS_SEARCH
    if re.fullmatch(r"/api/workspace/documents/[^/]+/embed",path):
        return Operation.DOCUMENT_EMBED
    if path=="/api/workspace/embedding-jobs":
        return Operation.EMBEDDING_ENQUEUE
    if re.fullmatch(r"/api/workspace/embedding-jobs/[^/]+/cancel",path):
        return Operation.EMBEDDING_CANCEL
    if path=="/api/workspace/agent-runs":
        return Operation.AGENT_RUN
    if re.fullmatch(r"/api/workspace/agent-runs/[^/]+/approve",path):
        return Operation.AGENT_APPROVE
    return None

def trace_outcome(response_status: int):
    if 200 <= response_status < 300:
        return "ok", None
    return failure_code(type("Status",(),{"status_code":response_status})())

def record_http_trace(request: Request, operation: Operation, duration_ms: float, status: str, error_code, model_traces: tuple[TraceEvent,...]):
    # Authentication must still be valid at persistence time. No raw input,
    # response, headers, IDs from the URL, or error detail is stored.
    store=getattr(request.app.state,"workspace",None)
    headers=request.headers.getlist("authorization")
    if store is None or len(headers)!=1:
        return
    scheme, _, token=headers[0].partition(" ")
    if scheme.lower()!="bearer" or not token:
        return
    from .workspace_store import AuthenticationError
    try:
        trace=TraceEvent(operation=operation,status=status,error_code=error_code,duration_ms=duration_ms)
        with store.scoped(token) as (cursor,principal):
            append_event(cursor,principal,trace)
            for model_trace in model_traces:
                append_event(cursor,principal,model_trace)
    except AuthenticationError:
        pass
    except Exception:
        log.warning("Workspace request trace could not be persisted")

def admit_http_request(request: Request, operation: Operation) -> bool | None:
    """Return None for invalid authentication; original endpoint returns 401."""
    store=getattr(request.app.state,"workspace",None)
    headers=request.headers.getlist("authorization")
    if store is None or len(headers)!=1:
        return None
    scheme, _, token=headers[0].partition(" ")
    if scheme.lower()!="bearer" or not token:
        return None
    from .workspace_store import AuthenticationError
    try:
        with store.scoped(token) as (cursor,principal):
            return reserve_operation(cursor,principal,operation)
    except AuthenticationError:
        return None


async def traced_response(request: Request, call_next):
    operation=request_operation(request)
    if operation is None or getattr(request.app.state,"workspace",None) is None:
        return await call_next(request)
    from psycopg import Error as DatabaseError
    start=perf_counter_ns()
    attributable=False
    collector=ModelTraceCollector()
    try:
        try:
            admitted=await run_in_threadpool(admit_http_request,request,operation)
        except DatabaseError:
            response=JSONResponse({"detail":"Workspace admission unavailable"},status_code=503)
        else:
            if admitted is False:
                response=JSONResponse({"detail":"Workspace request limit reached"},status_code=429,headers={"Retry-After":"60"})
            else:
                with collect_request_model_traces(collector):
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
            await run_in_threadpool(record_http_trace,request,operation,elapsed,status,error_code,collector.snapshot())
