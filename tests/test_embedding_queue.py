"""Disposable PostgreSQL queue tests; real local model worker subprocess is opt-in."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import os
from secrets import token_urlsafe
import subprocess
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

import test_workspace_pg as pg


@skipUnless(pg.test_bin() and importlib.util.find_spec("psycopg"),"Requires disposable PostgreSQL")
class QueuePostgresTests(TestCase):
    @classmethod
    def setUpClass(cls):
        pg.WorkspacePostgresTests.setUpClass.__func__(cls)

    def setUp(self):
        import psycopg
        from app.workspace_admin import create_tenant
        from app.workspace_store import WorkspaceStore
        from app.main import app
        self.store = WorkspaceStore(self.dsn)
        with psycopg.connect(self.admin) as conn:
            self.owner=create_tenant(conn,"Queue tests","Owner")
            self.same=(self.owner[0],uuid4(),token_urlsafe(32))
            with conn.cursor() as cur:
                cur.execute("INSERT INTO proof_fit.member(tenant_id,id,display_name) VALUES (%s,%s,'Second member')",self.same[:2])
                cur.execute("""INSERT INTO proof_fit.access_token(digest,tenant_id,member_id,expires_at)
                    VALUES (%s,%s,%s,statement_timestamp()+interval '1 hour')""",
                            (hashlib.sha256(self.same[2].encode()).digest(),*self.same[:2]))
        # Source must lack embeddings even when the model-enabled test suite is running.
        with patch.object(app.state,"models",None):
            response=self.client.post("/api/workspace/documents",headers=self.auth(),json={
                "title":"Queue indexing","source_version":"v1","source_url":"https://example.invalid/queue",
                "text":"Durable worker processes a deferred document embedding."
            })
        self.assertEqual(response.status_code,201,response.text)
        self.document=response.json()["id"]

    def auth(self, principal=None):
        return {"Authorization":"Bearer "+(principal or self.owner)[2]}

    def enqueue(self, job=None, doc=None, principal=None):
        return self.client.post("/api/workspace/embedding-jobs", headers=self.auth(principal),
                                json={"job_id":str(job or uuid4()),"document_id":str(doc or self.document)})

    def detail(self, job, principal=None):
        return self.client.get(f"/api/workspace/embedding-jobs/{job}", headers=self.auth(principal))

    def cancel(self, job, principal=None):
        return self.client.post(f"/api/workspace/embedding-jobs/{job}/cancel",headers=self.auth(principal))

    def claim(self):
        from app.embedding_queue import claim
        with self.store.scoped(self.owner[2]) as (cur,p):
            return claim(cur,p)

    def expire(self, job):
        # Test-only admin fixture forces expiration instead of waiting 120 sec.
        import psycopg
        with psycopg.connect(self.admin) as conn:
            conn.execute("UPDATE proof_fit.embedding_job SET lease_expires_at=clock_timestamp()-interval '1 second' WHERE id=%s",(job,))

    def count(self):
        with self.store.scoped(self.owner[2]) as (cur,_):
            cur.execute("SELECT count(*) AS n FROM proof_fit.source_embedding WHERE document_id=%s",(self.document,))
            return cur.fetchone()["n"]

    def test_scope_idempotence_cancel_and_capacity(self):
        import psycopg
        job=uuid4()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: self.enqueue(job),range(2)))
        self.assertEqual([r.status_code for r in results],[201,201])
        self.assertEqual(results[0].json(),results[1].json())
        self.assertEqual(self.enqueue(job,uuid4()).status_code,409)
        self.assertEqual(self.enqueue(principal=self.b).status_code,404)
        self.assertEqual(self.detail(job,self.same).status_code,404)
        self.assertEqual(self.cancel(job,self.b).status_code,404)
        self.assertEqual(self.client.get("/api/workspace/embedding-jobs",headers=self.auth(self.same)).json(),[])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM proof_fit.embedding_job WHERE id=%s",(job,)).fetchone()[0],0)
        self.assertEqual(self.cancel(job).json()["state"],"cancelled")
        self.assertEqual(self.cancel(job).json()["state"],"cancelled")
        for _ in range(20):
            self.assertEqual(self.enqueue().status_code,201)
        self.assertEqual(self.enqueue().status_code,409)

    def test_claim_concurrency_lease_recovery_and_atomic_rollback(self):
        from app.embedding_queue import execute_claim
        from app.semantic_models import ModelUnavailable
        from app.embedding_worker import work_once
        class ModelFixture:
            def embed(self,texts):
                return [[0.1]*384 for _ in texts]
        response=self.enqueue()
        self.assertEqual(response.status_code,201)
        job=response.json()["id"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            tickets=list(pool.map(lambda _:self.claim(),range(4)))
        first=next(t for t in tickets if t)
        self.assertEqual(sum(t is not None for t in tickets),1)
        self.assertEqual(self.cancel(job).status_code,409)
        running=self.detail(job).json()
        self.assertEqual(running["state"],"running")
        self.assertEqual(len(running["history"]),running["attempts"])
        self.assertEqual(running["history"][-1]["state"],"running")
        self.expire(job)
        second=self.claim()
        self.assertNotEqual(first["lease_id"],second["lease_id"])
        with self.store.scoped(self.owner[2]) as (cur,p):
            self.assertFalse(execute_claim(cur,p,first,ModelFixture()))
        self.expire(job)
        # Inject failure AFTER actual insert, proving embedding and terminal status share a transaction.
        from app.semantic_retrieval import index_document
        def insert_then_fail(cur,p,doc,models):
            index_document(cur,p,doc,models)
            raise ModelUnavailable("intentional fixture")
        with patch("app.embedding_queue.index_document",insert_then_fail):
            self.assertEqual(work_once(self.store,self.owner[2],ModelFixture()),"attempt_failed")
        self.assertEqual(self.count(),0)
        outcome=self.detail(job).json()
        self.assertEqual(outcome["state"],"failed")
        self.assertEqual([a["state"] for a in outcome["history"]],["expired","expired","failed"])
        self.assertEqual(outcome["attempts"],3)
        self.assertEqual(self.enqueue(job).json(),outcome)
        self.assertIsNone(self.claim())

    def test_worker_uses_sync_embedding_budget_without_consuming_attempt(self):
        from app.embedding_worker import work_once
        from app.rate_control import reserve_operation
        from app.observability import Operation
        class ModelFixture:
            def embed(self,texts):
                return [[0.1]*384 for _ in texts]
        job=self.enqueue().json()["id"]
        with self.store.scoped(self.owner[2]) as (cur,p):
            self.assertTrue(reserve_operation(cur,p,Operation.DOCUMENT_EMBED))
            # A future saturated bucket avoids a flaky minute boundary in tests.
            cur.execute("""UPDATE proof_fit.rate_limit SET hits=4,bucket_start=statement_timestamp()+interval '2 minutes'
                WHERE operation='document_embed'""")
        self.assertEqual(work_once(self.store,self.owner[2],ModelFixture()),"rate_limited")
        self.assertEqual(self.detail(job).json()["attempts"],0)
        self.assertEqual(self.detail(job).json()["state"],"queued")
        with self.store.scoped(self.owner[2]) as (cur,_):
            cur.execute("UPDATE proof_fit.rate_limit SET bucket_start=statement_timestamp()-interval '2 minutes' WHERE operation='document_embed'")
        self.assertEqual(work_once(self.store,self.owner[2],ModelFixture()),"succeeded")
        with self.store.scoped(self.owner[2]) as (cur,_):
            cur.execute("SELECT status,error_code FROM proof_fit.trace_event WHERE operation='embedding_worker' ORDER BY created_at")
            self.assertEqual(cur.fetchall(),[{"status":"rejected","error_code":"rate_limited"},{"status":"ok","error_code":None}])

    def test_worker_process_exit_after_committed_claim(self):
        from app.embedding_worker import work_once
        class ModelFixture:
            def embed(self,texts):
                return [[0.1]*384 for _ in texts]
        job=self.enqueue().json()["id"]
        script="""import os
