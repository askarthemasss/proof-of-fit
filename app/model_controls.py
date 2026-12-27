"""Reusable bounded structured-output controls for read-only inference adapters.

No provider is configured here. Callers must register explicit adapters and
schemas; this module never invokes tools, grants permissions, or assumes that a
model follows delimiters. Its local test adapter is not an LLM.
"""
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import logging
import re
from time import monotonic, perf_counter_ns
from threading import Lock
from typing import Callable, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError

from .observability import CostSource, Operation, TraceEvent, VersionId, TokenCount, Money

T=TypeVar("T",bound=BaseModel)
MAX_INPUT_BYTES=16_384
MAX_OUTPUT_BYTES=16_384
MAX_ADAPTERS=2
MAX_ATTEMPTS=4
log=logging.getLogger(__name__)

# Deliberately conservative examples; this is not comprehensive PII detection.
_EMAIL=re.compile(r"(?i)(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w.-])")
_PHONE=re.compile(r"(?<![\w])(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}(?![\w])")
_BEARER=re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}={0,2}")

def redact_text(text: str) -> str:
    """Mask recognized email, formatted phone and bearer patterns in adapter input."""
    return _PHONE.sub("[PHONE]",_EMAIL.sub("[EMAIL]",_BEARER.sub("[BEARER]",text)))

class PromptSpec(BaseModel):
    model_config=ConfigDict(extra="forbid",frozen=True)
    version: VersionId
    instruction: str

    @property
    def sha256(self):
        return hashlib.sha256(self.instruction.encode()).hexdigest()

class AdapterUsage(BaseModel):
    model_config=ConfigDict(extra="forbid",frozen=True)
    input_tokens: TokenCount | None=None
    output_tokens: TokenCount | None=None
    cost_usd: Money | None=None
    cost_provenance: CostSource="unmeasured"

@dataclass(frozen=True)
class AdapterResponse:
    text: str
    usage: AdapterUsage=AdapterUsage()

@dataclass(frozen=True)
class ReadOnlyAdapter:
    version: str
    execute: Callable[[str,str,str|None],AdapterResponse]
    deterministic: bool=False

@dataclass(frozen=True)
class StructuredResult(Generic[T]):
    value: T
    model_version: str
    prompt_sha256: str
    attempts: int
    cache_hit: bool=False

class StructuredFailure(Exception):
    """No adapter produced validated output; does not include private response text."""

class ScopedOutputCache:
    """Optional bounded process-memory cache for deterministic read-only adapters.

    Scope includes tenant AND member; only validated serialized results are
    cached. Nothing is written to disk, shared across processes or persisted in
    trace rows. Default caller behavior is not to cache.
    """
    def __init__(self, capacity=32, ttl_seconds=60):
        if type(capacity) is not int or type(ttl_seconds) is not int or not 1<=capacity<=128 or not 1<=ttl_seconds<=300:
            raise ValueError("Cache bounds out of range")
        self.capacity=capacity
        self.ttl_seconds=ttl_seconds
        self.entries=OrderedDict()
        self._lock=Lock()

    def get(self,key):
        with self._lock:
            record=self.entries.get(key)
            if record is None:
                return None
            expires,payload=record
            if expires<=monotonic():
                self.entries.pop(key,None)
                return None
            self.entries.move_to_end(key)
            return payload

    def put(self,key,payload):
        if len(payload.encode())>MAX_OUTPUT_BYTES:
            raise ValueError("Cache payload too large")
        with self._lock:
            self.entries[key]=(monotonic()+self.ttl_seconds,payload)
            self.entries.move_to_end(key)
            while len(self.entries)>self.capacity:
                self.entries.popitem(last=False)

def reject_open_objects(schema):
    """Inspect the emitted JSON schema, including nested definitions."""
    if isinstance(schema,dict):
        if schema.get("type")=="object" and schema.get("additionalProperties") is not False:
            raise ValueError("Every structured object must forbid unknown properties")
        for value in schema.values():
            reject_open_objects(value)
    elif isinstance(schema,list):
        for value in schema:
            reject_open_objects(value)


def _unique_json_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate structured JSON object key")
        result[key]=value
    return result


