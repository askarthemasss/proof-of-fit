"""Verified immutable fixture catalog and replay; no network or environment mutation."""
from __future__ import annotations

from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict

from proof_of_fit.drift import EvidenceIndex, blind_cases
from proof_of_fit.evidence import read_json
from proof_of_fit.review import ROOT, verified_report

Verdict = Literal["VERIFIED", "FAILED", "UNKNOWN", "DOC_ONLY", "CONTRADICTORY"]
Version = Literal["1.23.8", "1.24.6"]

class StrictResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

class Source(StrictResponse):
    id: str
    url: str
    scope: str
    section: str
    source_sha256: str
    section_links: list[str]

class ProofRow(StrictResponse):
    requirement_id: str
    requirement: str
    observed_status: Verdict
    simulated_status: Verdict
    stale: bool
    reason: str
    observed_at: str
    receipt_sha256: str
    observation_count: int
    citations: list[Source]

class Matrix(StrictResponse):
    candidate: str
    archive_receipt_sha256: str
    evidence_kind: Literal["historical_actual_local_execution"]
    live_verification: Literal[False]
    scenario_id: str | None
    simulation: bool
    rows: list[ProofRow]

class Scenario(StrictResponse):
    id: str
    base: Version
    description: str

class Observation(StrictResponse):
    step: str
    method: str
    path: str
    status: int
    elapsed_ms: float
    receipt_sha256: str
    # Deliberately omit raw request/response bodies from the UI.
    raw_response_sha256: str | None = None
    received_body_sha256: str | None = None
    received_hmac_valid: bool | None = None

class Receipt(StrictResponse):
    candidate: str
    row: ProofRow
    observations: list[Observation]
    current_service_verified: Literal[False]


class Catalog:
    def __init__(self, root: Path = ROOT):
        self.requirements = read_json(root / "requirements.json")
        self.reports = {
            version: read_json(root / "evidence" / "final" / f"gitea-{version}.json")
            for version in ("1.23.8", "1.24.6")
        }
        for version, report in self.reports.items():
            verified_report(report)
            if report["context"]["candidate"] != f"gitea-{version}":
                raise ValueError("archive filename/candidate mismatch")
        self.indices = {
            version: EvidenceIndex(report, self.requirements)
            for version, report in self.reports.items()
        }
        cases, labels = blind_cases(read_json(root / "drift-deck.json"), self.reports)
        self.scenarios = {
            case_id: (version, manifest, labels[case_id]["description"])
            for case_id, version, manifest in cases
        }

    @staticmethod
    def _row(receipt, stale=False):
        return ProofRow(
            requirement_id=receipt["requirement_id"], requirement=receipt["requirement"],
            observed_status=receipt["status"], simulated_status="UNKNOWN" if stale else receipt["status"],
            stale=stale, reason=receipt["reason"], observed_at=receipt["created_at"],
            receipt_sha256=receipt["receipt_sha256"], observation_count=len(receipt["observations"]),
            citations=[Source(**{k: s[k] for k in Source.model_fields}) for s in receipt["citations"]],
        )

    def matrix(self, version: Version, scenario: str | None = None):
        report = self.reports[version]
        stale = set()
        if scenario is not None:
            base, current, _ = self.scenarios[scenario]
            if base != version:
                raise ValueError("scenario belongs to another archive")
            stale, _ = self.indices[version].evaluate(current)
        return Matrix(candidate=report["context"]["candidate"],
                      archive_receipt_sha256=report["receipt_sha256"],
                      evidence_kind="historical_actual_local_execution",
                      live_verification=False, scenario_id=scenario, simulation=scenario is not None,
                      rows=[self._row(rec, rec["requirement_id"] in stale) for rec in report["receipts"]])

    def scenario_list(self):
        return [Scenario(id=k, base=base, description=description)
                for k, (base, _, description) in sorted(self.scenarios.items())]

    def receipt(self, version: Version, requirement_id: str):
        report = self.reports[version]
        raw = next((r for r in report["receipts"] if r["requirement_id"] == requirement_id), None)
        if raw is None:
            raise KeyError(requirement_id)
        observations = [
            Observation(**{k: event[k] for k in ("step", "method", "path", "status", "elapsed_ms", "receipt_sha256")},
                        raw_response_sha256=event.get("raw_response_sha256"),
                        received_body_sha256=(event["response"].get("raw_body_sha256")
                                              if event["method"] == "OBSERVE" else None),
                        received_hmac_valid=(event["response"].get("hmac_valid")
                                              if event["method"] == "OBSERVE" else None))
            for event in raw["observations"]
        ]
        return Receipt(candidate=report["context"]["candidate"], row=self._row(raw),
                       observations=observations, current_service_verified=False)
