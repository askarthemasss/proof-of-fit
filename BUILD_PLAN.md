# Proposed next stages (conditional on pilot evidence)

This is a **buyer-owned, version-specific integration proof application**. It is not an API test-generator novelty claim, another autonomous coding IDE, sales CRM, or generic agent framework. A release candidate must demonstrate independently measured reduction in work or improved decision quality against competent existing workflows.

## Phase 0: local preregistered feasibility
Freeze requirements before probing. Test real, checksum-pinned releases under isolated localhost fixtures. Source citations cite pinned documentation version or exact source tag, an observed verdict requires bounded direct observation and independent read-back. No external identities, cloud spend, or remote publication. Avoid arbitrary code execution. Include failed attempts and abstentions. Independent label reviewer and strong baseline both have the same goal and evidence. Objective counts and machine time are not human effort.

## Phase 1: retrieval and product UI
- Angular workspace, onboarding for owned test targets and explicit security constraints. FastAPI/Pydantic service, OIDC (local dev issuer and reviewed production auth), PostgreSQL/pgvector with row-level tenant isolation.
- Ingest OpenAPI, official docs and uploaded requirements; hash source/version and chunk by section. PostgreSQL FTS and local embeddings with RRF/reranking. Compare lexical-only/dense-only/hybrid with frozen golden set. Do not share cross-tenant memory/cache.
- Requirements matrix with evidence drawers containing source and sanitized receipt, status, version/config fingerprint. Incomplete/unknown remains visible, never converted by the LLM. Source changes invalidate review.
- At least 60 independently annotated held-out cases, Recall@5 ≥90%, MRR ≥0.80, citation accuracy ≥95%, ≥90% correct classification. Targets only. Test false-verification and access boundary independently.

## Phase 2: agent, MCP and durable jobs
- User intent decomposed with structured, schema-validated proposals; typed bounded planning loop, limited retries for schema repairs (not mutations). Agent receives read-only MCP tools for approved resources; separate owner-approved probes via fixed adapter/approved manifest, no arbitrary code or URL. Expose MCP server for search_evidence/get_report/get_receipt/propose_check.
- Approval binds exact candidate and configuration digest, plan revision, action parameters, scope, expiry and reviewer. Mutating operations use stable identity; no silent retries of unknown side effects. Reuse reviewed Auvrez capability if appropriate, without duplicating runtime.
- Queue leases, durable checkpoints, cancellation semantics, request tracking and short-term progress. Long-term memory contains owner-approved previous decisions scoped to tenant+candidates; never carry old approvals to changed version.
- Use a real local API adapter and actual protocol client/server. Tests include process-death after effect, replay, permission revocation and schema drift; unknown if outcome not verified.

## Phase 3: production-grade proof
- Local model option, configurable provider routing and fallback, explicit per-project cost/token/tool budgets, cache keys include tenant/source/model version. Stream state via SSE not partial success claims.
- OpenTelemetry trace retrieval, LLM calls and tool steps with latency, usage, failure types; redact PII/secrets. Dashboard measured p50/p95, quality/eval history, cost if known, human thumbs/review, unknown counts, coverage. Local API cost zero is not hardware cost zero.
- Prompt and model/dataset versions in each run. Judge outputs calibrated to human labels, secondary to deterministic tests. Regression gate CI; threat model injection, unauthorized tools/data, SSRF, cross-tenant isolation, response tampering.
- Strong baseline includes [Postman Agent Mode](https://learning.postman.com/docs/use/agent-mode/overview), [APITestGenie](https://arxiv.org/abs/2604.02039) ([replication](https://github.com/Andrepereira2001/ApiTestGenie)), manual executable tests, [Qase](https://www.qase.io/ai-software-testing/), and comparable human-reviewed requirement matrices. Compare held-out tasks assigned to participants independently, randomize order, record actual operator time including corrections and evidence review. Gate ≥25% median human effort reduction with non-inferior correctness, zero unsupported green verdicts under defined suite. Do not invent human timing. Human contact only after approval.

## Phase 4: delivery and portfolio
- README architecture, developer quickstart, Docker Compose, test/evaluation scripts and raw benchmark artifacts, independent code review. Secure public synthetic demo only after explicit approval. Cloud Run API and authenticated task/job worker only when cost and deployment approved; no reliance on a long-lived private computer or in-process worker surviving shutdown.
- If baseline matches at equal effort, remain portfolio evidence or narrow to version-drift replay/decision evidence; do not sell broad uniqueness.
