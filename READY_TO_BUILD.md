# Proof-of-Fit — decision and implementation specification

## Decision

**GO for a focused flagship portfolio MVP. NO-GO for claims of commercial superiority or a novel testing engine.** Phase 0 verified 24 version-specific Gitea requirements, 18 verified, 2 failed, 4 unknown, exact agreement with the independently predeclared expectations and the strong direct-check worksheet. Both actual released binaries ran locally with isolated fixtures. The R05 evaluator's original wrong expectation of HTTP 200 for PATCH was corrected to the officially documented 201 and replayed offline, with original evidence retained.

Phase 0B tested version, config, approval, requirement and source drift using the genuine retained receipts and synthetic changed manifests. 16 frozen scenarios × 12 requirements: 192 decisions per workflow, 81 stale expected labels, 100% agreement, and zero falsely retained verified states. Each method was given identical prior records and facts; inputs were shuffled and excluded the gold labels. One author designed and implemented this follow-up (not an independent participant/model trial). All 27 tests passed.

| Workflow | Exact cases | Correct rows | Atomic comparisons per whole deck | False retained VERIFIED |
|---|---:|---:|---:|---:|
| Full executable worksheet, early-exit formulas | 16/16 | 192/192 | 1,122 | 0 |
| Same worksheet with dependency cache | 16/16 | 192/192 | 336 | 0 |
| Proof-of-Fit index | 16/16 | 192/192 | 336 | 0 |

70.1% fewer atomic comparisons than full recalculation; **0% advantage over equally optimized baseline**. Two independent invocations × 1,000 timed calls per scenario/workflow (96,000 timing calls total). Sum of per-scenario median machine comparison times: full 162.6/153.5 µs; cached 66.4/67.8 µs; Proof-of-Fit 58.2/57.8 µs. Cache/index construction and preexisting report verification separately recorded; these tiny in-process timings omit source fetch, network, operators, full review, application/database/UI work. Actual report validation took 4.5–6.4 ms per previous report. Cached/indexed worksheet and product both adjust affected rows; an ordinary competent implementation can match the algorithm. Neither human/operator labor savings nor product adoption has been proven.

Explicit limitations: no new provider actions in 0B, no currently active account, no paid model call, no external LLM, no human test, no Forgejo run, no production authorization. The current manifest must be supplied/observed from a trusted boundary; untrusted input can lie about digests. Evidence hashes detect corruption, not authentic authorship. An apparently unchanged fingerprint is not a guarantee the live service still behaves the same; impose evidence expiry and revalidate before consequential decisions. The stale label is separate from historical outcome, not a new product test result.

Raw experiment: drift-deck.json, DRIFT_PREREGISTRATION.md (frozen commits), evidence/drift-comparison.json, evidence/drift-comparison-repeat.json. Re-run offline: python3 -B -m proof_of_fit.drift --out /tmp/proof-of-fit-drift.json. Full tests: python3 -B -m unittest discover -s tests -v.

## Product promise and buyer story

For engineers/FDEs evaluating integrations, deliver a decision-ready requirement matrix supported by precise official citations and reproducible sandbox evidence. A buyer evaluating self-hosted issue trackers asks "Can restricted users read only their own accessible records, are issues delivered with signed webhooks, and can we avoid duplicate issue creation?" Instead of an answer fabricated from docs, it returns each requirement as VERIFIED / FAILED / DOC_ONLY / UNKNOWN / CONTRADICTORY, with observation, provenance, approval and current target identity. A release/version/config change makes stale evidence visibly historical and proposes bounded re-verification. Buyers export the report without depending on a vendor's sales portal. An agent can consume the same data via MCP.

