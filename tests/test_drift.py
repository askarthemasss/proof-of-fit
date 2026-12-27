import unittest
from copy import deepcopy

from proof_of_fit.drift import (EvidenceIndex, CachedWorksheet, manifest, worksheet_rows,
                                worksheet_formula, blind_cases, evaluate_workflows, score)
from proof_of_fit.evidence import read_json
from proof_of_fit.review import ROOT, verified_report


class DriftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reports = {v: read_json(ROOT / "evidence" / "final" / f"gitea-{v}.json")
                       for v in ("1.23.8", "1.24.6")}
        cls.requirements = read_json(ROOT / "requirements.json")
        cls.deck = read_json(ROOT / "drift-deck.json")
        for r in cls.reports.values():
            verified_report(r)

    def test_blind_held_out_replay(self):
        jobs, gold = blind_cases(self.deck, self.reports)
        self.assertEqual(len(jobs), 16)
        self.assertEqual(len({i for i, _, _ in jobs}), 16)
        for job_id, version, current in jobs:
            self.assertNotIn("expected_stale", current)
            self.assertNotIn("description", current)
            self.assertIn(version, self.reports)
        result, setup = evaluate_workflows(self.reports, self.requirements, jobs, rounds=1)
        summary = score(result, gold)
        for record in summary.values():
            self.assertEqual(record["decisions"], 192)
            self.assertEqual(record["correct"], 192)
            self.assertEqual(record["exact_scenarios"], 16)
            self.assertEqual(record["false_retained_verified"], 0)
        self.assertLess(summary["proof_index"]["comparisons"],
                        0.75 * summary["worksheet_full"]["comparisons"])
        self.assertEqual(summary["proof_index"]["comparisons"],
                         summary["worksheet_cached"]["comparisons"])

    def test_independent_report_can_substitute_own_identical_target(self):
        first, second = self.reports.values()
        ix1 = EvidenceIndex(first, self.requirements)
        ix2 = EvidenceIndex(second, self.requirements)
        self.assertEqual(len(ix1.evaluate(manifest(second))[0]), 12)
        self.assertEqual(ix2.evaluate(manifest(second))[0], set())

    def test_scope_and_approval_are_not_ignored(self):
        report = self.reports["1.23.8"]
        index = EvidenceIndex(report, self.requirements)
        current = manifest(report)
        for field in report["context"]:
            broken = dict(current)
            broken.pop("context:" + field)
            self.assertEqual(len(index.evaluate(broken)[0]), 12)

    def test_missing_prior_source_fails_closed(self):
        report = deepcopy(self.reports["1.24.6"])
        del report["sources"]["webhooks"]
        with self.assertRaises(ValueError):
            EvidenceIndex(report, self.requirements)

    def test_irrelevant_addition_and_source_change(self):
        report = self.reports["1.24.6"]
        original = manifest(report)
        rows = worksheet_rows(report, self.requirements)
        current = dict(original, **{"source:no-dependency": "new"})
        for method in (EvidenceIndex(report,self.requirements).evaluate,
                       CachedWorksheet(original,rows).evaluate,
                       lambda current: worksheet_formula(original,current,rows)):
            self.assertEqual(method(current)[0], set())
        current["source:webhooks"] = "changed"
        self.assertEqual(EvidenceIndex(report,self.requirements).evaluate(current)[0], {"R08"})

if __name__ == "__main__":
    unittest.main()
