"""Replay only; no network/provider calls. Both comparators use identical validated source facts."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from time import perf_counter_ns
import argparse
import json
import random
import statistics

from .evidence import digest, read_json, write_json
from .review import ROOT, verified_report

MISSING = object()


def manifest(report):
    """Exact facts required for a retained report; source metadata including URL and digest."""
    facts = {f"context:{k}": v for k, v in report["context"].items()}
    for rec in report["receipts"]:
        facts[f"requirement:{rec['requirement_id']}"] = rec["requirement_sha256"]
    facts.update({f"source:{k}": digest(v) for k, v in report["sources"].items()})
    return facts


def worksheet_rows(report, requirements):
    """Ordinary explicit row formula specifications; avoids trusting reported citations alone."""
    context_keys = sorted(f"context:{k}" for k in report["context"])
    return {
        r["id"]: context_keys + [f"requirement:{r['id']}"] +
        sorted(f"source:{s}" for s in r["sources"])
        for r in requirements
    }


def worksheet_formula(old, current, rows):
    """Strong direct worksheet, early exits when any prerequisite differs."""
    checked = 0
    stale = set()
    for row, cells in rows.items():
        for cell in cells:
            checked += 1
            if old.get(cell, MISSING) != current.get(cell, MISSING):
                stale.add(row)
                break
    return stale, checked


class CachedWorksheet:
    """Competent conventional spreadsheet: reverse cell-reference index and cached formulas."""
    def __init__(self, old, rows):
        self.old = old
        self.cells = {
            field: frozenset(row for row, deps in rows.items() if field in deps)
            for field in set().union(*map(set, rows.values()))
        }

    def evaluate(self, current):
        changed = [
            field for field in self.cells
            if self.old.get(field, MISSING) != current.get(field, MISSING)
        ]
        return set().union(*(self.cells[field] for field in changed)), len(self.cells)


class EvidenceIndex:
    """Typed receipt dependency index. Reconcile trusted, fully verified prior evidence."""
    def __init__(self, report, requirements):
        self.facts = manifest(report)
        self.dependencies = defaultdict(set)
        for req in requirements:
            rid = req["id"]
            for key in report["context"]:
                self.dependencies[f"context:{key}"].add(rid)
            self.dependencies[f"requirement:{rid}"].add(rid)
            for sid in req["sources"]:
                if f"source:{sid}" not in self.facts:
                    raise ValueError("cannot index a report without required source evidence")
                self.dependencies[f"source:{sid}"].add(rid)

    def evaluate(self, current):
        stale = set()
        for fact, dependents in self.dependencies.items():
            if self.facts.get(fact, MISSING) != current.get(fact, MISSING):
                stale.update(dependents)
        return stale, len(self.dependencies)


def blind_cases(deck, reports):
    """Build opaque inputs, without gold or case descriptions, before shuffling."""
    inputs, answers = [], {}
    for n, case in enumerate(deck):
        base = case["base"]
        jobid = digest(["drift-v1", n, base])[:12]
        current = deepcopy(manifest(reports[base]))
        for field, op in case["edits"]:
            if op == "other":
                other = next(v for v in reports if v != base)
                current = deepcopy(manifest(reports[other]))
            elif op == "remove":
                del current[field]
            elif op == "revise":
                current[field] = digest([field, current.get(field), jobid])
            else:
                raise ValueError("unknown scenario action")
        inputs.append((jobid, base, current))
        answers[jobid] = {"expected_stale": sorted(case["stale"]), "description": case["case"]}
    random.Random(421).shuffle(inputs)
    return inputs, answers


def evaluate_workflows(reports, requirements, jobs, rounds=1000):
    results = {}
    methods = {}
    setups = {}
    # Index creation not hidden. Prior evidence validation is common.
    for version, report in reports.items():
        old = manifest(report)
        rows = worksheet_rows(report, requirements)
        started = perf_counter_ns()
        cached = CachedWorksheet(old, rows)
        cached_ns = perf_counter_ns() - started
        started = perf_counter_ns()
        indexed = EvidenceIndex(report, requirements)
        index_ns = perf_counter_ns() - started
        methods[version] = {
            "worksheet_full": lambda cur, old=old, rows=rows: worksheet_formula(old, cur, rows),
            "worksheet_cached": cached.evaluate,
            "proof_index": indexed.evaluate,
        }
        setups[version] = {"worksheet_cached_ns": cached_ns, "proof_index_ns": index_ns,
                           "common_manifest_and_formula_setup_excluded": True}
    for jobid, version, current in jobs:
        # Actual classifications and comparison counts collected once.
        outputs = {}
        prior = {r["requirement_id"]:r["status"] for r in reports[version]["receipts"]}
        for name, fn in methods[version].items():
            stale, comparisons = fn(current)
            outputs[name] = {"stale": sorted(stale), "comparisons": comparisons,
                             "current_status": {rid: "UNKNOWN" if rid in stale else status
                                                for rid, status in prior.items()}}
        # Interleave method measurements, rotate method order to reduce ordering bias.
        names = list(methods[version])
        timings = {name: [] for name in names}
        for n in range(rounds):
            order = names[n % len(names):] + names[:n % len(names)]
            for name in order:
                fn = methods[version][name]
                t0 = perf_counter_ns()
                fn(current)
                timings[name].append(perf_counter_ns() - t0)
        for name in names:
            outputs[name]["median_machine_ns"] = statistics.median(timings[name])
        results[jobid] = {"base": version, "prior_status": prior, "workflows": outputs}
    return results, setups


def score(results, gold):
    summary = defaultdict(lambda: {"correct": 0, "decisions": 0, "false_retained_verified": 0,
                                   "comparisons": 0, "median_ns_sum": 0, "exact_scenarios": 0})
    for jobid, result in results.items():
        expected = set(gold[jobid]["expected_stale"])
        for name, got in result["workflows"].items():
            got_stale = set(got["stale"])
            stats = summary[name]
            stats["exact_scenarios"] += got_stale == expected
            for rid, original in result["prior_status"].items():
                expected_status = "UNKNOWN" if rid in expected else original
                stats["correct"] += (rid in expected) == (rid in got_stale) and got["current_status"][rid] == expected_status
                stats["decisions"] += 1
                stats["false_retained_verified"] += rid in expected and got["current_status"][rid] == "VERIFIED"
            stats["comparisons"] += got["comparisons"]
            stats["median_ns_sum"] += got["median_machine_ns"]
    return dict(summary)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--rounds", type=int, default=1000)
    args = p.parse_args()
    if args.rounds <= 0:
        p.error("--rounds must be positive")
    reports = {
        v: read_json(ROOT / "evidence" / "final" / f"gitea-{v}.json")
        for v in ("1.23.8", "1.24.6")
    }
    validation = {}
    for v, report in reports.items():
        start = perf_counter_ns()
        verified_report(report)
        validation[v] = {"verified": True, "elapsed_ns": perf_counter_ns()-start,
                         "report_sha256":report["receipt_sha256"]}
    reqs = read_json(ROOT / "requirements.json")
    deck = read_json(ROOT / "drift-deck.json")
    jobs, answers = blind_cases(deck, reports)
    results, setup = evaluate_workflows(reports, reqs, jobs, args.rounds)
    summary = score(results, answers)
    write_json(args.out, {"experiment":"Offline drift replay; real old receipts, simulated current manifests; one author; no human/operator timing or external calls.",
                         "timing_rounds":args.rounds, "deck_sha256":digest(deck), "validation":validation,
                         "setup":setup, "blind_inputs":[{"id":i,"base":v,"current":c} for i,v,c in jobs],
                         "gold":answers, "result":results,"summary":summary})
    print(json.dumps(summary,indent=2))

if __name__ == "__main__":
    main()
