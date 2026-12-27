"""Authenticated enqueue/read/cancel. No remote worker execution endpoint."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .workspace_api import Strict, authorized, bounded_json
from .embedding_queue import cancel, enqueue, get_job, list_jobs, QueueConflict, UnknownDocument

router = APIRouter(prefix="/api/workspace/embedding-jobs")


class Enqueue(Strict):
    job_id: UUID
    document_id: UUID


class Attempt(Strict):
    attempt: int
    state: Literal["running","succeeded","failed","expired"]
    started_at: datetime
    finished_at: datetime | None
    error_code: str | None


class Job(Strict):
    id: UUID
    document_id: UUID
    model_id: str
    state: Literal["queued","running","succeeded","failed","cancelled"]
    attempts: int
    error_code: str | None
    embedded_chunks: int | None
    created_at: datetime
    updated_at: datetime
    lease_expires_at: datetime | None


class JobDetail(Job):
    history: list[Attempt]


def persist_enqueue(request, body):
    with authorized(request) as (_, cursor, principal):
        try:
            return enqueue(cursor, principal, body.job_id, body.document_id)
        except UnknownDocument:
            raise HTTPException(404,"Unknown source document") from None
        except QueueConflict:
            raise HTTPException(409,"Job ID conflict or pending queue capacity reached") from None


@router.post("",response_model=JobDetail,status_code=201)
async def create(request: Request):
    body=await bounded_json(request,Enqueue,1024)
    return await run_in_threadpool(persist_enqueue,request,body)


@router.get("",response_model=list[Job])
def recent(request: Request):
    with authorized(request) as (_,cursor,_):
        return list_jobs(cursor)


@router.get("/{job_id}",response_model=JobDetail)
def detail(request: Request,job_id: UUID):
    with authorized(request) as (_,cursor,_):
        row=get_job(cursor,job_id)
        if row is None:
            raise HTTPException(404,"Unknown embedding job")
        return row


@router.post("/{job_id}/cancel",response_model=JobDetail)
def cancel_queued(request: Request,job_id: UUID):
    with authorized(request) as (_,cursor,_):
        try:
            row=cancel(cursor,job_id)
        except QueueConflict:
            raise HTTPException(409,"Only queued jobs may be cancelled") from None
        if row is None:
            raise HTTPException(404,"Unknown embedding job")
        return row
