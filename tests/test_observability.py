"""Observability records execution metadata, not private prompts or inputs."""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import importlib.util
import os
from pathlib import Path
import socket
from secrets import token_urlsafe
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from starlette.datastructures import Headers
from app.observability import (
    Operation, TraceEvent, WorkspaceMetrics, append_event, load_metrics,
    observe_workspace, summarize, verify_trace_table,
)

def event(**overrides):
    values=dict(operation=Operation.CORPUS_SEARCH,status="ok",duration_ms=2.0)
    values.update(overrides)
    return TraceEvent(**values)

class MetricsTests(unittest.TestCase):
    def test_provenance_and_payload_rejection(self):
        self.assertIsNone(event().cost_usd)
        self.assertEqual(event(cost_usd=0,cost_provenance="no_provider_charge").cost_usd,0)
        for values in (
            {"cost_usd":0}, {"cost_provenance":"no_provider_charge"},
            {"cost_usd":Decimal("1.23"),"cost_provenance":"no_provider_charge"},
            {"cost_provenance":"provider_reported"}, {"input_tokens":-1},
            {"duration_ms":float("nan")}, {"duration_ms":float("inf")},
            {"raw_prompt":"private text"}, {"model_version":"a@b.com"},
            {"status":"error"}, {"error_code":"internal_error"},
        ):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                event(**values)

    def test_metrics_p95_and_missing_vs_measured_zero(self):
        created=datetime.now(timezone.utc)
        sample=[dict(operation="corpus_search",status="ok",duration_ms=float(i),
                     input_tokens=None,output_tokens=None,cost_usd=None,created_at=created) for i in range(1,21)]
        sample[0].update(input_tokens=0,output_tokens=0,cost_usd=Decimal(0))
        sample[-2].update(status="error")
        sample[-1].update(status="rejected")
        s=summarize(sample)
        self.assertFalse(s.truncated)
        metric=s.operations[0]
        self.assertEqual((metric.events,metric.failed,metric.rejected,metric.p95_latency_ms),(20,1,1,19))
        self.assertEqual((metric.input_tokens,metric.input_tokens_measured),(0,1))
        self.assertEqual((metric.known_cost_usd,metric.cost_measured),(Decimal(0),1))
        self.assertTrue(summarize(sample,limit=10).truncated)
        self.assertIsNone(summarize(sample[1:]).operations[0].known_cost_usd)
        self.assertEqual(summarize([]).event_count,0)

    def test_distinct_version_coverage(self):
        row=dict(operation="embedding_batch",status="ok",duration_ms=1.0,
                 input_tokens=8,output_tokens=None,cost_usd=Decimal(0),created_at=datetime.now(timezone.utc))
        metrics=summarize([{**row,"model_version":"embed-v1"},
                           {**row,"model_version":"embed-v2","input_tokens":10}])
        self.assertEqual([(r.model_version,r.input_tokens) for r in metrics.operations],[("embed-v1",8),("embed-v2",10)])

    def test_failed_telemetry_preserves_operation_outcome(self):
        class BadStore:
            @contextmanager
            def scoped(self,token):
                raise RuntimeError("PRIVATE")
                yield
        request=SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(workspace=BadStore())),
                                headers=Headers({"Authorization":"Bearer private"}))
        with self.assertLogs("app.observability",level="WARNING") as logs:
            with self.assertRaisesRegex(ValueError,"primary"):
                with observe_workspace(request,Operation.CORPUS_SEARCH):
                    raise ValueError("primary")
        self.assertNotIn("PRIVATE"," ".join(logs.output))
        with self.assertLogs("app.observability",level="WARNING"):
            with observe_workspace(request,Operation.CORPUS_SEARCH):
                completed=True
        self.assertTrue(completed)


def test_bin():
    if os.environ.get("PG_BIN_DIR"):
        return Path(os.environ["PG_BIN_DIR"])
    spec=importlib.util.find_spec("pgserver")
    if spec and spec.origin:
        return Path(spec.origin).parent/"pginstall"/"bin"
    return None

