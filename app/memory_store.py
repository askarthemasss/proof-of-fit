"""Explicit private member memory; source text and run context are never auto-saved."""
from datetime import datetime
import re
import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, StringConstraints, field_validator
from .retrieval import digest, valid_text, SourceVersion
from .semantic_models import MODEL_ID, ModelUnavailable
from .semantic_retrieval import cosine, COSINE_FLOOR

MAX_MEMORIES=100
CONSENT_VERSION="member_manual_summary_v1"

# Deliberately conservative input guard, not a universal PII detector. User confirmation
# remains required; no raw documents, queries from other workflows or agent output are saved.
SENSITIVE_PATTERNS=(
    re.compile(r"\b[\w.+%-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\w)(?:\+?\d[\s().-]*){9,}(?!\w)"),
    re.compile(r"(?i)\b(?:bearer|api[ _-]?key|password|secret|token)\s*(?:=|:)\s*\S+"),
    re.compile(r"(?i)\b[A-Za-z0-9_-]{40,}\b"),
    re.compile(r"(?i)https?://"),
)

class Absent(Exception):
    pass
class Conflict(Exception):
    pass

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")


def safe_summary(value:str)->str:
    valid_text(value)
    if any(unicodedata.category(c) in ("Cc","Cf") for c in value):
        raise ValueError("Use a single plain-text summary without control characters")
    if len(value.encode("utf-8"))>1200 or any(p.search(value) for p in SENSITIVE_PATTERNS):
        raise ValueError("Sensitive-looking input or oversized summary")
    return value

class MemoryCreate(Strict):
    id: UUID
    document_id: UUID
    ordinal: StrictInt
    summary: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=600)]
    consent: StrictBool

    @field_validator("ordinal")
    @classmethod
    def valid_ordinal(cls,value):
        if not 0<=value<150: raise ValueError("Invalid chunk ordinal")
        return value

    @field_validator("summary")
    @classmethod
    def guard(cls,value):
        return safe_summary(value)

    @field_validator("consent")
    @classmethod
    def affirmative(cls,value):
        if not value: raise ValueError("Explicit consent required")
        return value

class MemorySearch(Strict):
    query: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=250)]
    source_version: SourceVersion
    limit: StrictInt=5

    @field_validator("query")
    @classmethod
    def guard(cls,value):
        return safe_summary(value)

    @field_validator("source_version")
    @classmethod
    def valid_version(cls,value):
        return valid_text(value)

    @field_validator("limit")
    @classmethod
    def bound(cls,value):
        if not 1<=value<=10: raise ValueError("Limit must be between 1 and 10")
        return value

class MemoryView(Strict):
    id: UUID
    summary: str
    summary_sha256: str
    document_id: UUID
    title: str
    source_url: str
    source_version: str
    document_sha256: str
    chunk_sha256: str
    ordinal: int
    start_offset: int
    end_offset: int
    model_id: str
    consent_version: Literal["member_manual_summary_v1"]
    created_at: datetime
    authored_by: Literal["member"]="member"

class MemoryHit(MemoryView):
    cosine_score: float

SELECT_FIELDS="""m.id,m.summary,m.summary_sha256,m.document_id,d.title,d.source_url,d.source_version,
    d.content_sha256 AS document_sha256,c.content_sha256 AS chunk_sha256,m.ordinal,c.start_offset,c.end_offset,
    m.model_id,m.consent_version,m.created_at"""
JOIN="""FROM proof_fit.evidence_memory m
    JOIN proof_fit.source_document d ON d.tenant_id=m.tenant_id AND d.id=m.document_id
    JOIN proof_fit.source_chunk c ON c.tenant_id=m.tenant_id AND c.document_id=m.document_id AND c.ordinal=m.ordinal"""