def run_structured(*, tenant_id: UUID, member_id: UUID, prompt: PromptSpec, untrusted_text: str,
                   schema: type[T], adapters: tuple[ReadOnlyAdapter,...],
                   emit: Callable[[TraceEvent],None], max_attempts=3,
                   cache: ScopedOutputCache|None=None) -> StructuredResult[T]:
    """Execute bounded read-only adapters and validate strict JSON before returning.

    Fallback order is explicitly supplied by server-owned registry. Retries
    provide only a fixed error hint, never an invalid model result or private
    exception. No actions may be executed from returned data by this helper.
    """
    if not isinstance(tenant_id,UUID) or not isinstance(member_id,UUID):
        raise ValueError("Authenticated scope required")
    if not 1<=len(adapters)<=MAX_ADAPTERS or not 1<=max_attempts<=MAX_ATTEMPTS:
        raise ValueError("Adapter/attempt bounds exceeded")
    if schema.model_config.get("extra")!="forbid":
        raise ValueError("Structured output schema must forbid unknown fields")
    if len(untrusted_text.encode())>MAX_INPUT_BYTES or len(prompt.instruction.encode())>MAX_INPUT_BYTES:
        raise ValueError("Prompt or input exceeds encoded limit")
    versions=set()
    for adapter in adapters:
        # Validate server-owned version identifiers using shared trace schema.
        TraceEvent(operation=Operation.STRUCTURED_ATTEMPT,model_version=adapter.version,status="ok",duration_ms=0)
        if adapter.version in versions:
            raise ValueError("Duplicate adapter version")
        versions.add(adapter.version)
    # Keep the instruction and untrusted input separate; JSON does not guarantee
    # that a model will ignore embedded directives. Strict output validation
    # and absence of tool authorization are the enforceable boundaries here.
    envelope=json.dumps({"untrusted_text":redact_text(untrusted_text)},ensure_ascii=False,separators=(",",":"))
    json_schema=schema.model_json_schema()
    reject_open_objects(json_schema)
    schema_digest=hashlib.sha256(json.dumps(json_schema,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    input_digest=hashlib.sha256(envelope.encode()).hexdigest()
    hint=None
    for attempt in range(max_attempts):
        # Retry the primary once before using a configured secondary. Additional
        # bounded attempts stay on secondary; never discover arbitrary providers.
        adapter=adapters[min(attempt//2,len(adapters)-1)]
        key=(tenant_id,member_id,prompt.version,prompt.sha256,schema_digest,input_digest,adapter.version)
        if cache is not None and adapter.deterministic and attempt==0:
            cached=cache.get(key)
            if cached is not None:
                return StructuredResult(schema.model_validate_json(cached,strict=True),adapter.version,prompt.sha256,0,True)
        started=perf_counter_ns()
        raw=None
        error=None
        value=None
        usage=AdapterUsage()
        try:
            raw=adapter.execute(prompt.instruction,envelope,hint)
            if not isinstance(raw,AdapterResponse):
                raise TypeError
            usage=raw.usage
            if not isinstance(usage,AdapterUsage):
                raise TypeError
            if not isinstance(raw.text,str) or len(raw.text.encode())>MAX_OUTPUT_BYTES:
                error="invalid_output"
            else:
                try:
                    # Avoid ambiguous duplicated keys even when a JSON parser
                    # and model schema otherwise accept the last value.
                    json.loads(raw.text,object_pairs_hook=_unique_json_object)
                    value=schema.model_validate_json(raw.text,strict=True)
                except (ValidationError,ValueError):
                    error="invalid_output"
        except TimeoutError:
            error="timeout"
        except Exception:
            error="adapter_error"
        elapsed=(perf_counter_ns()-started)/1_000_000
        try:
            trace=TraceEvent(operation=Operation.STRUCTURED_ATTEMPT,model_version=adapter.version,prompt_version=prompt.version,
                status="ok" if error is None else "error",error_code=error,duration_ms=elapsed,
                input_tokens=usage.input_tokens,output_tokens=usage.output_tokens,cost_usd=usage.cost_usd,
                cost_provenance=usage.cost_provenance)
        except (ValidationError,AttributeError):
            # Malformed usage metadata must not fabricate measurements.
            trace=TraceEvent(operation=Operation.STRUCTURED_ATTEMPT,model_version=adapter.version,prompt_version=prompt.version,
                status="error",error_code="adapter_error",duration_ms=elapsed)
            error="adapter_error"
        try:
            emit(trace)
        except Exception:
            # Do not retry a successful model attempt because tracing failed.
            log.warning("Structured attempt trace could not be persisted")
        if error is None:
            if cache is not None and adapter.deterministic:
                payload=value.model_dump_json()
                if len(payload.encode())<=MAX_OUTPUT_BYTES:
                    cache.put(key,payload)
            return StructuredResult(value,adapter.version,prompt.sha256,attempt+1)
        hint="Return one valid JSON value matching the requested schema."
    raise StructuredFailure("No adapter produced validated structured output")
