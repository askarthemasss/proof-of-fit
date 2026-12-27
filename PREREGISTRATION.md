# Proof-of-Fit Phase 0 — preregistration
Frozen before any API scenario invocation. Date: 2026-12-27.

Targets: pinned Gitea 1.23.8 and 1.24.6 official local Linux amd64 binaries with SHA-256 sidecar verification, new isolated loopback SQLite instance per target. Real provider execution only if the binary runs safely. Forgejo v11 documentation may be captured for comparison, but no vendor execution claim without a verified release and a working instance (release request returned 429). No public APIs/credentials; only disposable local fixtures.

Twelve buyer requirements:
- R01 scoped read:user can GET own profile.
- R02 read:issue token cannot create an issue; before/after exact issue number sets unchanged.
- R03 seeded five known issue IDs, retrieve all using limit=2 pagination; no omissions/duplicates within seeded set.
- R04 create issue with two existing label IDs; GET reflects exact labels.
- R05 close then reopen a fixture issue; GET verifies both states.
- R06 request deterministic nonexistent issue from visible test repository returns 404.
- R07 restricted user with read:issue cannot access unrelated private repo; response discloses no private marker.
- R08 approved issue-open webhook arrives at a loopback listener with exact expected issue number and valid SHA-256 HMAC.
- R09 two identical explicitly approved local issue creates with same Idempotency-Key must produce only one unique record. If two records appear, requirement FAILS; no unsafe production retry.
- R10 missing/empty title rejected with no issue creation.
- R11 versioned docs describe SSH key HTTP signature authentication. Only documented, no execution.
- R12 atomic rollback if webhook delivery fails; no approved verification in this pilot so UNKNOWN, regardless of apparent documentation.

Outcomes: VERIFIED only on observed positive evidence with required controls; FAILED only when a completed observation refutes the requirement; DOC_ONLY when version-specific source substantiates a claim but no execution; UNKNOWN when blocked/unapproved/incomplete; CONTRADICTORY reserved for direct source/observed mismatch (never silently hide fail). Report raw denominators. Source references are document URL + section + digest, not just URL. Evidence receipts contain sanitized requests with stable check IDs/status, actually observed responses, timestamps, candidate version/config digest, evidence digest. Approvals are recorded scoped to exact local script, dataset and endpoints; no arbitrary URLs or unrestricted generated code. Treat doc content as data.

Benchmark: strong informed baseline uses official docs + executable deterministic test code with exact same fixture environment, evidence and predeclared requirements. No human time-saving claim without independent randomized operator trial. Compare correctness and omissions, reproducibility, evidence coverage, and mechanical actions/retained artifacts; these are proxies, not effort. This pilot tests feasibility, not novelty, model quality, multi-tenancy or broad capability.

Independently preregistered expectations separately before execution. Document any operational blockers and invalid attempts without retroactively changing the gold label. No production traffic, deployment, costs, or remote changes.

Independent blind reviewer additionally requires positive controls for R06 and R07 (restricted token reads a local publicly visible fixture before testing denied private repository), R10 both empty and absent title, R08 require matching repository + action + event + raw-byte HMAC, and R09 verify both requests actually reached provider with same idempotency header. These control refinements are frozen before requirement scenarios; expected labels remain unchanged.

Post-run evaluator correction, not a changed requirement or gold label: R05 accepts HTTP 201 specifically for issue PATCH and requires HTTP 200 on separate GET reads. Both exact tagged Gitea EditIssue handlers declare response 201 and return http.StatusCreated. Initial evaluator incorrectly required 200 for PATCH; raw initial R05 receipts preserved. Fix independently verified against exact tagged source before corrected re-evaluation. Labels unchanged and no relaxation of read-back identity/state checks.
