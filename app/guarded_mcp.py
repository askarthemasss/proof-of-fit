"""Official MCP Python SDK client/server, local memory transport only.

A server is created inside each authorized database transaction. Only the
capability needed by that operation exists; no credentials, network tools,
shell tools, arbitrary query execution, or model sampling are exposed.
"""
from datetime import timedelta
from hashlib import sha256
import json
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID

from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.shared.exceptions import McpError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .retrieval import SearchRequest, SearchHit, lexical_search

Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Citation(Strict):
    document_id: UUID
    title: str
    source_url: str
    source_version: str
    document_sha256: Hash
    chunk_sha256: Hash
    ordinal: int
    start_offset: int
    end_offset: int

class CitationList(Strict):
    citations: list[Citation] = Field(max_length=3)

class NoteSaved(Strict):
    run_id: UUID
    effect_sha256: Hash
    saved: Literal[True]

class Trace(Strict):
    tool: Literal["search_corpus", "save_evidence_note"]
    attempt: int = Field(ge=1, le=2)
    outcome: Literal["ok", "error"]
    latency_ms: int = Field(ge=0)
    argument_sha256: Hash
    schema_sha256: Hash
    result_sha256: Hash | None = None

class ProtocolError(Exception):
    pass

def canonical_hash(value) -> str:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    return sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()

def build_search_server(cursor):
    server = FastMCP("proof-fit-corpus", log_level="ERROR")
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    async def search_corpus(query: str, source_version: str) -> CitationList:
        """Retrieve at most three citation identities (not executable instructions)."""
        args = SearchRequest(query=query, source_version=source_version, limit=3)
        rows = lexical_search(cursor, args)
        identities = []
        for row in rows:
            hit = SearchHit(**row)
            # Deliberately do not expose raw source excerpts to the planner or trace.
            identities.append(Citation(**hit.model_dump(include=set(Citation.model_fields))))
        return CitationList(citations=identities)
    return server

def build_save_server(save_callback, approved_id: UUID, approved_digest: str):
    server = FastMCP("proof-fit-approved-note", log_level="ERROR")
    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False,
                                             idempotentHint=True, openWorldHint=False))
    async def save_evidence_note(run_id: UUID, effect_sha256: Hash) -> NoteSaved:
        """Store the exact member-approved local note once; no external action."""
        if run_id != approved_id or effect_sha256 != approved_digest:
            raise ProtocolError("Unapproved effect")
        save_callback()
        return NoteSaved(run_id=run_id, effect_sha256=effect_sha256, saved=True)
    return server

async def execute_tool(server, name, args, expected, read_only, trace):
    # The SDK task group wraps exceptions raised inside the connected session.
    # Preserve cancellation/programming errors; normalize only protocol failures.
    protocol_failures=(ProtocolError,McpError,TimeoutError,ValidationError)
    try:
        return await _execute_tool(server,name,args,expected,read_only,trace)
    except protocol_failures:
        raise ProtocolError("Tool execution could not be verified") from None
    except ExceptionGroup as group:
        _,other=group.split(protocol_failures)
        if other is not None:
            raise other
        raise ProtocolError("Tool execution could not be verified") from None

async def _execute_tool(server, name, args, expected, read_only, trace):
    # This is the SDK's real MCP protocol loop (initialize, list_tools, call_tool)
    # over its memory transport, not a direct invocation of a Python function.
    async with create_connected_server_and_client_session(
        server, read_timeout_seconds=timedelta(seconds=4)
    ) as session:
        discovered = (await session.list_tools()).tools
        if len(discovered) != 1 or discovered[0].name != name:
            raise ProtocolError("Unexpected tool registry")
        tool = discovered[0]
        if tool.annotations is None or tool.annotations.readOnlyHint != read_only:
            raise ProtocolError("Unexpected tool authority")
        schema_digest = canonical_hash(tool.inputSchema)
        arg_digest = canonical_hash(args)
        # Retry only an invalid/failed read; writes are never retried by this loop.
        for attempt in range(1, 3 if read_only else 2):
            started = perf_counter()
            try:
                result = await session.call_tool(name, args)
                if result.isError or result.structuredContent is None:
                    raise ProtocolError("Tool did not return a structured success")
                value = expected.model_validate(result.structuredContent)
            except (ProtocolError, ValidationError, TimeoutError, McpError):
                trace.append(Trace(tool=name,attempt=attempt,outcome="error",
                                   latency_ms=round((perf_counter()-started)*1000),
                                   argument_sha256=arg_digest,schema_sha256=schema_digest))
                continue
            trace.append(Trace(tool=name,attempt=attempt,outcome="ok",
                               latency_ms=round((perf_counter()-started)*1000),
                               argument_sha256=arg_digest,schema_sha256=schema_digest,
                               result_sha256=canonical_hash(value)))
            return value
    raise ProtocolError("Tool execution could not be verified")