def validate_memory_role(store):
    with store.connect() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""SELECT c.relrowsecurity AND c.relforcerowsecurity
               AND NOT pg_has_role(current_user,c.relowner,'MEMBER')
               AND has_table_privilege(current_user,c.oid,'SELECT')
               AND has_table_privilege(current_user,c.oid,'INSERT')
               AND has_table_privilege(current_user,c.oid,'DELETE')
               AND NOT has_table_privilege(current_user,c.oid,'UPDATE,TRUNCATE') AS valid
               FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
               WHERE n.nspname='proof_fit' AND c.relname='evidence_memory'""")
            row=cursor.fetchone()
            if not row or not row["valid"]:
                raise RuntimeError("Apply consented-memory migration with forced member RLS and narrow runtime grants")


def lock_member(cursor,principal):
    # Serialize quota and same-id writes/deletes for this exact owner. Hash collisions
    # only serialize otherwise unrelated operations; they never reveal row contents.
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                   (f"memory:{principal['tenant_id']}:{principal['member_id']}",))


def get_memory(cursor,identifier):
    cursor.execute(f"SELECT {SELECT_FIELDS} {JOIN} WHERE m.id=%s",(identifier,))
    row=cursor.fetchone()
    return MemoryView(**row) if row else None


def list_memory(cursor):
    cursor.execute(f"SELECT {SELECT_FIELDS} {JOIN} ORDER BY m.created_at DESC,m.id LIMIT %s",(MAX_MEMORIES+1,))
    rows=cursor.fetchall()
    if len(rows)>MAX_MEMORIES:
        raise Conflict("Memory quota exceeded; inspect local database with operator")
    return [MemoryView(**row) for row in rows]


def vector_for(models,text):
    try:
        result=models.embed([text])
        if len(result)!=1:
            raise ModelUnavailable("Invalid embedding output")
        vector=list(result[0])
        cosine(vector,vector)  # shape, finite values and nonzero norm
        return vector
    except Exception:
        raise ModelUnavailable("Local memory embedding unavailable") from None


def save_memory(cursor,principal,body,models):
    lock_member(cursor,principal)
    prior=get_memory(cursor,body.id)
    if prior is not None:
        if (prior.summary,prior.document_id,prior.ordinal)!=(body.summary,body.document_id,body.ordinal):
            raise Conflict("Memory identifier already used for different content")
        return prior
    # Only verify that this citation exists in the authenticated tenant; never read
    # source chunk text or use it as a model prompt for memory.
    cursor.execute("SELECT 1 AS found FROM proof_fit.source_chunk WHERE document_id=%s AND ordinal=%s",
                   (body.document_id,body.ordinal))
    if cursor.fetchone() is None:
        raise Absent
    cursor.execute("SELECT count(*) AS n FROM proof_fit.evidence_memory")
    if cursor.fetchone()["n"]>=MAX_MEMORIES:
        raise Conflict("Memory quota reached (100 per member); forget entries before saving")
    vector=vector_for(models,body.summary)
    cursor.execute("""INSERT INTO proof_fit.evidence_memory
        (tenant_id,member_id,id,summary,summary_sha256,document_id,ordinal,model_id,vector,consent_version)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (principal["tenant_id"],principal["member_id"],body.id,body.summary,digest(body.summary),
         body.document_id,body.ordinal,MODEL_ID,vector,CONSENT_VERSION))
    return get_memory(cursor,body.id)


def search_memory(cursor,body,models):
    cursor.execute(f"SELECT {SELECT_FIELDS},m.vector {JOIN} WHERE d.source_version=%s ORDER BY m.id LIMIT %s",(body.source_version,MAX_MEMORIES+1))
    rows=cursor.fetchall()
    if len(rows)>MAX_MEMORIES:
        raise Conflict("Memory quota exceeded; inspect local database with operator")
    if not rows: return []
    if any(r["model_id"]!=MODEL_ID for r in rows):
        raise Conflict("Memory model changed; forget and explicitly save summaries again")
    query=vector_for(models,body.query)
    hits=[]
    for row in rows:
        score=cosine(query,row.pop("vector"))
        if score>=COSINE_FLOOR:
            hits.append(MemoryHit(**row,cosine_score=score))
    return sorted(hits,key=lambda r:(-r.cosine_score,r.id))[:body.limit]


def forget_memory(cursor,principal,identifier):
    lock_member(cursor,principal)
    cursor.execute("DELETE FROM proof_fit.evidence_memory WHERE id=%s RETURNING id",(identifier,))
    if cursor.fetchone() is None:
        raise Absent
