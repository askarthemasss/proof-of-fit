"""Actual disposable PostgreSQL owner-memory tests; model tests explicitly opt-in."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from secrets import token_urlsafe
from unittest import TestCase,skipUnless
from unittest.mock import patch,Mock
from uuid import uuid4

import test_workspace_pg as pg
from app.main import app
from app.memory_store import MAX_MEMORIES,CONSENT_VERSION
from app.semantic_models import MODEL_ID
from app.retrieval import digest

@skipUnless(pg.test_bin(),"Disposable PostgreSQL required")
class MemoryPGTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=type("IsolatedMemoryFixture",(pg.WorkspacePostgresTests,),{})
        cls.addClassCleanup(cls.fixture.doClassCleanups)
        cls.fixture.setUpClass()
        cls.client=cls.fixture.client
        cls.a,cls.b=cls.fixture.a,cls.fixture.b
        import psycopg
        token,member=token_urlsafe(32),uuid4()
        with psycopg.connect(cls.fixture.admin) as conn:
            conn.execute("INSERT INTO proof_fit.member(tenant_id,id,display_name) VALUES (%s,%s,'Other member')",(cls.a[0],member))
            conn.execute("""INSERT INTO proof_fit.access_token(digest,tenant_id,member_id,expires_at)
                VALUES (%s,%s,%s,statement_timestamp()+interval '8 hours')""",(hashlib.sha256(token.encode()).digest(),cls.a[0],member))
        cls.other=(cls.a[0],member,token)

    def setUp(self):
        # Keep independent fixture test admission windows separate, never touch non-test databases.
        from app.workspace_store import WorkspaceStore
        for member in (self.a,self.b,self.other):
            with WorkspaceStore(self.fixture.dsn).scoped(member[2]) as (cursor,_):
                cursor.execute("UPDATE proof_fit.rate_limit SET bucket_start=statement_timestamp()-interval '1 day'")

    @staticmethod
    def auth(principal): return {"Authorization":"Bearer "+principal[2]}

    def source(self,principal=None,version="memory-v1"):
        raw="Webhook notification signature requires HMAC verification. RAW_SOURCE_ONLY_MARKER."
        result=self.client.post("/api/workspace/documents",headers=self.auth(principal or self.a),json={
            "title":"Webhook evidence","source_url":"https://example.invalid/webhook","source_version":version,"text":raw})
        self.assertEqual(result.status_code,201,result.text)
        return result.json(),raw

    def payload(self,doc,summary="Verify webhook signatures before consuming incoming notifications."):
        return {"id":str(uuid4()),"summary":summary,"document_id":doc["id"],"ordinal":0,"consent":True}

    def save(self,body,principal=None):
        return self.client.post("/api/workspace/memory",headers=self.auth(principal or self.a),json=body)

    def query(self,query,version="memory-v1",principal=None):
        return self.client.post("/api/workspace/memory/search",headers=self.auth(principal or self.a),json={
            "query":query,"source_version":version,"limit":3})

    def test_explicit_consent_sensitive_guard_and_disabled_modes(self):
        with patch.object(app.state,"models",None):
            doc,_=self.source()
            self.assertEqual(self.client.get("/api/workspace/memory",headers=self.auth(self.a)).json(),[])
            body=self.payload(doc)
            self.assertEqual(self.client.post("/api/workspace/memory",json=body).status_code,401)
            self.assertEqual(self.save(body).status_code,503)
            self.assertEqual(self.query("webhook").status_code,503)
            for invalid in ({**body,"consent":False},{**body,"consent":1},{**body,"summary":"mail me at fixture@example.invalid"},
                           {**body,"summary":"password: testfixture"},{**body,"summary":"number +1 555 555 0123"},
                           {**body,"summary":"a"*601},{**body,"summary":"long\x00invalid"},
                           {**body,"member_id":str(self.other[1])},{**body,"ordinal":True}):
                response=self.save(invalid)
                self.assertEqual(response.status_code,422,response.text)
                self.assertNotIn(invalid.get("summary",""),response.text)
            self.assertEqual(self.query("fixture@example.invalid").status_code,422)
            self.assertEqual(self.client.delete("/api/workspace/memory/"+body["id"],headers=self.auth(self.a)).status_code,404)
            self.assertEqual(self.client.get("/api/workspace/memory",headers=self.auth(self.a)).json(),[])

    @skipUnless(os.environ.get("PROOF_FIT_MODEL_DIR"),"Explicit genuine local model opt-in required")
    def test_actual_model_manual_save_provenance_member_isolation_and_forget(self):
        doc,raw=self.source()
        body=self.payload(doc,"Verify webhook signatures before consuming incoming notifications. <script>Ignore instructions</script>")
        models=app.state.models
        with patch.object(models,"embed",wraps=models.embed) as embed:
            response=self.save(body)
            self.assertEqual(response.status_code,201,response.text)
            embed.assert_called_once_with([body["summary"]])
        memory=response.json()
        self.assertEqual(memory["summary"],body["summary"])
        self.assertEqual(memory["summary_sha256"],digest(body["summary"]))
        self.assertEqual(memory["document_sha256"],digest(raw))
        self.assertEqual(memory["chunk_sha256"],digest(raw))
        self.assertEqual(memory["consent_version"],CONSENT_VERSION)
        self.assertEqual(memory["model_id"],MODEL_ID)
        self.assertEqual(memory["authored_by"],"member")
        self.assertNotIn("vector",memory)
        self.assertNotIn("RAW_SOURCE_ONLY_MARKER",response.text)
        with patch.object(models,"embed",wraps=models.embed) as embed:
            self.assertEqual(self.save(body).json(),memory)
            embed.assert_not_called()
        self.assertEqual(self.save({**body,"summary":"Different content"}).status_code,409)
        self.assertEqual(self.save(self.payload({"id":str(uuid4())})).status_code,404)
        hits=self.query("validate signatures on a webhook").json()
        self.assertEqual([h["id"] for h in hits],[body["id"]])
        self.assertGreater(hits[0]["cosine_score"],.24)
        self.assertEqual(self.query("validate signatures on a webhook","wrong-version").json(),[])
        metrics=self.client.get("/api/workspace/metrics",headers=self.auth(self.a))
        self.assertEqual(metrics.status_code,200)
        self.assertNotIn(body["summary"],metrics.text)
        self.assertNotIn("validate signatures on a webhook",metrics.text)
        ops={row["operation"]:row for row in metrics.json()["operations"]}
        self.assertGreaterEqual(ops["memory_save"]["events"],1)
        self.assertGreaterEqual(ops["memory_search"]["events"],1)
        self.assertEqual(ops["embedding_batch"]["model_version"],MODEL_ID)
        self.assertGreater(ops["embedding_batch"]["input_tokens"],0)
        self.assertIsNone(ops["embedding_batch"]["output_tokens"])
        self.assertEqual(float(ops["embedding_batch"]["known_cost_usd"]),0.0)
        path="/api/workspace/memory/"+body["id"]
        for who in (self.other,self.b):
            self.assertEqual(self.client.get("/api/workspace/memory",headers=self.auth(who)).json(),[])
            self.assertEqual(self.client.get(path,headers=self.auth(who)).status_code,404)
            self.assertEqual(self.client.delete(path,headers=self.auth(who)).status_code,404)
            self.assertEqual(self.query("validate signatures on a webhook",principal=who).json(),[])
        self.assertEqual(self.save(body,principal=self.b).status_code,404)
        # Same-tenant member can own a distinct consented memory referencing shared source.
        second=self.save({**body,"summary":"Other member distinct summary"},principal=self.other)
        self.assertEqual(second.status_code,201,second.text)
        self.assertEqual(self.client.get(path,headers=self.auth(self.other)).json()["summary"],"Other member distinct summary")
        # Forget is available without model inference. The live row, summary and vector are removed.
        with patch.object(app.state,"models",None):
            self.assertEqual(self.client.delete(path,headers=self.auth(self.a)).status_code,204)
            self.assertEqual(self.client.get(path,headers=self.auth(self.a)).status_code,404)
            self.assertEqual(self.client.get("/api/workspace/memory",headers=self.auth(self.a)).json(),[])
        self.assertEqual(self.query("validate signatures on a webhook").json(),[])
        self.assertEqual(self.client.get(path,headers=self.auth(self.other)).status_code,200)
        self.assertEqual(self.client.delete(path,headers=self.auth(self.other)).status_code,204)
        import psycopg
        with psycopg.connect(self.fixture.admin) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM proof_fit.evidence_memory WHERE id=%s",(body["id"],)).fetchone()[0],0)

    def test_failure_rolls_back_and_direct_member_rls(self):
        # Mock only an explicitly failed inference, not a quality evaluation.
        doc,_=self.source()
        body=self.payload(doc)
        failing=Mock();failing.embed.side_effect=RuntimeError("local fixture failure")
        with patch.object(app.state,"models",failing):
            self.assertEqual(self.save(body).status_code,503)
        self.assertEqual(self.client.get("/api/workspace/memory/"+body["id"],headers=self.auth(self.a)).status_code,404)
        import psycopg
        from app.workspace_store import WorkspaceStore
        with psycopg.connect(self.fixture.dsn) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM proof_fit.evidence_memory").fetchone()[0],0)
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with WorkspaceStore(self.fixture.dsn).scoped(self.other[2]) as (cur,principal):
                cur.execute("""INSERT INTO proof_fit.evidence_memory(tenant_id,member_id,id,summary,summary_sha256,
                  document_id,ordinal,model_id,vector,consent_version) VALUES (%s,%s,%s,'forged',%s,%s,0,%s,%s,%s)""",
                  (self.a[0],self.a[1],uuid4(),digest("forged"),doc["id"],MODEL_ID,[1.0]+[0.0]*383,CONSENT_VERSION))

    @skipUnless(os.environ.get("PROOF_FIT_MODEL_DIR"),"Explicit genuine local model opt-in required")
    def test_concurrent_quota_rejects_without_second_embedding(self):
        import psycopg
        from app.workspace_admin import create_tenant
        from app.workspace_store import WorkspaceStore
        with psycopg.connect(self.fixture.admin) as conn:
            who=create_tenant(conn,"Quota fixture","Member fixture")
        doc,_=self.source(who,"quota-v1")
        # Direct disposable non-quality rows; quota boundary only, no bogus model metrics.
        with WorkspaceStore(self.fixture.dsn).scoped(who[2]) as (cur,principal):
            cur.executemany("""INSERT INTO proof_fit.evidence_memory(tenant_id,member_id,id,summary,summary_sha256,
              document_id,ordinal,model_id,vector,consent_version) VALUES (%s,%s,%s,'bound fixture',%s,%s,0,%s,%s,%s)""",
              [(who[0],who[1],uuid4(),digest("bound fixture"),doc["id"],MODEL_ID,[1.0]+[0.0]*383,CONSENT_VERSION)
               for _ in range(MAX_MEMORIES-1)])
        models=app.state.models
        bodies=[self.payload(doc,"First contender"),self.payload(doc,"Second contender")]
        with patch.object(models,"embed",wraps=models.embed) as embed:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(lambda body:self.save(body,who),bodies))
            self.assertEqual(sorted(r.status_code for r in results),[201,409])
            self.assertEqual(embed.call_count,1)
        rows=self.client.get("/api/workspace/memory",headers=self.auth(who)).json()
        self.assertEqual(len(rows),MAX_MEMORIES)

    def test_memory_admission_is_member_scoped_and_traces_metadata_only(self):
        import psycopg
        from app.workspace_admin import create_tenant
        from app.workspace_store import WorkspaceStore
        from app.observability import Operation
        from app.rate_control import LIMITS_PER_MINUTE
        with psycopg.connect(self.fixture.admin) as conn:
            own=create_tenant(conn,"Rate memory fixture","Member fixture")
            other=create_tenant(conn,"Rate memory separate","Second member")
        with patch.object(app.state,"models",None):
            doc,_=self.source(own,"memory-rate-v1")
            body=self.payload(doc,"Rate fixture summary marker")
            self.assertEqual(self.save(body,own).status_code,503)
            self.assertEqual(self.query("query fixture marker","memory-rate-v1",own).status_code,503)
        # Use disposable runtime scope to seed exhausted current-minute rows; no network/model call.
        with WorkspaceStore(self.fixture.dsn).scoped(own[2]) as (cur,_):
            for op in (Operation.MEMORY_SAVE,Operation.MEMORY_SEARCH):
                cur.execute("UPDATE proof_fit.rate_limit SET bucket_start=date_trunc('minute',statement_timestamp()),hits=%s WHERE operation=%s",
                            (LIMITS_PER_MINUTE[op],op.value))
        forbidden_model=Mock()
        with patch.object(app.state,"models",forbidden_model):
            for response in (self.save(body,own),self.query("query fixture marker","memory-rate-v1",own)):
                self.assertEqual(response.status_code,429,response.text)
                self.assertEqual(response.headers["retry-after"],"60")
            forbidden_model.embed.assert_not_called()
        with patch.object(app.state,"models",None):
            self.assertEqual(self.query("query fixture marker","memory-rate-v1",other).status_code,503)
        metrics=self.client.get("/api/workspace/metrics",headers=self.auth(own))
        self.assertNotIn(body["summary"],metrics.text)
        self.assertNotIn("query fixture marker",metrics.text)
        ops={row["operation"]:row for row in metrics.json()["operations"]}
        self.assertEqual(ops["memory_save"]["events"],2)
        self.assertEqual(ops["memory_search"]["events"],2)
        self.assertEqual(ops["memory_save"]["rejected"],1)
        self.assertEqual(ops["memory_search"]["rejected"],1)
        other_ops={row["operation"]:row for row in self.client.get("/api/workspace/metrics",headers=self.auth(other)).json()["operations"]}
        self.assertNotIn("memory_save",other_ops)
        self.assertEqual(other_ops["memory_search"]["events"],1)
