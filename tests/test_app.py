import unittest
import tempfile
from pathlib import Path
from shutil import copyfile
from app.catalog import Catalog
from fastapi.testclient import TestClient
from app.main import app
from proof_of_fit.drift import blind_cases
from proof_of_fit.evidence import read_json
from proof_of_fit.review import ROOT

class ArchiveApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = TestClient(app)
        cls.client = cls.context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.context.__exit__(None,None,None)

    def test_local_shell_and_health(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Historical archived evidence only", r.text)
        self.assertIn('name="robots" content="noindex, nofollow"', r.text)
        self.assertEqual(r.headers["x-robots-tag"], "noindex, nofollow")
        self.assertIn('href="/assets/favicon.svg"', r.text)
        icon = self.client.get("/assets/favicon.svg")
        self.assertEqual(icon.status_code, 200)
        self.assertTrue(icon.headers["content-type"].startswith("image/svg+xml"))
        self.assertIn("<svg", icon.text)
        self.assertEqual(icon.headers["x-robots-tag"], "noindex, nofollow")
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])
        self.assertEqual(self.client.get("/assets/app.js").status_code, 200)
        health = self.client.get("/healthz").json()
        self.assertEqual(health["validated_archives"], 2)
        self.assertFalse(health["live_provider"])

    def test_actual_archive_and_details(self):
        for v in ("1.23.8","1.24.6"):
            m = self.client.get(f"/api/fixtures/{v}/matrix").json()
            self.assertFalse(m["simulation"])
            self.assertFalse(m["live_verification"])
            self.assertEqual(len(m["rows"]),12)
            self.assertEqual(sum(r["observed_status"]=="VERIFIED" for r in m["rows"]),9)
            self.assertEqual(sum(r["observed_status"]=="FAILED" for r in m["rows"]),1)
            for row in m["rows"]:
                r = self.client.get(f"/api/fixtures/{v}/receipts/{row['requirement_id']}")
                self.assertEqual(r.status_code,200)
                data = r.json()
                self.assertEqual(data["row"]["receipt_sha256"],row["receipt_sha256"])
                self.assertFalse(data["current_service_verified"])
                self.assertEqual(len(data["observations"]),row["observation_count"])
                for o in data["observations"]:
                    self.assertNotIn("request", o)
                    self.assertNotIn("response", o)
            hook = self.client.get(f"/api/fixtures/{v}/receipts/R08").json()["observations"][-1]
            self.assertEqual(hook["method"],"OBSERVE")
            self.assertIs(hook["received_hmac_valid"],True)
            self.assertEqual(len(hook["received_body_sha256"]),64)
            self.assertIsNone(hook["raw_response_sha256"])

    def test_all_frozen_replays_via_http(self):
        versions = ("1.23.8","1.24.6")
        reports = {v:read_json(ROOT/"evidence"/"final"/f"gitea-{v}.json") for v in versions}
        _, labels = blind_cases(read_json(ROOT/"drift-deck.json"),reports)
        scenarios = self.client.get("/api/scenarios").json()
        self.assertEqual(len(scenarios),16)
        for case in scenarios:
            r = self.client.get(f"/api/fixtures/{case['base']}/matrix",params={"scenario":case["id"]})
            self.assertEqual(r.status_code,200)
            m = r.json()
            self.assertTrue(m["simulation"])
            self.assertFalse(m["live_verification"])
            self.assertEqual(sorted(x["requirement_id"] for x in m["rows"] if x["stale"]),
                             labels[case["id"]]["expected_stale"])
            for row in m["rows"]:
                if row["stale"]: self.assertEqual(row["simulated_status"],"UNKNOWN")

    def test_invalid_scope_and_no_mutation(self):
        self.assertEqual(self.client.get("/api/fixtures/evil/matrix").status_code,422)
        self.assertEqual(self.client.get("/api/fixtures/1.23.8/matrix?scenario=missing").status_code,404)
        case = self.client.get("/api/scenarios").json()[0]
        other = "1.24.6" if case["base"]=="1.23.8" else "1.23.8"
        self.assertEqual(self.client.get(f"/api/fixtures/{other}/matrix?scenario={case['id']}").status_code,409)
        self.assertEqual(self.client.get("/api/fixtures/1.24.6/receipts/R99").status_code,404)
        self.assertEqual(self.client.post("/api/fixtures/1.24.6/matrix",json={}).status_code,405)

    def test_swapped_valid_archive_rejected(self):
        # A sealed, valid report must not be accepted under a different selected release.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "evidence" / "final").mkdir(parents=True)
            copyfile(ROOT / "requirements.json", root / "requirements.json")
            for v in ("1.23.8", "1.24.6"):
                copyfile(ROOT / "evidence" / "final" / "gitea-1.23.8.json",
                         root / "evidence" / "final" / f"gitea-{v}.json")
            with self.assertRaisesRegex(ValueError, "filename/candidate mismatch"):
                Catalog(root)

    def test_cross_origin_and_host_rejected(self):
        self.assertEqual(self.client.get("/healthz",headers={"host":"attacker.invalid"}).status_code,400)
        self.assertEqual(self.client.get("/healthz",headers={"origin":"https://attacker.invalid"}).status_code,403)
        self.assertEqual(self.client.get("/healthz",headers={"sec-fetch-site":"cross-site"}).status_code,403)

if __name__ == "__main__":
    unittest.main()
