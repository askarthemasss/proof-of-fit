"""A bounded, scripted agent workflow with transactional owner approval.

There is no LLM invocation or general-purpose execution. Raw queries and source
text are not retained in the receipts; hashes are integrity identifiers, not
anonymization. The only effect is a local evidence note.
"""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

import anyio
from psycopg.types.json import Jsonb
from pydantic import Field

from .guarded_mcp import (
    Strict, Hash, Citation, CitationList, NoteSaved, Trace, ProtocolError,
    canonical_hash, build_search_server, build_save_server, execute_tool,
)
from .retrieval import SearchRequest

PLAN = (
    "Retrieve up to 3 citations using the permitted read-only MCP corpus tool.",
    "Validate structured citations; abstain if there are no matching chunks.",
    "Request explicit approval of the exact local evidence-note effect.",
    "Only after approval, save that note through the guarded MCP tool.",
)
MODE = "scripted_mcp_no_model"

class RunCreate(SearchRequest):
    # UUID is chosen by the caller before submission; retries reuse it.
    run_id: UUID
    limit: Literal[3] = 3
    mode: Literal["lexical"] = "lexical"  # fixed capability, never silently accept another mode

class Approval(Strict):
    effect_sha256: Hash

class RunView(Strict):
    id: UUID
    mode: Literal["scripted_mcp_no_model"] = MODE
    plan: tuple[str, ...] = PLAN
    source_version: str
    state: Literal["awaiting_approval","no_match","failed","saved"]
    citations: list[Citation] = Field(max_length=3)
    trace: list[Trace] = Field(max_length=3)
    effect_sha256: Hash | None
    created_at: datetime
    approval_expires_at: datetime

class Conflict(Exception):
    pass

class Absent(Exception):
    pass

def validate_agent_role(store):
    with store.connect() as connection, connection.cursor() as cursor:
        cursor.execute("""SELECT count(*) AS protected FROM pg_class c
            JOIN pg_namespace n ON c.relnamespace=n.oid
            WHERE n.nspname='proof_fit' AND c.relname IN ('agent_run','agent_note')
            AND c.relrowsecurity AND c.relforcerowsecurity
            AND NOT pg_has_role(current_user,c.relowner,'MEMBER')""")
        if cursor.fetchone()["protected"] != 2:
            raise RuntimeError("Apply the guarded agent migration with forced RLS.")

def view(row):
    return RunView(**{k:v for k,v in row.items() if k in RunView.model_fields})

def get_run(cursor, run_id, lock=False):
    # RLS applies both tenant and member; an absent and forbidden identifier
    # produce the same result. Never accept an arbitrary scope from request data.
    cursor.execute("""SELECT id,request_sha256,source_version,state,citations,trace,
        effect_sha256,created_at,approval_expires_at FROM proof_fit.agent_run WHERE id=%s"""
        + (" FOR UPDATE" if lock else ""), (run_id,))
    return cursor.fetchone()

def list_runs(cursor):
    cursor.execute("""SELECT id,source_version,state,citations,trace,effect_sha256,
        created_at,approval_expires_at FROM proof_fit.agent_run
        WHERE state<>'planning' ORDER BY created_at DESC,id LIMIT 30""")
    return [view(row) for row in cursor.fetchall()]

def effect_digest(principal, run_id, version, citations):
    return canonical_hash({
        "intent":"save_local_evidence_note",
        "tenant_id":str(principal["tenant_id"]),
        "member_id":str(principal["member_id"]),
        "run_id":str(run_id),
        "source_version":version,
        "citations":[c.model_dump(mode="json") for c in citations],
    })

def persist_run(cursor, run_id, state, citations, trace, digest):
    cursor.execute("""UPDATE proof_fit.agent_run SET state=%s,citations=%s,trace=%s,
        effect_sha256=%s WHERE id=%s""",
        (state, Jsonb([c.model_dump(mode="json") for c in citations]),
         Jsonb([t.model_dump(mode="json") for t in trace]), digest,run_id))
    return view(get_run(cursor,run_id))

def start_run(cursor, principal, body:RunCreate):
    request_digest=canonical_hash(body)
    cursor.execute("""INSERT INTO proof_fit.agent_run
        (tenant_id,member_id,id,request_sha256,source_version,state)
        VALUES (%s,%s,%s,%s,%s,'planning')
        ON CONFLICT (tenant_id,member_id,id) DO NOTHING RETURNING id""",
        (principal["tenant_id"],principal["member_id"],body.run_id,request_digest,body.source_version))
    if not cursor.fetchone():
        row=get_run(cursor,body.run_id)
        if row is None or row["request_sha256"]!=request_digest:
            raise Conflict("Run identifier already used for a different request")
        return view(row)
    trace=[]
    try:
        # A failed read can abort SQL. A nested transaction rolls back the
        # read attempt so that a failed receipt (not a false success) can persist.
        with cursor.connection.transaction():
            cursor.execute("SELECT set_config('statement_timeout','3000',true)")
            result=anyio.run(execute_tool, build_search_server(cursor), "search_corpus",
                             {"query":body.query,"source_version":body.source_version},
                             CitationList, True, trace)
    except ProtocolError:
        return persist_run(cursor,body.run_id,"failed",[],trace,None)
    citations=result.citations
    if not citations:
        return persist_run(cursor,body.run_id,"no_match",[],trace,None)
    return persist_run(cursor,body.run_id,"awaiting_approval",citations,trace,
                       effect_digest(principal,body.run_id,body.source_version,citations))

def approve_run(cursor, principal, run_id, body:Approval):
    # Serialize concurrent approvals; run and note commit in the same transaction.
    row=get_run(cursor,run_id,lock=True)
    if row is None:
        raise Absent
    expected=row["effect_sha256"]
    if expected is None or body.effect_sha256!=expected:
        raise Conflict("Approval does not match the proposed exact effect")
    if row["state"]=="saved":
        return view(row)  # same approved effect, already committed
    if row["state"]!="awaiting_approval" or row["approval_expires_at"]<=datetime.now(timezone.utc):
        raise Conflict("No current approval is pending")
    citations=CitationList(citations=row["citations"]).citations
    if effect_digest(principal,run_id,row["source_version"],citations)!=expected:
        raise Conflict("Stored effect is inconsistent")
    trace=[Trace(**item) for item in row["trace"]]
    def save():
        cursor.execute("""INSERT INTO proof_fit.agent_note
            (tenant_id,member_id,run_id,effect_sha256,citations)
            VALUES (%s,%s,%s,%s,%s)""",
            (principal["tenant_id"],principal["member_id"],run_id,expected,Jsonb(row["citations"])))
    # If the tool response cannot be verified, propagate and roll back the
    # transaction. A subsequent owner-authorized retry is safe and digest-bound.
    cursor.execute("SELECT set_config('statement_timeout','3000',true)")
    result=anyio.run(execute_tool,build_save_server(save,run_id,expected),"save_evidence_note",
                     {"run_id":str(run_id),"effect_sha256":expected},NoteSaved,False,trace)
    if result.run_id!=run_id or result.effect_sha256!=expected:
        raise ProtocolError("Saved effect receipt mismatch")
    return persist_run(cursor,run_id,"saved",citations,trace,expected)
