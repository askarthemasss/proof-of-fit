import unittest
from pathlib import Path
from proof_of_fit.evidence import read_json,seal
from proof_of_fit.review import verified_report,worksheet_baseline
from proof_of_fit.verdicts import decide
ROOT=Path(__file__).resolve().parent.parent
class ActualEvidence(unittest.TestCase):
    def setUp(self):self.report=read_json(ROOT/"evidence/final/gitea-1.24.6.json")
    def test_both_actual_reports_reproduce(self):
        for ver in ("1.23.8","1.24.6"):
            with self.subTest(version=ver):
                report=read_json(ROOT/f"evidence/final/gitea-{ver}.json")
                self.assertTrue(verified_report(report))
                self.assertEqual(worksheet_baseline(report),{r["requirement_id"]:r["status"] for r in report["receipts"]})
    def test_resealed_false_green_rejected(self):
        rec=self.report["receipts"][8]
        self.assertEqual(rec["status"],"FAILED")
        self.report["receipts"][8]=seal({**rec,"status":"VERIFIED"})
        with self.assertRaises(ValueError):verified_report(seal(self.report))
    def test_resealed_unrelated_requirement_claim_rejected(self):
        rec=self.report["receipts"][0]
        self.report["receipts"][0]=seal({**rec,"requirement":"An unrelated feature not tested by this observation"})
        with self.assertRaisesRegex(ValueError,"requirement spec mismatch"):
            verified_report(seal(self.report))
    def test_resealed_fake_hmac_rejected(self):
        rec=self.report["receipts"][7]
        event=rec["observations"][-1]
        rec["observations"][-1]=seal({**event,"response":{**event["response"],"hmac_valid":False}})
        self.report["receipts"][7]=seal(rec)
        with self.assertRaises(ValueError):verified_report(seal(self.report))
    def test_wrong_same_key_receipt_unknown(self):
        rec=self.report["receipts"][8];obs=rec["observations"]
        obs[2]=seal({**obs[2],"approved_headers":{"Idempotency-Key":"other"}})
        req=read_json(ROOT/"requirements.json")[8]
        self.assertEqual(decide(req,obs,self.report["fixture"],self.report["sources"],self.report["context"])[0],"UNKNOWN")
    def test_missing_webhook_unknown(self):
        rec=self.report["receipts"][7];req=read_json(ROOT/"requirements.json")[7]
        self.assertEqual(decide(req,rec["observations"][:-1],self.report["fixture"],self.report["sources"],self.report["context"])[0],"UNKNOWN")
if __name__=="__main__":unittest.main()
