"""Run bounded PostgreSQL embedding jobs for one authenticated workspace member.

No central admin worker, external model provider, or background daemon is started.
"""
import argparse
import json
from os import environ
from pathlib import Path
from time import perf_counter_ns
from decimal import Decimal

import psycopg
from .embedding_queue import claim, execute_claim, fail_claim, validate_queue_role
from .semantic_models import LocalModels, ModelUnavailable
from .workspace_store import AuthenticationError, WorkspaceStore
from .observability import append_event, Operation, TraceEvent, log
from .rate_control import reserve_operation
from .trace_context import ModelTraceCollector, collect_request_model_traces


class WorkerBudgetExceeded(Exception):
    pass


def _record(store,token,outcome,started,collector):
    status,error = {
        "succeeded":("ok",None),"rate_limited":("rejected","rate_limited"),
        "attempt_failed":("error","internal_error"),"lease_lost":("error","conflict")
    }[outcome]
    try:
        event=TraceEvent(operation=Operation.EMBEDDING_WORKER,status=status,error_code=error,
            duration_ms=(perf_counter_ns()-started)/1_000_000,cost_usd=Decimal(0),
            cost_provenance="no_provider_charge")
        with store.scoped(token) as (cursor,principal):
            append_event(cursor,principal,event)
            for trace in collector.snapshot():
                append_event(cursor,principal,trace)
    except AuthenticationError:
        pass
    except Exception:
        log.warning("Embedding worker trace could not be persisted")


def work_once(store, token, models):
    started=perf_counter_ns()
    collector=ModelTraceCollector()
    try:
        with store.scoped(token) as (cursor,principal):
            ticket = claim(cursor,principal)
            # Reuse sync embedding admission so background execution is not
            # a way around the existing per-member local model budget.
            if ticket and not reserve_operation(cursor,principal,Operation.DOCUMENT_EMBED):
                raise WorkerBudgetExceeded
    except WorkerBudgetExceeded:
        # Claim is rolled back as well: no attempt consumed by rate rejection.
        _record(store,token,"rate_limited",started,collector)
        return "rate_limited"
    if ticket is None:
        return "idle"
    with collect_request_model_traces(collector):
        outcome=_execute(store,token,models,ticket)
    _record(store,token,outcome,started,collector)
    return outcome


def _execute(store,token,models,ticket):
    try:
        with store.scoped(token) as (cursor,principal):
            completed = execute_claim(cursor,principal,ticket,models)
        return "succeeded" if completed else "lease_lost"
    except AuthenticationError:
        raise
    except ModelUnavailable:
        code = "model_unavailable"
    except psycopg.Error:
        code = "storage_error"
    except Exception:
        code = "unexpected_error"
    # The execution transaction has already rolled back; never log exception
    # text, document contents, database DSNs, or the internal lease token.
    with store.scoped(token) as (cursor,_):
        recorded = fail_claim(cursor,ticket,code)
    return "attempt_failed" if recorded else "lease_lost"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-jobs",type=int,default=1,
                        help="Maximum claimed attempts before exiting (1–20; stops on empty queue)")
    args = parser.parse_args()
    if not 1<=args.max_jobs<=20:
        parser.error("--max-jobs must be between 1 and 20")
    dsn = environ.get("PROOF_FIT_DATABASE_URL")
    token = environ.get("PROOF_FIT_WORKER_TOKEN")
    model_dir = environ.get("PROOF_FIT_MODEL_DIR")
    if not all((dsn,token,model_dir)):
        parser.error("Set database URL, worker token and pinned local model directory in private environment")
    try:
        store = WorkspaceStore(dsn)
        store.validate_role()
        validate_queue_role(store)
        with store.scoped(token):
            pass
        models = LocalModels(Path(model_dir))
        outcomes = []
        for _ in range(args.max_jobs):
            outcome = work_once(store,token,models)
            outcomes.append(outcome)
            if outcome in ("idle","rate_limited"):
                break
        print(json.dumps({"outcomes":outcomes}))
        if any(value not in ("idle","succeeded") for value in outcomes):
            return 1
        return 0
    except Exception:
        parser.exit(1,"Embedding worker unavailable; inspect private configuration or scoped job status.\n")


if __name__ == "__main__":
    raise SystemExit(main())
