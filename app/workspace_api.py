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

@router.post("/assessments", response_model=Assessment, status_code=201)
def create_assessment(request: Request, body: AssessmentCreate):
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

@router.get("/assessments/{assessment_id}", response_model=Assessment)
def get_assessment(request: Request, assessment_id: UUID):
    with authorized(request) as (store,cursor,_):
        row = store.get_assessment(cursor,assessment_id)
        if row is None:
            # Identical response for absent and another tenant's rows.
            raise HTTPException(404,"Unknown assessment")
        return Assessment(**row)
