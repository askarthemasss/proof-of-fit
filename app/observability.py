"""Bounded, member-scoped execution metadata; never records customer payloads."""
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from enum import Enum
import logging
import math
from time import perf_counter_ns
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

log = logging.getLogger(__name__)

class Operation(str, Enum):
    CORPUS_INGEST = "corpus_ingest"
    CORPUS_SEARCH = "corpus_search"
    DOCUMENT_EMBED = "document_embed"
    EMBEDDING_BATCH = "embedding_batch"
    RERANK_BATCH = "rerank_batch"
    AGENT_RUN = "agent_run"
    AGENT_APPROVE = "agent_approve"
    STRUCTURED_ATTEMPT = "structured_attempt"
    ASSESSMENT_CREATE = "assessment_create"
    ASSESSMENT_FEEDBACK = "assessment_feedback"
    MEMORY_SAVE = "memory_save"
    MEMORY_SEARCH = "memory_search"
    EMBEDDING_ENQUEUE = "embedding_enqueue"
    EMBEDDING_CANCEL = "embedding_cancel"
    EMBEDDING_WORKER = "embedding_worker"

VersionId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,95}$")]
TokenCount = Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)]
ErrorCode = Literal["invalid_input","not_allowed","not_found","conflict","unavailable","internal_error","invalid_output","timeout","adapter_error","rate_limited"]
CostSource = Literal["unmeasured","no_provider_charge","provider_reported"]
Money = Annotated[Decimal, Field(ge=0,max_digits=20,decimal_places=8,allow_inf_nan=False)]

class TraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    operation: Operation
    model_version: VersionId | None = None
    prompt_version: VersionId | None = None
    status: Literal["ok","rejected","error"]
    error_code: ErrorCode | None = None
    duration_ms: Annotated[float,Field(ge=0,le=86_400_000,allow_inf_nan=False)]
    input_tokens: TokenCount | None = None
    output_tokens: TokenCount | None = None
    cost_usd: Money | None = None
    cost_provenance: CostSource = "unmeasured"

    @model_validator(mode="after")
    def validate_provenance(self):
        if (self.status == "ok") != (self.error_code is None):
            raise ValueError("Status and error code must agree")
        if self.cost_provenance == "unmeasured" and self.cost_usd is not None:
            raise ValueError("Unmeasured cost must be null")
        if self.cost_provenance == "no_provider_charge" and self.cost_usd != 0:
            raise ValueError("Local no-provider-charge operation must explicitly report zero")
        if self.cost_provenance == "provider_reported" and self.cost_usd is None:
            raise ValueError("Provider-reported cost requires a value")
        return self


def verify_trace_table(cursor):
    """Called at API startup after runtime-role checks; fail closed on bad RLS."""
    cursor.execute("""SELECT c.relrowsecurity AND c.relforcerowsecurity
        AND NOT pg_has_role(current_user,c.relowner,'MEMBER')
        AND has_table_privilege(current_user,c.oid,'SELECT')
        AND has_table_privilege(current_user,c.oid,'INSERT')
        AND NOT has_table_privilege(current_user,c.oid,'UPDATE,DELETE,TRUNCATE') AS safe
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='proof_fit' AND c.relname='trace_event'""")
    row = cursor.fetchone()
    if not row or not row["safe"]:
        raise RuntimeError("Apply observability migration with forced RLS and append-only runtime privileges.")