@unittest.skipUnless(test_bin() and importlib.util.find_spec("psycopg"),"Install disposable test PostgreSQL")
class TracePostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from app.workspace_admin import create_tenant
        from app.workspace_store import WorkspaceStore
        temp=tempfile.TemporaryDirectory(prefix="pft-trace-pg-")
        cls.addClassCleanup(temp.cleanup)
        root=Path(temp.name)
        data=root/"db"
        bin_dir=test_bin()
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            port=s.getsockname()[1]
        admin_password,api_password=token_urlsafe(32),token_urlsafe(32)
        pwfile=root/"pw"
        pwfile.write_text(admin_password+"\n")
        pwfile.chmod(0o600)
        try:
            subprocess.run([str(bin_dir/"initdb"),"-D",str(data),"-U","postgres","--auth=scram-sha-256",
                            "--pwfile",str(pwfile),"--no-locale","--encoding=UTF8"],check=True,
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45)
        finally:
            pwfile.unlink()
        subprocess.run([str(bin_dir/"pg_ctl"),"-D",str(data),"-l",str(root/"server.log"),"-o",
                        f"-c listen_addresses=127.0.0.1 -c unix_socket_directories='' -p {port}","-w","start"],
                       check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45)
        cls.addClassCleanup(subprocess.run,[str(bin_dir/"pg_ctl"),"-D",str(data),"-m","fast","-w","stop"],
                            check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45)
        cls.admin=make_conninfo(host="127.0.0.1",port=port,dbname="postgres",user="postgres",password=admin_password)
        api=make_conninfo(host="127.0.0.1",port=port,dbname="postgres",user="proof_trace_fixture",password=api_password)
        migrations=sorted((Path(__file__).resolve().parents[1]/"migrations").glob("000*.sql"))
        member_id=uuid4()
        member_token=token_urlsafe(32)
        with psycopg.connect(cls.admin) as connection:
            with connection.cursor() as cursor:
                for migration in migrations:
                    cursor.execute(migration.read_text())
                cursor.execute(sql.SQL("CREATE ROLE proof_trace_fixture LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD {}").format(sql.Literal(api_password)))
                cursor.execute("GRANT proof_fit_app TO proof_trace_fixture")
            cls.a=create_tenant(connection,"A","Alpha")
            cls.b=create_tenant(connection,"B","Beta")
            with connection.cursor() as cursor:
                cursor.execute("INSERT INTO proof_fit.member(tenant_id,id,display_name) VALUES (%s,%s,'Same tenant member')",(cls.a[0],member_id))
                cursor.execute("""INSERT INTO proof_fit.access_token(digest,tenant_id,member_id,expires_at)
                    VALUES (%s,%s,%s,statement_timestamp()+interval '1 hour')""",
                    (hashlib.sha256(member_token.encode("ascii")).digest(),cls.a[0],member_id))
        cls.c=(cls.a[0],member_id,member_token)
        cls.store=WorkspaceStore(api)
        with cls.store.scoped(cls.a[2]) as (cursor,_):
            verify_trace_table(cursor)

    def request(self, token):
        return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(workspace=self.store)),
                               headers=Headers({"Authorization":"Bearer "+token}))

    def test_concurrent_rate_limit_and_scope(self):
        from app.rate_control import reserve_operation, verify_rate_table
        # Member A and member C each get independent full budgets despite
        # sharing tenant membership; tenant B cannot read or mutate A's row.
        def attempt(token):
            with self.store.scoped(token) as (cursor,principal):
                return reserve_operation(cursor,principal,Operation.CORPUS_INGEST)
        with self.store.scoped(self.a[2]) as (cursor,_):
            verify_rate_table(cursor)
        for _round in range(2):
            with self.store.scoped(self.a[2]) as (cursor,_):
                cursor.execute("UPDATE proof_fit.rate_limit SET bucket_start=statement_timestamp()-interval '1 day' WHERE operation='corpus_ingest'")
                cursor.execute("SELECT date_trunc('minute',statement_timestamp()) AS minute")
                before=cursor.fetchone()["minute"]
            with ThreadPoolExecutor(max_workers=8) as pool:
                admissions=list(pool.map(attempt,[self.a[2]]*16))
            with self.store.scoped(self.a[2]) as (cursor,_):
                cursor.execute("SELECT hits,bucket_start,date_trunc('minute',statement_timestamp()) AS minute FROM proof_fit.rate_limit WHERE operation='corpus_ingest'")
                row=cursor.fetchone()
                self.assertLessEqual(row["hits"],12)
            if before==row["minute"]:
                self.assertEqual(sum(admissions),12)
                self.assertEqual(row["hits"],12)
                break
        else:
            self.fail("Concurrent rate test crossed two minute boundaries")
        self.assertTrue(attempt(self.b[2]))
        self.assertTrue(attempt(self.c[2]))
        with self.store.scoped(self.b[2]) as (cursor,_):
            cursor.execute("SELECT hits FROM proof_fit.rate_limit WHERE tenant_id=%s AND member_id=%s",(self.a[0],self.a[1]))
            self.assertIsNone(cursor.fetchone())
        # Test stale bucket renewal without waiting for a full minute.
        with self.store.scoped(self.a[2]) as (cursor,_):
            cursor.execute("UPDATE proof_fit.rate_limit SET bucket_start=statement_timestamp()-interval '1 day' WHERE operation='corpus_ingest'")
        self.assertTrue(attempt(self.a[2]))
        with self.store.scoped(self.a[2]) as (cursor,_):
            cursor.execute("SELECT hits FROM proof_fit.rate_limit WHERE operation='corpus_ingest'")
            self.assertEqual(cursor.fetchone()["hits"],1)

    def test_member_scope_and_immutable_events(self):
        import psycopg
        with self.store.scoped(self.a[2]) as (cursor,principal):
            append_event(cursor,principal,event(model_version="local-model-v1",cost_usd=0,cost_provenance="no_provider_charge"))
            cursor.execute("SELECT id,tenant_id,member_id FROM proof_fit.trace_event WHERE model_version='local-model-v1'")
            row=cursor.fetchone()
        for other in (self.b,self.c):
            with self.store.scoped(other[2]) as (cursor,principal):
                cursor.execute("SELECT id FROM proof_fit.trace_event WHERE id=%s",(row["id"],))
                self.assertIsNone(cursor.fetchone())
            with self.assertRaises(psycopg.Error):
                with self.store.scoped(other[2]) as (cursor,principal):
                    append_event(cursor,{"tenant_id":self.a[0],"member_id":self.a[1]},event())
        for sql in ("UPDATE proof_fit.trace_event SET duration_ms=0", "DELETE FROM proof_fit.trace_event"):
            with self.assertRaises(psycopg.Error):
                with self.store.scoped(self.a[2]) as (cursor,_):
                    cursor.execute(sql)

    def test_observed_success_and_rejected_and_rollback_error(self):
        req=self.request(self.c[2])
        with observe_workspace(req,Operation.CORPUS_INGEST,cost_provenance="no_provider_charge"):
            pass
        with self.assertRaises(HTTPException):
            with observe_workspace(req,Operation.CORPUS_INGEST,cost_provenance="no_provider_charge"):
                raise HTTPException(409,"private customer data")
        with self.assertRaises(Exception):
            with observe_workspace(req,Operation.CORPUS_INGEST):
                with self.store.scoped(self.c[2]) as (cursor,_):
                    cursor.execute("SELECT 1/0")
        # Trace failures recorded after original action rollback; no private error bodies.
        with self.store.scoped(self.c[2]) as (cursor,_):
            s=load_metrics(cursor)
            metric=s.operations[0]
            self.assertEqual((metric.events,metric.failed,metric.rejected),(3,1,1))
            self.assertEqual(metric.cost_measured,2)
            self.assertEqual(metric.known_cost_usd,0)
            cursor.execute("SELECT error_code,duration_ms FROM proof_fit.trace_event ORDER BY created_at")
            self.assertEqual([r["error_code"] for r in cursor.fetchall()],[None,"conflict","internal_error"])
        with observe_workspace(self.request("x"*43),Operation.CORPUS_SEARCH):
            pass
        with self.store.scoped(self.c[2]) as (cursor,_):
            self.assertEqual(load_metrics(cursor).event_count,3)

if __name__=="__main__":
    unittest.main()
