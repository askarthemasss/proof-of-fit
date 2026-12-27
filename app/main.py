"""Local historical archive and optional authenticated tenant workspace; not for public hosting."""
from contextlib import asynccontextmanager
from pathlib import Path
from os import environ
from importlib.util import find_spec
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
from .catalog import Catalog, Matrix, Receipt, Scenario, Version
from .workspace_api import router as workspace_router
from .observability_api import router as metrics_router, traced_response

STATIC = Path(__file__).parent / "static"
FRONTEND = STATIC.parent.parent / "frontend" / "dist" / "workspace" / "browser"

@asynccontextmanager
async def lifespan(app):
    app.state.catalog = Catalog()
    app.state.workspace = None
    app.state.models = None
    dsn = environ.get("PROOF_FIT_DATABASE_URL")
    if dsn:
        from .workspace_store import WorkspaceStore
        store = WorkspaceStore(dsn)
        store.validate_role()
        from .agent_runtime import validate_agent_role
        validate_agent_role(store)
        from .embedding_queue import validate_queue_role
        validate_queue_role(store)
        app.state.workspace = store
        model_dir = environ.get("PROOF_FIT_MODEL_DIR")
        if model_dir:
            from .semantic_models import LocalModels
            app.state.models = LocalModels(Path(model_dir))
    yield

app = FastAPI(title="Proof-of-Fit archive viewer", version="0.1.0", lifespan=lifespan,
              docs_url=None, redoc_url=None)

@app.middleware("http")
async def local_security(request: Request, call_next):
    # The entry point binds loopback. Reject cross-origin browser requests instead of enabling CORS.
    if request.headers.get("sec-fetch-site") == "cross-site" or request.headers.get("origin"):
        origin = request.headers.get("origin")
        # A same-origin Origin header can legitimately be present.
        if origin and origin != str(request.base_url).rstrip("/") or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail":"Cross-origin requests disabled"}, status_code=403)
    response = await traced_response(request,call_next)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

# Validate the Host before any admission or telemetry side effect.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost","127.0.0.1","testserver"])
app.include_router(workspace_router)
app.include_router(metrics_router)
if find_spec("psycopg"):
    from .embedding_queue_api import router as queue_router
    app.include_router(queue_router)
if find_spec("psycopg") and find_spec("mcp"):
    from .agent_api import router as agent_router
    app.include_router(agent_router)

app.mount("/assets", StaticFiles(directory=STATIC), name="assets")

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")

@app.get("/workspace", include_in_schema=False)
def workspace():
    if not (FRONTEND / "index.html").is_file():
        raise HTTPException(503, "Angular workspace not built")
    return FileResponse(FRONTEND / "index.html")

if FRONTEND.is_dir():
    app.mount("/workspace-assets", StaticFiles(directory=FRONTEND), name="workspace-assets")

@app.get("/healthz")
def health(request: Request):
    return {"status":"ok", "validated_archives":len(request.app.state.catalog.reports),
            "mode":"local_workspace" if request.app.state.workspace else "read_only_local_archive",
            "workspace_enabled":request.app.state.workspace is not None, "live_provider":False}

@app.get("/api/scenarios", response_model=list[Scenario])
def scenarios(request: Request):
    return request.app.state.catalog.scenario_list()

@app.get("/api/fixtures/{version}/matrix", response_model=Matrix)
def matrix(request: Request, version: Version, scenario: str | None = None):
    try:
        return request.app.state.catalog.matrix(version, scenario)
    except KeyError:
        raise HTTPException(404, "Unknown archived replay scenario") from None
    except ValueError:
        raise HTTPException(409, "Scenario archive mismatch") from None

@app.get("/api/fixtures/{version}/receipts/{requirement_id}", response_model=Receipt)
def receipt(request: Request, version: Version, requirement_id: str):
    try:
        return request.app.state.catalog.receipt(version, requirement_id)
    except KeyError:
        raise HTTPException(404, "Unknown requirement receipt") from None

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False)