from app.workspace_store import WorkspaceStore
from app.embedding_queue import claim
store=WorkspaceStore(os.environ['PROOF_FIT_DATABASE_URL'])
with store.scoped(os.environ['PROOF_FIT_WORKER_TOKEN']) as (cur,p):
    assert claim(cur,p) is not None
os._exit(27)
"""
        outcome=subprocess.run([sys.executable,"-c",script],env={**os.environ,
            "PROOF_FIT_DATABASE_URL":self.dsn,"PROOF_FIT_WORKER_TOKEN":self.owner[2]},
            capture_output=True,timeout=30)
        self.assertEqual(outcome.returncode,27)
        self.assertEqual(self.detail(job).json()["state"],"running")
        self.assertEqual(self.count(),0)
        self.expire(job)
        self.assertEqual(work_once(self.store,self.owner[2],ModelFixture()),"succeeded")
        self.assertEqual([r["state"] for r in self.detail(job).json()["history"]],["expired","succeeded"])
        self.assertEqual(self.count(),1)

    def test_expired_last_attempt_terminal_and_successful_retry(self):
        from app.embedding_worker import work_once
        class ModelFixture:
            def embed(self,texts):
                return [[0.1]*384 for _ in texts]
        first=self.enqueue().json()["id"]
        for _ in range(3):
            self.assertIsNotNone(self.claim())
            self.expire(first)
        self.assertIsNone(self.claim())
        self.assertEqual(self.detail(first).json()["state"],"failed")
        next_job=self.enqueue().json()["id"]
        self.assertEqual(work_once(self.store,self.owner[2],ModelFixture()),"succeeded")
        self.assertEqual(self.detail(next_job).json()["embedded_chunks"],1)
        self.assertEqual(self.count(),1)
        # Another explicit job for the same immutable document is idempotent at the effect layer.
        self.enqueue()
        self.assertEqual(work_once(self.store,self.owner[2],ModelFixture()),"succeeded")
        self.assertEqual(self.count(),1)

    @skipUnless(os.environ.get("PROOF_FIT_MODEL_DIR"),"Explicit opt-in pinned real local ONNX files")
    def test_real_cli_process_and_retrieval(self):
        job=self.enqueue().json()["id"]
        env={**os.environ,"PROOF_FIT_DATABASE_URL":self.dsn,"PROOF_FIT_WORKER_TOKEN":self.owner[2]}
        result=subprocess.run([sys.executable,"-m","app.embedding_worker","--max-jobs","2"],
                              env=env,capture_output=True,text=True,timeout=120)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('"succeeded"',result.stdout)
        self.assertIn('"idle"',result.stdout)
        self.assertEqual(self.count(),1)
        self.assertEqual(self.detail(job).json()["history"][0]["state"],"succeeded")
        response=self.client.post("/api/workspace/search",headers=self.auth(),json={
            "query":"deferred document embedding","source_version":"v1","mode":"semantic","limit":3})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()[0]["document_id"],self.document)
        with self.store.scoped(self.owner[2]) as (cur,_):
            cur.execute("SELECT operation,input_tokens,cost_provenance FROM proof_fit.trace_event WHERE operation IN ('embedding_worker','embedding_batch')")
            rows=cur.fetchall()
        self.assertTrue(any(r["operation"]=="embedding_worker" and r["cost_provenance"]=="no_provider_charge" for r in rows))
        self.assertTrue(any(r["operation"]=="embedding_batch" and r["input_tokens"]>0 for r in rows))
