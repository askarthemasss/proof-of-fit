"""Actual FastAPI hosted middleware/startup with no external DB requests."""
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.hosting_policy import HostingConfigurationError, HostingPolicy

HOST = "proof-fit.example.test"
ORIGIN = "https://" + HOST
ENV = {
    "VERCEL": "1",
    "PROOF_FIT_HOSTED_ORIGIN": ORIGIN,
    "PROOF_FIT_DATABASE_URL": "postgresql://proof_fit_runtime:fake-test-credential@db.example.test/workspace?sslmode=verify-full",
}


def load_app():
    # Load a distinct module instance without mutating app.main used by
    # the regular tests. This is pure local application construction.
    path = Path(__file__).resolve().parent.parent / "app" / "main.py"
    spec = spec_from_file_location("app.hosted_integration_fixture", path)
    module = module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module.app


class HostedAppTests(unittest.TestCase):
    def test_vercel_import_requires_explicit_origin(self):
        with patch.dict(os.environ, {"VERCEL":"1"}, clear=True):
            with self.assertRaises(HostingConfigurationError):
                load_app()

    def test_startup_fails_closed_without_database(self):
        with patch.dict(os.environ, {"VERCEL":"1","PROOF_FIT_HOSTED_ORIGIN":ORIGIN}, clear=True):
            app = load_app()
            with self.assertRaises(HostingConfigurationError):
                with TestClient(app, base_url=ORIGIN):
                    pass

    def test_http_middleware_and_unauthenticated_api(self):
        # Actual routes/middleware and startup policy are exercised here;
        # the independent PostgreSQL bootstrap test verifies real role access.
        with patch.dict(os.environ, ENV, clear=True), patch.object(HostingPolicy, "validate_runtime_role"), patch("app.agent_runtime.validate_agent_role"), patch("app.memory_store.validate_memory_role"), patch("app.embedding_queue.validate_queue_role"):
            app = load_app()
            with TestClient(app, base_url=ORIGIN) as client:
                response = client.get("/healthz")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["mode"], "hosted_workspace")
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertIn("max-age", response.headers["strict-transport-security"])
                self.assertEqual(client.get("/api/workspace/me").status_code, 401)
                self.assertEqual(client.get("/api/workspace/documents").status_code, 401)
                self.assertEqual(client.get("/api/workspace/memory").status_code, 401)
                self.assertEqual(client.get("/api/workspace/embedding-jobs").status_code, 401)
                self.assertIn(client.get("/healthz", headers={"host":"evil.invalid"}).status_code,(400,403))
                self.assertEqual(client.get("/healthz", headers={"origin":"https://evil.invalid"}).status_code,403)
                self.assertEqual(client.get("/healthz", headers={"x-forwarded-host":"evil.invalid"}).status_code,403)
                self.assertEqual(client.get("http://"+HOST+"/healthz", headers={"x-forwarded-proto":"https"}).status_code,403)
