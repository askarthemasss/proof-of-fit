"""Member-bound authenticated routes for the guarded local agent."""
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from .workspace_api import authorized, bounded_json
from .agent_runtime import (
    Approval, RunCreate, RunView, Conflict, Absent, list_runs, get_run, view,
    start_run, approve_run,
)
from .guarded_mcp import ProtocolError

router = APIRouter(prefix="/api/workspace/agent-runs")

@router.get("",response_model=list[RunView])
def runs(request:Request):
    with authorized(request) as (_,cursor,_):
        return list_runs(cursor)

@router.get("/{run_id}",response_model=RunView)
def run_detail(request:Request,run_id:UUID):
    with authorized(request) as (_,cursor,_):
        row=get_run(cursor,run_id)
        if row is None or row["state"]=="planning":
            raise HTTPException(404,"Unknown agent run")
        return view(row)

def launch(request,body):
    with authorized(request) as (_,cursor,principal):
        try:
            return start_run(cursor,principal,body)
        except Conflict as exc:
            raise HTTPException(409,str(exc)) from None
        except ProtocolError:
            raise HTTPException(503,"Agent protocol unavailable") from None

@router.post("",response_model=RunView,status_code=201)
async def create(request:Request):
    body=await bounded_json(request,RunCreate,4096)
    return await run_in_threadpool(launch,request,body)

def save(request,run_id,body):
    with authorized(request) as (_,cursor,principal):
        try:
            return approve_run(cursor,principal,run_id,body)
        except Absent:
            raise HTTPException(404,"Unknown agent run") from None
        except Conflict as exc:
            raise HTTPException(409,str(exc)) from None
        except ProtocolError:
            raise HTTPException(503,"Approved effect could not be verified; refresh the run before retrying") from None

@router.post("/{run_id}/approve",response_model=RunView)
async def approve(request:Request,run_id:UUID):
    body=await bounded_json(request,Approval,512)
    return await run_in_threadpool(save,request,run_id,body)
