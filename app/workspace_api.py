"""Authenticated tenant endpoints; archived fixture endpoints remain separately read-only."""
from contextlib import contextmanager
from datetime import datetime
from uuid import UUID
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from .catalog import Matrix, Version

router = APIRouter(prefix="/api/workspace")

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Principal(Strict):
    tenant_id: UUID
    member_id: UUID
    tenant_name: str
    display_name: str

class AssessmentCreate(Strict):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    version: Version
    scenario_id: Annotated[str, StringConstraints(min_length=1, max_length=80)] | None = None

    @field_validator("label")
    @classmethod
    def valid_postgres_label(cls, label: str) -> str:
        # PostgreSQL text cannot represent NUL. Reject before attempting storage.
        if "\x00" in label:
            raise ValueError("Assessment label must not contain NUL")
        return label

class AssessmentSummary(Strict):
    id: UUID
    label: str
    version: Version
    scenario_id: str | None
    created_at: datetime

class Assessment(AssessmentSummary):
    evidence: Matrix

@contextmanager
def authorized(request: Request):
    store = getattr(request.app.state,"workspace",None)
    if store is None:
        raise HTTPException(503, "Workspace is not enabled")
    from .workspace_store import AuthenticationError
    from psycopg import Error as DatabaseError
    headers = request.headers.getlist("authorization")
    if len(headers) != 1:
        raise HTTPException(401, "Valid workspace bearer token required", headers={"WWW-Authenticate":"Bearer"})
    scheme, _, token = headers[0].partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Valid workspace bearer token required", headers={"WWW-Authenticate":"Bearer"})
    try:
        with store.scoped(token) as (cursor, principal):
            yield store, cursor, principal
    except AuthenticationError:
        raise HTTPException(401, "Valid workspace bearer token required", headers={"WWW-Authenticate":"Bearer"}) from None
    except DatabaseError:
        raise HTTPException(503, "Workspace storage unavailable") from None

@router.get("/me", response_model=Principal)
def me(request: Request):
    with authorized(request) as (_, _, principal):
        return Principal(**principal)

@router.get("/assessments", response_model=list[AssessmentSummary])
def list_assessments(request: Request):
    with authorized(request) as (store,cursor,_):
        return [AssessmentSummary(**row) for row in store.list_assessments(cursor)]

def persist_assessment(request: Request, body: AssessmentCreate):
    with authorized(request) as (store,cursor,principal):
        try:
            matrix = request.app.state.catalog.matrix(body.version, body.scenario_id)
        except KeyError:
            raise HTTPException(404,"Unknown archived replay scenario") from None
        except ValueError:
            raise HTTPException(409,"Scenario archive mismatch") from None
        row = store.create_assessment(cursor,principal,body.label,body.version,body.scenario_id,
                                      matrix.model_dump(mode="json"))
        return Assessment(**row)

@router.post("/assessments", response_model=Assessment, status_code=201,
    openapi_extra={"requestBody":{"required":True,"content":{"application/json":{"schema":AssessmentCreate.model_json_schema()}}}})
async def create_assessment(request: Request):
    body=await bounded_json(request,AssessmentCreate,4096,invalid_detail="Invalid assessment metadata")
    return await run_in_threadpool(persist_assessment,request,body)

@router.get("/assessments/{assessment_id}", response_model=Assessment)
def get_assessment(request: Request, assessment_id: UUID):
    with authorized(request) as (store,cursor,_):
        row = store.get_assessment(cursor,assessment_id)
        if row is None:
            # Identical response for absent and another tenant's rows.
            raise HTTPException(404,"Unknown assessment")
        return Assessment(**row)

# Versioned retrieval accepts plain text only. Citation URLs are metadata;
# no network request, arbitrary filesystem access or model/tool invocation.
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from starlette.requests import ClientDisconnect
from .retrieval import (
    DocumentCreate, DocumentSummary, SearchRequest, SearchHit, MAX_BODY_BYTES, MAX_VERSION_CHUNKS, valid_text,
    get_document, insert_document, list_documents, lexical_search,
)