Competitors already have valuable overlap: [Postman Agent Mode](https://learning.postman.com/docs/use/agent-mode/overview), [Qase AI](https://www.qase.io/ai-software-testing/), [APITestGenie research](https://arxiv.org/abs/2604.02039), [Jama requirements traceability](https://www.jamasoftware.com/solutions/requirements-traceability/), [Quivly onboarding](https://www.quivly.ai/blog/technical-onboarding-integrations-data-environments-sign-off). Differentiate the complete buyer-owned experience (requirement intent -> pinned evidence -> safe proof -> freshness -> handoff), not individual primitives. The pilot proves the workflow is usable with real evidence, not market demand. Future adoption gate: independently assign the same hidden task packs to at least 5 consenting engineers, counterbalance workflows including competent existing tools, measure elapsed human labor and interventions including review/corrections, target ≥25% median reduction at non-inferior accuracy and no unsupported verified labels. If not achieved, present as portfolio project and narrow or stop commercialization.

## MVP story, boundaries and UX

One target type: self-hosted Gitea versions; no automatic support for any arbitrary vendor. New integrations require reviewed adapter, manifest and positive/negative controls. No unrestricted web browsing, generated arbitrary shell commands, real-user credentials, automated writes to business systems, payment, public OpenAPI import executing arbitrary hosts, broad security vulnerability scanner or generic chat product. Start with seeded disposable demo data; approval for any non-disposable execution is a separate explicit decision. Four screens:
1. Project/target setup, role permissions, official versioned documents and user requirements.
2. Requirement matrix with source version, confidence/unknown reason, last observed, expiry, stale flag, compare candidates.
3. Agent run timeline, plan and exact approval diff; accepted/declined/expired/cancelled/interrupted, retries limited to safe reads/schema repair. Detail panel shows source excerpts and sanitized receipt plus separate control and effect.
4. Quality and cost dashboard with data provenance and a single exportable JSON/Markdown report. Public demo only synthetic, no secrets or private tenants.

## Architecture (local-first)

Angular SPA -> FastAPI/Pydantic API (Python) -> PostgreSQL with pgvector + FTS, object storage abstraction (local mounted path in dev), separate worker using PostgreSQL leased jobs. Auth via standard OIDC/JWT issuer/audience checks; local dev issuer may be Keycloak container, not fabricated production credentials. Enforce roles owner/reviewer/viewer and tenant/target ownership on every route/tool/job. PostgreSQL RLS for tables, isolated worker credentials and explicit tenant transaction context. Avoid extra Redis service by using Postgres durable queue with row locking, leases, idempotent job identifiers and retry policy. SSE events carry run state, never success before verified evidence. MCP client uses local approved fixture server or registered authenticated servers with restricted origin; server exposes read-only evidence/proposal/query. Destructive actions never available through public MCP. Probe SDK uses reviewed JSON schema and explicit method/path/body allowlists; optionally use Auvrez as trusted effects adapter later, not replicate its generic tool-contract engine.

Use locally hosted open-weight embedding and reranking models chosen after license/resource verification; lexical FTS and vector ranking via reciprocal rank fusion (RRF), then cross-encoder reranker. In CI use deterministic embedding/model adapters; real local model work is explicitly opt-in and recorded by model hash. Model routing configurable, low-cost route for extraction, optional stronger route only after permission; local-only architecture and no forced provider subscriptions. Remote provider BYOK opt-in with project budget and approved usage. Keep old official snapshots hashed; do not redistribute protected documents beyond permissible snippets/source links. Untrusted docs/tools are data, never system instructions. Approval TTL and independent readback, safe unknown or failed if necessary.

## Data model and APIs

Tables (all tenant-scoped except explicit public fixture registry): organizations, memberships, projects, targets (version, binary/config/source fingerprints, allowed hosts, expiry), document_versions (URI/source/trust/sha256), chunks (section/offset/text/vector), requirements (revision/hash/owner), check_manifests (reviewed typed operations/hash), runs (state, model/prompt release, limits), jobs (lease, attempts, retry policy), plan_steps, approvals (exact scope/digest/expiry/reviewer), observations (request and response redacted, target identity, artifact hash), receipts (requirement revision, citations, evidence state, observations, assertion version), run_events, usage_events, golden_cases, eval_runs, review_feedback, memory_records (scope and approval). Append-only history, a separately computed current status/expiry (not destructive rewriting), provenance links to observations/chunks, migration version tracking.

Proposed REST endpoints (all authorization-scoped except health):
- GET /healthz, GET /api/meta (no secret)
- POST /api/projects; GET /api/projects/{id}; POST /api/projects/{id}/targets
- POST /api/targets/{id}/documents (enqueue ingest); GET /api/targets/{id}/documents
- POST /api/projects/{id}/requirements; PATCH /api/requirements/{id} (new revision)
- POST /api/targets/{id}/plans (bounded structured proposal); POST /api/plans/{id}/approve (reviewer role, exact digest); POST /api/plans/{id}/reject
- POST /api/plans/{id}/runs (requires valid exact approval for probes); GET /api/runs/{id}; GET /api/runs/{id}/events (SSE); POST /api/runs/{id}/cancel
- GET /api/targets/{id}/matrix; GET /api/receipts/{id}; GET /api/targets/{id}/report (sanitized export)
- GET /api/projects/{id}/metrics; POST /api/receipts/{id}/feedback; POST /api/projects/{id}/eval-runs (authorized).
MCP tools: search_evidence(query,target), get_requirement(id), get_receipt(id), get_report(target), propose_check(requirement_id), get_run_status(id). No direct execute exposed in MVP; approval and execution governed by separate policy boundary.

Run states: queued -> planning -> waiting_approval -> approved -> executing -> verifying -> completed | incomplete | failed | canceled. Cancel doesn't imply undo; if external effect ambiguous, do not blindly retry, mark uncertain and reconcile. Structured extraction/plans use Pydantic strict models plus bounded 1 repair retry; check outcomes deterministic. Budget gate before each model/tool call; rate limiting per tenant and user, deadlines and tool cap. Prompt/version/fallback entries logged; redact secrets/PII by allowlisted fields, don't log/raw embed credentials, protect exports from injection, guard HTML rendering, validate DNS/host redirects/SSRF including loopback exceptions bound to disposable demo adapter. Authenticated tamper protection must use server-owned trust/secret boundaries and signed receipt export if added; Phase 0 digests alone do not authenticate.

## Staged execution plan, small PRs/commits

Estimates are planning only (roughly 4–6 weeks part-time depending on access, model runtime, review and actual evaluation). Each logical piece its own short commit/PR where practical; incremental push only after repo/publish permission. Require exact-head review and all findings acknowledged/fixed, then final CI green. Record architecture decisions, actual commands and screenshots in README; never equate green tests with live deploy.

**P1 — Product shell and data boundary** (week 1)
- scaffold Angular/FastAPI monorepo; Compose Postgres+pgvector + fixture target; pinned hashes/lockfiles/licenses, env.example placeholders only, migration/test scripts, open-source license after permission.
- auth membership and project CRUD, RLS, explicit fixture ownership; cross-tenant and unauthorized worker tests. Add health/meta, typed API contract and basic matrix UI. CI format/lint/typecheck/unit/build/migrations with independent test data.
- wrap validated Phase 0 evidence adapter, immutable report import and drift reconciliation with historical/stale presentation. Reuse actual artifacts as versioned demo fixtures without binaries/credentials.
- Acceptance: two distinct tenants, no data leakage; 24 actual retained verdicts and 192 replay outcomes reproduce; invalid digest/cross-scope/import malicious input fail closed, no unauthorized write. Local smoke from UI to database and back.

**P2 — Retrieval and evidence mapping** (week 2)
- versioned acquisition of official API docs/OpenAPI and uploaded requirements; safe parsing and source metadata, chunk by section, hashes, pgvector + FTS, dedup and provenance. Add citations drawer, evidence retrieval MCP interface. Benchmark lexical vs dense vs fused+rerank on 60+ independently adjudicated held-out labeled retrieval queries; separate development examples. Source mismatch stale, current-version no silent default, unknown/contradiction abstain.
- Acceptance: Recall@5 ≥0.90, MRR ≥0.80, adjudicated citations ≥95%; report per strata and corpus/version, citation links resolvable locally/official snapshot. No LLM judge used as sole gold. Inject hostile docs and cross-tenant query tests.

**P3 — Agent plans, approval & MCP** (week 3)
- local model adapter + fallback/scripted CI; strict Pydantic plans, parse/retry once, multi-step read/propose/approval/execute/verify tool loop. Actual MCP SDK client and server with JSON schema, exact local adapter capabilities, no arbitrary commands. Store short-term state in run; long-term reviewed scoped decisions vectorized separately, not authoritative or approvals.
- durable worker leases and retry of safe reads, stable operation identity, reconcile uncertain write. LLM never directly sets VERIFIED. Test 20+ faulty/replayed/missing/timeout/hostile tool cases with real fixture integration where practical.
- Acceptance: approved real new local probe against known target; successful independent read-back and signed fixture webhook; approval mismatch/expired/review change/denial block; process death and cancellation don't imply success/undo; zero unsupported VERIFIED across preregistered adverse tests.

**P4 — Evaluation, security, observability & controls** (week 4)
- golden eval corpus: at least 60 retrieval queries + 30 real/synthetic structured requirement/agent scenarios + adversarial cases. Published frozen train/dev/held-out split; versioned prompts/model hashes and tool plan schema. Deterministic and human labels preferred; independently calibrated optional LLM-as-judge and judge/human agreement tracked separately. CI regression gates, no paid inference on PR events.
- OTel tracing, job/LLM/tool spans, token/cost if known, latency/error and cache/fallback counters. Dashboard p50/p95 retrieval+answer latency and actual end-to-end run latency, retrieval metrics, cost/request, quality and thumb feedback, missing cost unknown rather than zero. Rate limit / timeout, streaming progress, model routing/cache TTL tenant+target+source+prompt+model version. Test prompt injection, SSRF, untrusted docs, PII, secret logging, output escaping, tenant isolation/replay.
- Acceptance targets (not current results): ≥90% exact held-out verdict classification, ≥95% citation support, 0 false unsupported VERIFIED, 100% approved mutations within scope, 100% traces tied to runs, no leaked secrets/tenant data in adversarial suite; p95 local retrieval under 2 s on disclosed hardware/corpus and warm/cold separated; model latency measured not promised.

**P5 — Delivery/portfolio** (weeks 5–6)
- Compose one-command local setup, complete README with architecture and actual metrics, OpenAPI/Bruno collection, MCP quickstart, deterministic demo video and incident walkthrough, raw benchmark artifacts and threat model.
- verified local demo + independently replayed CI, all findings fixed; small docs/runbook/troubleshooting, reproducible sample data seed. Public synthetic read-only demo only after approval. Docker/Cloud Run container and job setup documented; deploy only when cost/budget/authorization established. DB/auth/storage and durable queue external to Cloud Run runtime; Cloud Run request service and explicitly triggered worker jobs/tasks, not in-process infinite worker. Cloud resource use/free tiers not promised; cost cap/monitoring and teardown plan reviewed before any deployment.
- Final portfolio acceptance: full user journey as screen recording + exact-head results + reproducible benchmark + architecture diagram + API/MCP consumer examples. Label local/CI/live deployment and model actual vs fixture status separately. Independent human adoption comparison before any commercial claim.

## Engineering proof checklist

RAG ingestion/chunks/embeddings/hybrid/rerank/citations = P2; agent planning/tool loop/HITL/structured retry = P3; actual MCP = P2/P3; short/long memory = P3; golden/LLM judge/Recall@K/MRR/regression = P2/P4; traces/token/cost/latency/error = P4; injection/PII/schema guardrails = P1–P4; routing/cache/SSE/model/prompt/fallback/rate limits = P3/P4; auth/multitenancy/background jobs = P1/P3; CI/CD containers/Cloud Run docs and optional authorized deploy = P1/P5; quality/cost/p95/feedback dashboard = P4. All stages must supply actual evidence, not check a box because a library was installed.

A scoped local P1 preparation slice now exists (FastAPI, typed read-only archived-evidence API, transitional HTML/CSS/JS viewer and simulated drift replay). See README for verified results. No production authentication, multitenancy, database, live probes, RAG, LLM, MCP, or deployment has been implemented in this slice. Remaining P1 is the next approved build milestone; later phases remain gated.
