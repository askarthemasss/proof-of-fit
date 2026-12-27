"""Explicit opt-in long-term memory; no automatic agent recall or raw document capture."""
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from .workspace_api import authorized,bounded_json
from .memory_store import MemoryCreate,MemorySearch,MemoryView,MemoryHit,Absent,Conflict,list_memory,get_memory,save_memory,search_memory,forget_memory
from .semantic_models import ModelUnavailable

router=APIRouter(prefix="/api/workspace/memory")

def require_models(request):
    models=getattr(request.app.state,"models",None)
    if models is None: raise HTTPException(503,"Local memory embedding model disabled; listing and forgetting remain available")
    return models

@router.get("",response_model=list[MemoryView])
def memories(request:Request):
    with authorized(request) as (_,cursor,_):
        try: return list_memory(cursor)
        except Conflict as exc: raise HTTPException(409,str(exc)) from None

@router.get("/{identifier}",response_model=MemoryView)
def detail(request:Request,identifier:UUID):
    with authorized(request) as (_,cursor,_):
        row=get_memory(cursor,identifier)
        if row is None: raise HTTPException(404,"Unknown memory")
        return row


def persist(request,body):
    with authorized(request) as (_,cursor,principal):
        try: return save_memory(cursor,principal,body,require_models(request))
        except Absent: raise HTTPException(404,"Unknown source citation") from None
        except Conflict as exc: raise HTTPException(409,str(exc)) from None
        except ModelUnavailable: raise HTTPException(503,"Local memory embedding unavailable") from None

@router.post("",response_model=MemoryView,status_code=201)
async def create(request:Request):
    body=await bounded_json(request,MemoryCreate,8192)
    return await run_in_threadpool(persist,request,body)


def lookup(request,body):
    with authorized(request) as (_,cursor,_):
        try: return search_memory(cursor,body,require_models(request))
        except Conflict as exc: raise HTTPException(409,str(exc)) from None
        except ModelUnavailable: raise HTTPException(503,"Local memory embedding unavailable") from None

@router.post("/search",response_model=list[MemoryHit])
async def search(request:Request):
    body=await bounded_json(request,MemorySearch,4096)
    return await run_in_threadpool(lookup,request,body)

@router.delete("/{identifier}",status_code=204)
def forget(request:Request,identifier:UUID):
    with authorized(request) as (_,cursor,principal):
        try: forget_memory(cursor,principal,identifier)
        except Absent: raise HTTPException(404,"Unknown memory") from None
        return Response(status_code=204)