async def bounded_json(request: Request, model, limit: int, *, invalid_detail: str = "Invalid source text or search metadata"):
    if request.headers.get("content-type","").split(";",1)[0].strip().lower()!="application/json":
        raise HTTPException(415,"Expected application/json")
    data=bytearray()
    declared=request.headers.get("content-length")
    if declared:
        try:
            length=int(declared)
            if length<0:
                raise ValueError
        except ValueError:
            raise HTTPException(400,"Invalid Content-Length") from None
        if length>limit:
            raise HTTPException(413,"Request body too large")
    try:
        async for block in request.stream():
            if len(data)+len(block)>limit:
                raise HTTPException(413,"Request body too large")
            data.extend(block)
    except ClientDisconnect:
        raise HTTPException(400,"Incomplete request body") from None
    try:
        return model.model_validate_json(data)
    except ValidationError:
        # Avoid echoing customer document contents/metadata in error bodies.
        raise HTTPException(422,invalid_detail) from None

def persist_document(request: Request, document: DocumentCreate):
    with authorized(request) as (_,cursor,principal):
        row=insert_document(cursor,principal,document)
        models=getattr(request.app.state,"models",None)
        if models is not None:
            from .semantic_retrieval import index_document
            from .semantic_models import ModelUnavailable
            try:
                index_document(cursor,principal,row["id"],models)
            except ModelUnavailable:
                raise HTTPException(503,"Local model inference unavailable") from None
        return DocumentSummary(**row)

@router.post("/documents",response_model=DocumentSummary,status_code=201)
async def create_document(request: Request):
    document=await bounded_json(request,DocumentCreate,MAX_BODY_BYTES)
    return await run_in_threadpool(persist_document,request,document)

@router.get("/documents",response_model=list[DocumentSummary])
def documents(request: Request):
    with authorized(request) as (_,cursor,_):
        versions=request.query_params.getlist("source_version")
        if len(versions)>1:
            raise HTTPException(422,"Specify one source version")
        version=versions[0] if versions else None
        if version is not None:
            try:
                valid_text(version)
                if not 1<=len(version)<=80 or version!=version.strip():
                    raise ValueError
            except ValueError:
                raise HTTPException(422,"Invalid source version") from None
        rows=list_documents(cursor,version)
        if version is not None and len(rows)>MAX_VERSION_CHUNKS:
            raise HTTPException(409,"Version exceeds bounded document listing (512 documents)")
        return [DocumentSummary(**row) for row in rows]

@router.get("/documents/{document_id}",response_model=DocumentSummary)
def document_detail(request: Request,document_id: UUID):
    with authorized(request) as (_,cursor,_):
        row=get_document(cursor,document_id)
        if row is None:
            raise HTTPException(404,"Unknown source document")
        return DocumentSummary(**row)

@router.get("/retrieval-capabilities")
def retrieval_capabilities(request: Request):
    with authorized(request):
        enabled=getattr(request.app.state,"models",None) is not None
        return {"modes":["lexical","semantic","hybrid"] if enabled else ["lexical"],"local_model_enabled":enabled}

@router.post("/documents/{document_id}/embed")
def embed_document(request: Request,document_id: UUID):
    from .semantic_retrieval import index_document
    from .semantic_models import MODEL_ID,ModelUnavailable
    with authorized(request) as (_,cursor,principal):
        if get_document(cursor,document_id) is None:
            raise HTTPException(404,"Unknown source document")
        models=getattr(request.app.state,"models",None)
        if models is None:
            raise HTTPException(503,"Local semantic models disabled")
        try:
            count=index_document(cursor,principal,document_id,models)
        except ModelUnavailable:
            raise HTTPException(503,"Local model inference unavailable") from None
        return {"embedded_chunks":count,"model_id":MODEL_ID}

def perform_search(request: Request,body: SearchRequest):
    with authorized(request) as (_,cursor,_):
        if body.mode=="lexical":
            return [SearchHit(**row) for row in lexical_search(cursor,body)]
        from .semantic_retrieval import semantic_search,CorpusIncomplete,CorpusTooLarge
        from .semantic_models import ModelUnavailable
        models=getattr(request.app.state,"models",None)
        if models is None:
            raise HTTPException(503,"Local semantic models disabled")
        try:
            return [SearchHit(**row) for row in semantic_search(cursor,body,models)]
        except CorpusIncomplete:
            raise HTTPException(409,"Embed every document in this version before semantic search") from None
        except CorpusTooLarge:
            raise HTTPException(409,"Version exceeds bounded semantic corpus size (512 chunks)") from None
        except ModelUnavailable:
            raise HTTPException(503,"Local model inference unavailable") from None

@router.post("/search",response_model=list[SearchHit])
async def search_documents(request: Request):
    body=await bounded_json(request,SearchRequest,4096)
    return await run_in_threadpool(perform_search,request,body)
