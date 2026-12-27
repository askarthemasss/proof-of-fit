"""Bounded plain text ingestion and lexical retrieval; no fetching/model execution."""
from dataclasses import dataclass
import hashlib
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4
from datetime import datetime

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

MAX_TEXT_BYTES = 65536
MAX_BODY_BYTES = 420000
MAX_VERSION_CHUNKS = 512

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def valid_text(text: str) -> str:
    if "\x00" in text:
        raise ValueError("NUL is not valid text")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Invalid Unicode text") from None
    return text

ShortTitle = Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=120)]
SourceVersion = Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=80)]

class DocumentCreate(Strict):
    title: ShortTitle
    source_url: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=2048)]
    source_version: SourceVersion
    text: Annotated[str,StringConstraints(min_length=1,max_length=MAX_TEXT_BYTES)]

    @field_validator("title","source_version")
    @classmethod
    def validate_labels(cls,text):
        return valid_text(text)

    @field_validator("source_url")
    @classmethod
    def validate_url(cls,url):
        # The URL is attribution metadata only. There is no HTTP request.
        valid_text(url)
        try:
            parts=urlsplit(url)
            # Validate port syntax and forbid any userinfo marker (including empty username).
            _ = parts.port
            if parts.scheme!="https" or not parts.hostname or parts.username is not None or parts.password is not None or parts.query or parts.fragment or "\\" in url or any(c.isspace() or ord(c)<32 for c in url):
                raise ValueError
        except ValueError:
            raise ValueError("Use an HTTPS citation URL without credentials, queries or fragments") from None
        return url

    @field_validator("text")
    @classmethod
    def validate_content(cls,text):
        valid_text(text)
        if len(text.encode("utf-8"))>MAX_TEXT_BYTES or not text.strip():
            raise ValueError("Document text must be nonblank and at most 65,536 UTF-8 bytes")
        return text

class DocumentSummary(Strict):
    id: UUID
    title: str
    source_url: str
    source_version: str
    content_sha256: str
    chunk_count: int
    created_at: datetime

class SearchHit(Strict):
    document_id: UUID
    title: str
    source_url: str
    source_version: str
    document_sha256: str
    chunk_sha256: str
    ordinal: int
    start_offset: int
    end_offset: int
    text: str
    rank: float
    retrieval_mode: Literal["lexical","semantic","hybrid"] = "lexical"
    semantic_score: float | None = None
    fusion_score: float | None = None
    embedding_model: str | None = None
    rerank_model: str | None = None

class SearchRequest(Strict):
    query: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=250)]
    source_version: SourceVersion
    limit: int=5
    mode: Literal["lexical","semantic","hybrid"] = "lexical"

    @field_validator("query","source_version")
    @classmethod
    def validate_query(cls,value):
        return valid_text(value)

    @field_validator("limit")
    @classmethod
    def validate_limit(cls,value):
        if not 1<=value<=10:
            raise ValueError("Search limit must be between 1 and 10")
        return value

@dataclass(frozen=True)
class Chunk:
    ordinal: int
    start_offset: int
    end_offset: int
    text: str

def chunk_text(text: str) -> list[Chunk]:
    """Deterministic exact source slices, <=1000 Unicode code points, 100 overlap."""
    chunks=[]
    start=0
    while start<len(text):
        end=min(start+1000,len(text))
        chunks.append(Chunk(len(chunks),start,end,text[start:end]))
        if end==len(text):
            break
        start=end-100
    return chunks

def insert_document(cursor,principal,document:DocumentCreate):
    chunks=chunk_text(document.text)
    doc_id=uuid4()
    cursor.execute("""INSERT INTO proof_fit.source_document
        (id,tenant_id,created_by,title,source_url,source_version,content_sha256,chunk_count)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (doc_id,principal["tenant_id"],principal["member_id"],document.title,document.source_url,
         document.source_version,digest(document.text),len(chunks)))
    cursor.executemany("""INSERT INTO proof_fit.source_chunk
        (tenant_id,document_id,ordinal,start_offset,end_offset,text,content_sha256)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        [(principal["tenant_id"],doc_id,c.ordinal,c.start_offset,c.end_offset,c.text,digest(c.text)) for c in chunks])
    return get_document(cursor,doc_id)

def get_document(cursor,doc_id):
    cursor.execute("""SELECT id,title,source_url,source_version,content_sha256,chunk_count,created_at
        FROM proof_fit.source_document WHERE id=%s""",(doc_id,))
    return cursor.fetchone()

def list_documents(cursor,source_version=None):
    if source_version is None:
        cursor.execute("""SELECT id,title,source_url,source_version,content_sha256,chunk_count,created_at
            FROM proof_fit.source_document ORDER BY created_at DESC,id LIMIT 100""")
    else:
        # At most 512 documents can belong to a semantically searchable version;
        # each has at least one chunk. One extra row explicitly detects overflow.
        cursor.execute("""SELECT id,title,source_url,source_version,content_sha256,chunk_count,created_at
            FROM proof_fit.source_document WHERE source_version=%s ORDER BY created_at DESC,id LIMIT %s""",
            (source_version,MAX_VERSION_CHUNKS+1))
    return cursor.fetchall()

def lexical_search(cursor,body:SearchRequest):
    # plainto_tsquery uses tokenized plain text, never SQL or tsquery operators.
    cursor.execute("""WITH query AS (SELECT plainto_tsquery('simple',%s) AS q)
      SELECT d.id AS document_id,d.title,d.source_url,d.source_version,d.content_sha256 AS document_sha256,
      c.content_sha256 AS chunk_sha256,c.ordinal,c.start_offset,c.end_offset,c.text,
      ts_rank_cd(c.lexemes,query.q) AS rank
      FROM proof_fit.source_chunk c JOIN proof_fit.source_document d
      ON d.tenant_id=c.tenant_id AND d.id=c.document_id CROSS JOIN query
      WHERE d.source_version=%s AND c.lexemes @@ query.q
      ORDER BY rank DESC,d.id,c.ordinal LIMIT %s""",(body.query,body.source_version,body.limit))
    return cursor.fetchall()
