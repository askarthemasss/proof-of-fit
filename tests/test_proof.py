import unittest
from proof_of_fit.evidence import make_receipt,seal,sanitize,digest,validate_seal
from proof_of_fit.verdicts import decide
from proof_of_fit.sandbox import validate_request,REPO,OTHER
class Guards(unittest.TestCase):
    def setUp(self):
        self.ctx={"candidate":"gitea-1.23.8","run_id":"run-a","binary_sha256":"binary","config_sha256":"config","approval_sha256":"grant"}
        self.req={"id":"R01","requirement":"identity","steps":["profile"],"sources":[]}
        self.obs=seal({"candidate":"gitea-1.23.8","run_id":"run-a","scope":"R01","step":"profile","status":200,"response":{"login":"pofowner"}})
    def test_approve_required(self):
        with self.assertRaises(PermissionError):validate_request("POST",REPO+"/issues",False,"R04","create")
    def test_no_arbitrary_destination(self):
        with self.assertRaises(PermissionError):validate_request("GET","https://example.invalid",True,"R01","profile")
    def test_no_wrong_scope(self):
        with self.assertRaises(PermissionError):validate_request("POST",OTHER+"/issues",True,"R04","create")
    def test_no_unplanned_step(self):
        with self.assertRaises(PermissionError):validate_request("PATCH",REPO+"/issues/1",True,"R01","delete")
    def test_verified_control(self):self.assertEqual(decide(self.req,[self.obs],{}, {},self.ctx)[0],"VERIFIED")
    def test_missing_observation_unknown(self):self.assertEqual(decide(self.req,[],{}, {},self.ctx)[0],"UNKNOWN")
    def test_unsealed_tampering_unknown(self):
        changed={**self.obs,"response":{"login":"not-owner"}}
        self.assertFalse(validate_seal(changed))
        self.assertEqual(decide(self.req,[changed],{}, {},self.ctx)[0],"UNKNOWN")
    def test_cross_run_receipt_unknown(self):
        changed=seal({**self.obs,"run_id":"run-b"})
        self.assertEqual(decide(self.req,[changed],{}, {},self.ctx)[0],"UNKNOWN")
    def test_cross_scope_receipt_unknown(self):
        changed=seal({**self.obs,"scope":"R99"})
        self.assertEqual(decide(self.req,[changed],{}, {},self.ctx)[0],"UNKNOWN")
    def test_wrong_identity_failed(self):
        changed=seal({**self.obs,"response":{"login":"not-owner"}})
        self.assertEqual(decide(self.req,[changed],{}, {},self.ctx)[0],"FAILED")
    def test_http_error_never_verified(self):
        changed=seal({**self.obs,"status":403})
        self.assertEqual(decide(self.req,[changed],{}, {},self.ctx)[0],"UNKNOWN")
    def test_doc_only_never_promotes(self):
        req={"id":"R11","steps":[]}
        self.assertEqual(decide(req,[],{},{"api-usage":{"scope":"version-family","ssh_http_signature_mentioned":True}},self.ctx)[0],"DOC_ONLY")
        self.assertEqual(decide(req,[],{},{"api-usage":{"scope":"latest","ssh_http_signature_mentioned":True}},self.ctx)[0],"UNKNOWN")
    def test_gitea_patch_created_status_and_readback(self):
        req={"id":"R05","steps":["close","closed_readback","reopen","open_readback"]}
        events=[seal({"candidate":self.ctx["candidate"],"run_id":"run-a","scope":"R05","step":step,"status":status,"response":{"number":1,"state":state}}) for step,status,state in [("close",201,"closed"),("closed_readback",200,"closed"),("reopen",201,"open"),("open_readback",200,"open")]]
        self.assertEqual(decide(req,events,{"seed_ids":[1]},{},self.ctx)[0],"VERIFIED")
        self.assertEqual(decide(req,events[:-1],{"seed_ids":[1]},{},self.ctx)[0],"UNKNOWN")
    def test_no_verdict_without_receipt(self):
        with self.assertRaises(ValueError):make_receipt(self.ctx,self.req,"VERIFIED","anything",[],[])
    def test_no_cross_candidate_receipt(self):
        changed=seal({**self.obs,"candidate":"other"})
        with self.assertRaises(ValueError):make_receipt(self.ctx,self.req,"VERIFIED","fake",[changed],[],evidence_complete=True)
    def test_nested_secret_redaction(self):
        self.assertEqual(sanitize({"config":{"secret":"local-value"},"token":"abc"}),{"config":{"secret":"[REDACTED]"},"token":"[REDACTED]"})
    def test_unapproved_R12_never_verified(self):
        self.assertEqual(decide({"id":"R12","steps":[]},[self.obs],{},{},self.ctx)[0],"UNKNOWN")
if __name__=="__main__":unittest.main()
