"""Run the actual built Angular and FastAPI application with disposable PostgreSQL."""
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
import uvicorn

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from test_workspace_pg import WorkspacePostgresTests
from app.main import app, FRONTEND

def main():
    if not (FRONTEND/"index.html").exists():
        raise RuntimeError("First build the Angular project (cd frontend && npm ci && npm run build)")
    fixture=WorkspacePostgresTests
    try:
        # The fixture TestClient only provisions the disposable database. Avoid
        # loading a second copy of the optional models before Uvicorn starts.
        model_dir=os.environ.pop("PROOF_FIT_MODEL_DIR",None)
        try:
            fixture.setUpClass()
        finally:
            if model_dir is not None:
                os.environ["PROOF_FIT_MODEL_DIR"]=model_dir
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
            server=uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
            thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            thread.start()
            try:
                end=time.monotonic()+(120 if model_dir else 30)
                while not server.started and time.monotonic()<end:
                    time.sleep(.05)
                assert server.started,"Local workspace server did not start"
                env={**os.environ,"WORKSPACE_TEST_URL":f"http://127.0.0.1:{port}",
                     "WORKSPACE_TEST_TOKEN_A":fixture.a[2],"WORKSPACE_TEST_TOKEN_B":fixture.b[2]}
                # Do not forward administrative/runtime database credentials to browser test.
                env.pop("PROOF_FIT_DATABASE_URL",None)
                env.pop("PROOF_FIT_ADMIN_DATABASE_URL",None)
                result=subprocess.run(["node",str(ROOT/"scripts"/"workspace_browser.mjs")],
                                      env=env,capture_output=True,text=True,timeout=180 if model_dir else 120)
                for output in (result.stdout,result.stderr):
                    for secret in (fixture.a[2],fixture.b[2]):
                        output=output.replace(secret,"[REDACTED]")
                    print(output,end="")
                result.check_returncode()
            finally:
                server.should_exit=True
                thread.join(20)
    finally:
        fixture.doClassCleanups()
        if fixture.tearDown_exceptions:
            raise RuntimeError("Disposable workspace cleanup failed")

if __name__=="__main__":
    main()
