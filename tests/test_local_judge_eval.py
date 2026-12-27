"""Offline fidelity tests. No socket, credentials or model weights are required."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch, MagicMock

from scripts import local_judge_eval as judge

class LocalJudgeEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads(judge.REPORT.read_bytes())

    def test_recorded_quality_gate_failed(self):
        summary = judge.verify_recorded()
        self.assertEqual(summary["schema_valid"], 15)
        self.assertEqual(summary["metrics"]["valid"], 14)
        self.assertEqual(summary["metrics"]["exact_verdict_and_citations"], 6)
        self.assertEqual(summary["metrics"]["false_supported"], 1)
        self.assertEqual((summary["input_tokens"], summary["output_tokens"]), (3219, 340))
        self.assertFalse(summary["gate_pass"])

    def test_tampered_frozen_case_or_metrics_rejected(self):
        for mutation in (
            lambda r: r.update(gate_pass=True),
            lambda r: r["metrics"].update(false_supported=0),
            lambda r: r["rows"][0]["expected"].update(verdict="insufficient"),
            lambda r: r["rows"][0]["traces"][0].update(model_version="other-model"),
            lambda r: r["rows"][0]["local"].update(evidence_ids=["E2"]),
            lambda r: r["rows"].reverse(),
        ):
            report = copy.deepcopy(self.report)
            mutation(report)
            with self.assertRaises(ValueError):
                judge.verify_report(report)

    def test_all_missing_usage_stays_unknown(self):
        for row in self.report["rows"]:
            for trace in row["traces"]:
                trace.update(input_tokens=None, output_tokens=None, cost_usd=None, cost_provenance="unmeasured")
        summary = judge.verify_report(self.report)
        self.assertIsNone(summary["input_tokens"])
        self.assertIsNone(summary["output_tokens"])
        self.assertEqual(summary["input_tokens_measured_attempts"], 0)
        self.assertEqual(summary["output_tokens_measured_attempts"], 0)

    def test_gate_rejects_citation_and_false_support_failure(self):
        good = {"valid": 15, "verdict_correct": 14, "exact_verdict_and_citations": 14, "false_supported": 0}
        self.assertTrue(judge.gate_pass(good))
        self.assertFalse(judge.gate_pass({**good, "valid": 14}))
        self.assertFalse(judge.gate_pass({**good, "false_supported": 1}))

    @patch("scripts.local_judge_eval.http.client.HTTPConnection")
    def test_transport_fixed_loopback_and_usage(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "model": judge.ALIAS,
            "choices":[{"finish_reason":"stop","message":{"content":'{"verdict":"insufficient","evidence_ids":[]}'}}],
            "usage":{"prompt_tokens": 42,"completion_tokens": 7},
        }).encode()
        result = judge.LocalTransport(18196).execute("system", "untrusted", None)
        connection.assert_called_once_with("127.0.0.1", 18196, timeout=30)
        args, kwargs = connection.return_value.request.call_args
        self.assertEqual(args, ("POST", "/v1/chat/completions"))
        body = json.loads(kwargs["body"])
        self.assertEqual(body["max_tokens"],128)
        self.assertEqual(body["messages"][1]["content"],"untrusted")
        self.assertNotIn("tools",body)
        self.assertEqual(result.usage.input_tokens,42)
        self.assertEqual(result.usage.output_tokens,7)
        connection.return_value.close.assert_called_once()

    @patch("scripts.local_judge_eval.http.client.HTTPConnection")
    def test_rejected_provider_responses(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        base = {"model":judge.ALIAS,"choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}
        for mutation in (
            lambda r: r.update(model="wrong"),
            lambda r: r["choices"][0].update(finish_reason="length"),
            lambda r: r["choices"][0]["message"].update(tool_calls=[{"id":"call"}]),
            lambda r: r["choices"].append(r["choices"][0]),
        ):
            result = copy.deepcopy(base); mutation(result)
            response.read.return_value = json.dumps(result).encode()
            with self.assertRaises(ValueError):
                judge.LocalTransport(18196).execute("system", "untrusted", None)
        response.read.return_value = b"x" * 65537
        with self.assertRaises(RuntimeError):
            judge.LocalTransport(18196).execute("system", "untrusted", None)
        response.status = 302
        response.read.return_value = b""
        with self.assertRaises(RuntimeError):
            judge.LocalTransport(18196).execute("system", "untrusted", None)

    def test_refuses_unbounded_port_timeout(self):
        for port, timeout in [(0,30),(65536,30),(18196,0),(18196,61)]:
            with self.assertRaises(ValueError):
                judge.LocalTransport(port, timeout)