def append_event(cursor, principal, event: TraceEvent):
    """Principal comes only from WorkspaceStore.scoped authentication."""
    cursor.execute("""INSERT INTO proof_fit.trace_event
        (id,tenant_id,member_id,operation,model_version,prompt_version,status,error_code,
         duration_ms,input_tokens,output_tokens,cost_usd,cost_provenance)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (uuid4(),principal["tenant_id"],principal["member_id"],event.operation.value,event.model_version,
         event.prompt_version,event.status,event.error_code,event.duration_ms,event.input_tokens,
         event.output_tokens,event.cost_usd,event.cost_provenance))


def failure_code(exc: Exception):
    # Do not persist class names, exception strings, HTTP detail, or payloads.
    status = getattr(exc,"status_code",None)
    if isinstance(status,int) and 400 <= status < 500:
        return "rejected", {401:"not_allowed",403:"not_allowed",404:"not_found",409:"conflict",429:"rate_limited"}.get(status,"invalid_input")
    if status==503:
        return "error", "unavailable"
    if isinstance(exc,TimeoutError):
        return "error", "timeout"
    return "error", "internal_error"


@contextmanager
def observe_workspace(request, operation: Operation, *, model_version=None, prompt_version=None,
                      cost_provenance: CostSource="unmeasured"):
    """Time a synchronous workspace action, including DB commit and failures.

    Only authenticated member requests can create trace rows. The separate,
    freshly authorized transaction permits error recording after rollback.
    Telemetry failure never changes the primary outcome or retries an action.
    """
    store = getattr(request.app.state,"workspace",None)
    auth = request.headers.getlist("authorization")
    token = None
    if len(auth)==1:
        scheme, _, candidate = auth[0].partition(" ")
        if scheme.lower()=="bearer" and candidate:
            token = candidate
    started = perf_counter_ns()
    status, error_code = "ok", None
    attributable = False
    try:
        yield
        attributable = True
    except Exception as exc:
        status, error_code = failure_code(exc)
        attributable = True
        raise
    finally:
        elapsed = (perf_counter_ns()-started)/1_000_000
        if attributable and store is not None and token is not None:
            from .workspace_store import AuthenticationError
            try:
                event = TraceEvent(operation=operation,model_version=model_version,prompt_version=prompt_version,
                    status=status,error_code=error_code,duration_ms=elapsed,cost_provenance=cost_provenance,
                    cost_usd=Decimal(0) if cost_provenance=="no_provider_charge" else None)
                with store.scoped(token) as (cursor, principal):
                    append_event(cursor, principal, event)
            except AuthenticationError:
                # Invalid/revoked tokens have no attributable member scope.
                pass
            except Exception:
                log.warning("Workspace trace could not be persisted")


MAX_METRIC_EVENTS = 1000
class OperationMetrics(BaseModel):
    operation: Operation
    model_version: VersionId | None = None
    prompt_version: VersionId | None = None
    events: int
    failed: int
    rejected: int
    p95_latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    input_tokens_measured: int
    output_tokens_measured: int
    known_cost_usd: Decimal | None
    cost_measured: int

class WorkspaceMetrics(BaseModel):
    window_hours: int = 24
    max_events: int = MAX_METRIC_EVENTS
    truncated: bool
    event_count: int
    newest_at: datetime | None
    oldest_at: datetime | None
    operations: list[OperationMetrics]


def summarize(rows: list[dict], *, limit=MAX_METRIC_EVENTS) -> WorkspaceMetrics:
    selected = rows[:limit]
    grouped = defaultdict(list)
    for row in selected:
        key=(row["operation"],row.get("model_version"),row.get("prompt_version"))
        grouped[key].append(row)
    result=[]
    for (operation,model_version,prompt_version), items in sorted(grouped.items(),key=lambda pair:tuple(v or "" for v in pair[0])):
        input_counts=[r["input_tokens"] for r in items if r["input_tokens"] is not None]
        output_counts=[r["output_tokens"] for r in items if r["output_tokens"] is not None]
        costs=[r["cost_usd"] for r in items if r["cost_usd"] is not None]
        ordered=sorted(r["duration_ms"] for r in items)
        result.append(OperationMetrics(operation=operation,model_version=model_version,prompt_version=prompt_version,events=len(items),failed=sum(r["status"]=="error" for r in items),
            rejected=sum(r["status"]=="rejected" for r in items),p95_latency_ms=ordered[math.ceil(.95*len(items))-1],
            input_tokens=sum(input_counts) if input_counts else None,output_tokens=sum(output_counts) if output_counts else None,
            input_tokens_measured=len(input_counts),output_tokens_measured=len(output_counts),
            known_cost_usd=sum(costs,Decimal(0)) if costs else None,cost_measured=len(costs)))
    return WorkspaceMetrics(max_events=limit,truncated=len(rows)>limit,event_count=len(selected),
        newest_at=selected[0]["created_at"] if selected else None,oldest_at=selected[-1]["created_at"] if selected else None,
        operations=result)


def load_metrics(cursor) -> WorkspaceMetrics:
    cursor.execute("""SELECT operation,model_version,prompt_version,status,duration_ms,input_tokens,output_tokens,cost_usd,created_at
        FROM proof_fit.trace_event WHERE created_at >= statement_timestamp()-interval '24 hours'
        ORDER BY created_at DESC,id DESC LIMIT %s""",(MAX_METRIC_EVENTS+1,))
    return summarize(cursor.fetchall())
