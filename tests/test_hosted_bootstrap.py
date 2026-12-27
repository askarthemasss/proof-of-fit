"""Real isolated PostgreSQL bootstrap; no hosted or personal DB access."""
import importlib.util
import os
from pathlib import Path
from secrets import token_urlsafe
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from test_workspace_pg import test_bin

@unittest.skipUnless(test_bin() and importlib.util.find_spec("psycopg"), "Install PostgreSQL test binaries")
class HostedBootstrapTests(unittest.TestCase):
    def test_dedicated_database_owner_runtime_and_no_reinitialization(self):
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from app.hosting_policy import HostingPolicy
        from app.workspace_store import WorkspaceStore
        from app.workspace_admin import create_tenant
        from deploy.hosted_bootstrap import bootstrap, BootstrapError

        with tempfile.TemporaryDirectory(prefix="pft-hosted-bootstrap-") as directory:
            root = Path(directory)
            data = root / "db"
            admin_password, app_password = token_urlsafe(32), token_urlsafe(32)
            pwfile = root / "pw"
            pwfile.write_text(admin_password + "\n")
            pwfile.chmod(0o600)
            with socket.socket() as reserved:
                reserved.bind(("127.0.0.1", 0))
                port = reserved.getsockname()[1]
            def command(name, *args):
                subprocess.run([str(test_bin()/name), *args], check=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
            try:
                command("initdb", "-D", str(data), "-U", "postgres", "--auth=scram-sha-256",
                        "--pwfile", str(pwfile), "--no-locale", "--encoding=UTF8")
            finally:
                pwfile.unlink()
            command("pg_ctl", "-D", str(data), "-l", str(root/"server.log"), "-o",
                    f"-c listen_addresses=127.0.0.1 -c unix_socket_directories='' -p {port}", "-w", "start")
            try:
                # A real local PG cluster exercises SQL and roles. Hosted transport
                # TLS itself is separately validated by policy and deployment smoke.
                super_admin = make_conninfo(host="127.0.0.1", port=port, dbname="postgres",
                                      user="postgres", password=admin_password)
                # Emulate a managed project owner: no PostgreSQL superuser
                # privileges, but dedicated database ownership and CREATEROLE.
                operator_password = token_urlsafe(32)
                with psycopg.connect(super_admin, autocommit=True) as con, con.cursor() as cur:
                    cur.execute(sql.SQL("CREATE ROLE managed_admin LOGIN NOSUPERUSER CREATEROLE CREATEDB PASSWORD {}").format(sql.Literal(operator_password)))
                    cur.execute("CREATE DATABASE dedicated_fit OWNER managed_admin")
                admin = make_conninfo(host="127.0.0.1", port=port, dbname="dedicated_fit",
                                      user="managed_admin", password=operator_password)
                runtime = make_conninfo(host="127.0.0.1", port=port, dbname="dedicated_fit",
                                        user="proof_fit_runtime", password=app_password)
                with psycopg.connect(admin) as connection:
                    bootstrap(connection, app_password)
                    # Persist the completed isolated setup before checking the reject path.
                    connection.commit()
                    with self.assertRaises(BootstrapError):
                        bootstrap(connection, app_password)
                    with connection.cursor() as cur:
                        cur.execute("SELECT rolcreaterole,rolcanlogin,rolsuper FROM pg_roles WHERE rolname='proof_fit_owner'")
                        self.assertEqual(cur.fetchone(), (False,False,False))
                        cur.execute("SELECT pg_get_userbyid(relowner) FROM pg_class WHERE oid='proof_fit.assessment'::regclass")
                        self.assertEqual(cur.fetchone(), ("proof_fit_owner",))
                    principal = create_tenant(connection,"Hosted fixture tenant","Reviewer")
                    other = create_tenant(connection,"Second hosted fixture tenant","Reviewer")
                store = WorkspaceStore(runtime)
                HostingPolicy.validate_runtime_role(store)
                with store.scoped(principal[2]) as (_, identity):
                    self.assertEqual(identity["tenant_name"], "Hosted fixture tenant")

                # Actual hosted request policy, all runtime role validators, MCP
                # approval transactions and telemetry against this real DB.
                # Only the connection-address selection is substituted because
                # the disposable database is loopback and not a hosted TLS server.
                from fastapi.testclient import TestClient
                from test_hosted_app import load_app, ENV, ORIGIN
                with patch.dict(os.environ, ENV, clear=True), patch.object(
                    HostingPolicy, "require_database", return_value=runtime
                ):
                    app = load_app()
                    with TestClient(app, base_url=ORIGIN) as client:
                        a = {"authorization":"Bearer " + principal[2], "origin":ORIGIN}
                        b = {"authorization":"Bearer " + other[2], "origin":ORIGIN}
                        self.assertEqual(client.get("/healthz").json()["mode"],"hosted_workspace")
                        self.assertEqual(client.get("/api/workspace/me").status_code,401)
                        self.assertEqual(client.get("/api/workspace/me",headers=a).json()["tenant_name"],"Hosted fixture tenant")
                        source = {"title":"Hosted fixture","source_url":"https://example.test/reference",
                                  "source_version":"hosted-fixture-v1","text":"quartz transaction evidence"}
                        body = {"query":"quartz","source_version":"hosted-fixture-v1"}
                        bad = dict(a, origin="https://evil.invalid")
                        self.assertEqual(client.post("/api/workspace/documents",json=source,headers=bad).status_code,403)
                        self.assertEqual(client.get("/api/workspace/metrics",headers=a).json()["event_count"],0)
                        saved = client.post("/api/workspace/documents",json=source,headers=a)
                        self.assertEqual(saved.status_code,201)
                        doc_id = saved.json()["id"]
                        hits = client.post("/api/workspace/search",json=body,headers=a)
                        self.assertEqual(hits.status_code,200)
                        self.assertEqual(hits.json()[0]["document_id"],doc_id)
                        self.assertEqual(client.get("/api/workspace/documents/"+doc_id,headers=b).status_code,404)
                        plan = client.post("/api/workspace/agent-runs",json=dict(body,run_id=str(uuid4())),headers=a)
                        self.assertEqual(plan.status_code,201)
                        self.assertEqual(plan.json()["state"],"awaiting_approval")
                        url = "/api/workspace/agent-runs/"+plan.json()["id"]+"/approve"
                        approval = {"effect_sha256":plan.json()["effect_sha256"]}
                        result = client.post(url,json=approval,headers=a)
                        self.assertEqual(result.status_code,200)
                        self.assertEqual(result.json()["state"],"saved")
                        metrics = client.get("/api/workspace/metrics",headers=a)
                        self.assertEqual(metrics.status_code,200)
                        self.assertEqual({operation["operation"] for operation in metrics.json()["operations"]},
                                         {"corpus_ingest","corpus_search","agent_run","agent_approve"})
                        self.assertEqual(client.get("/api/workspace/metrics",headers=b).json()["event_count"],0)
                        # Hosted profile intentionally has no model files; no fake memory is saved.
                        self.assertEqual(client.get("/api/workspace/memory",headers=a).json(),[])
                        memory={"id":str(uuid4()),"document_id":doc_id,"ordinal":0,"summary":"Hosted fixture summary","consent":True}
                        self.assertEqual(client.post("/api/workspace/memory",headers=a,json=memory).status_code,503)
                        self.assertEqual(client.get("/api/workspace/memory",headers=a).json(),[])

            finally:
                command("pg_ctl", "-D", str(data), "-m", "fast", "-w", "stop")
