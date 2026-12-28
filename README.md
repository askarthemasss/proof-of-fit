# Proof-of-Fit

**Version-aware technical acceptance evidence for integration engineers and AI agents.**

![Stack](https://img.shields.io/badge/Angular-22.3.4-DD0031)
![API](https://img.shields.io/badge/FastAPI-0.141.1-009688)
![Database](https://img.shields.io/badge/PostgreSQL-Tested%2016.2-4169E1)
![License](https://img.shields.io/badge/License-MIT-green)

> The current MVP validates, replays and saves archived evidence from actual isolated API experiments, and indexes versioned tenant text for cited lexical or optional local semantic/hybrid retrieval, and offers a bounded scripted MCP evidence-note plan with explicit approval, measured member-scoped execution metrics and durable local embedding jobs. It is **local only**: no public service, external provider calls, generated answers or commercial superiority claim. Historical verified results never imply current service verification.

## Architecture at a glance

```mermaid
flowchart LR
  U[Operator] --> UI[Angular 22 workspace]
  U --> V[Read-only archive explorer]
  UI -->|Same-origin bearer API| F[FastAPI + Pydantic]
  V --> F
  F --> C[Verified receipt catalog]
  C --> D[Sealed Gitea fixture reports]
  C --> R[Deterministic drift replay]
  F -->|Hash credential + scoped transaction| A[PostgreSQL auth lookup]
  A -->|Tenant and member| S[Assessment store]
  S --> P[(PostgreSQL forced row-level security)]
  F -->|Bounded plain text| I[Deterministic source chunking]
  I --> P
  F -->|Tenant + version lexical search| L[PostgreSQL tsvector + GIN]
  L --> P
  F -->|Opt-in local model| E[ONNX MiniLM embeddings]
  E --> P
  F -->|Bounded same-version candidates| H[Cosine + reciprocal rank fusion]
  P --> H
  H --> X[Local cross encoder rerank]
  X --> F
  F --> GRA[Guarded scripted planner]
  GRA -->|Official MCP memory transport| MCP[Scoped search / approved note tool]
  MCP --> P
  UI -->|Explicit member consent| MEM[Private vector memory]
  MEM -->|Summary-only local model| E
  MEM -->|Member + tenant RLS| P
  MEM -->|Manual search / forget| UI
  F -->|Scoped enqueue and status| J[Embedding job and attempt queue]
  J --> P
  W[Explicit local member worker] -->|Fenced claim| J
  W --> E
  F -->|Atomic admission| Q[Member request budget]
  Q --> P
  F -->|Bounded metadata only| T[Member traces / p95]
  E --> T
  X --> T
  T --> P
  O[Local operator CLI] -->|Admin connection only| A
  G[Offline approved fixture runner] --> D
  style P fill:#305580,color:#fff
  style C fill:#234f46,color:#fff
```

### P1 initial local workspace preview

![Authenticated Angular workspace showing disposable tenant A and simulated historical Gitea evidence, not a live provider](evidence/app-qa/workspace-desktop.png)

See [local verification record](evidence/app-qa/workspace-verification.json) for 42 passing automated tests, exact archive/replay validation, actual Chromium responsive tenant isolation and independent QA. The screenshot contains only disposable fixture data.

### Current technology stack

| Layer | Implemented technology and role |
| --- | --- |
| Web UI | Angular 22.3.4, strict TypeScript, responsive CSS and signals; legacy read-only archive explorer remains available |
| API | FastAPI 0.141.1, Pydantic 2.13.4, Uvicorn 0.52.1; structured historical matrix and scoped assessment endpoints |
| Persistence | PostgreSQL SQL migrations, psycopg 3.3.11, JSONB snapshots, forced RLS, tenant document/chunk/embedding and member-private memory/feedback tables |
| Retrieval | Local plain-text ingestion, exact deterministic chunk offsets/hashes, PostgreSQL simple full-text lexical matching (GIN), version and tenant scoped chunk citations; opt-in real ONNX MiniLM 384-d exact cosine, RRF and local cross-encoder reranking |
| Guarded agent | Pinned MCP Python SDK 1.29.0, fixed scripted plan, validated structured tool receipts, member/tenant-scoped durable runs and digest-bound local note approval |
| Long-term memory | Explicit member-authored summary, pinned local 384-d embedding, versioned source citation, scoped cosine search, active-row forget; no automatic agent recall |
| Background indexing | Member-scoped durable PostgreSQL jobs, expiring leases, fenced claim/atomic completion, bounded attempt history, local CLI worker and Angular status |
| Tenant access | SHA-256 digests of high-entropy 8-hour bearer credentials; operator provisioning/revocation; request-scoped tenant/member identity; browser-memory-only credential |
| Evidence | Python deterministic sealed receipt validation, version-scoped citations, preregistered replay manifests; locally executed pinned Gitea 1.23.8/1.24.6 |
| Validation | Python unittest, FastAPI TestClient, real disposable PostgreSQL integration tests, Angular production build, Chromium end-to-end |
| CI | Read-only permissions, pinned Actions, bounded PR and main workflows; no deployment |
| Observability and admission | Member-scoped append-only PostgreSQL trace events; measured latency and explicit usage coverage; atomic member rate limits; opt-in bounded structured-output library |
| Optional offline evaluation | Actual Qwen2.5 1.5B GGUF via local llama.cpp, frozen synthetic claims, strict structured outputs, independent citation checks and measured advisory quality gate; model failed, no web activation |
| Planned (not implemented) | Generated grounded answers, scalable ANN index, broader held-out evals and authoritative LLM-as-a-judge, production provider/model adapters, LLM-driven planning and policy-approved agent memory integration, hosted worker scheduler, OpenTelemetry, production auth and deployment |

### Local workspace request flow

```mermaid
sequenceDiagram
    actor Operator
    participant UI as Angular UI
    participant API as FastAPI
    participant DB as PostgreSQL
    Operator->>UI: Enter short-lived credential
    UI->>API: GET /api/workspace/me (Bearer)
    API->>DB: Hash token and check expiry/revocation
    DB-->>API: Tenant and member identity
    API-->>UI: Authorized profile
    Operator->>UI: Select version/replay and save
    UI->>API: POST /api/workspace/assessments
    API->>API: Validate archive and compute historical matrix
    API->>DB: Transaction-local tenant scope + RLS INSERT
    DB-->>API: Persisted assessment
    API-->>UI: 201 historical evidence snapshot
    Note over UI,DB: Other tenants cannot retrieve known assessment IDs
```

## Run the authenticated workspace locally

1. Install Python 3.12+, Node 24, and a supported, maintained local PostgreSQL release. Use a **dedicated test cluster/database**, not an existing production database.
2. Build Angular and install server dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-workspace.txt
(cd frontend && npm ci --no-fund --no-audit && npm run build)
```

3. As the dedicated database migration owner, apply each numbered SQL file under `migrations/` in order exactly once using `psql -v ON_ERROR_STOP=1 -1 -f migrations/<numbered-file>.sql`. Apply only not-yet-applied migrations to the dedicated local workspace. The app refuses startup with missing forced RLS on retrieval, agent, observability/admission or queue, consented-memory and private assessment-feedback tables. The new cluster-level NOLOGIN role `proof_fit_app` intentionally fails if it already exists. Use an owner-only admin connection to a fresh dedicated cluster; this migration is not a reset script.
4. Create a separate runtime login with a strong password (use `\password` interactively, not plaintext SQL history), then grant restricted access:

```sql
CREATE ROLE proof_fit_login LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
GRANT proof_fit_app TO proof_fit_login;
```

5. Set `PROOF_FIT_ADMIN_DATABASE_URL` securely in the operator-only shell. Create a disposable workspace and short-lived credential:

```sh
python -m app.workspace_admin provision --tenant "Local sandbox" --name "Reviewer"
```

The CLI prints the credential once in your private terminal. Do not paste it into chat, URL, repository, screenshots or logs. The eight-hour credential can be revoked with the CLI `revoke --tenant-id UUID --member-id UUID`; this rejects subsequent requests. An already authorized in-flight transaction may finish. There is no public registration or refresh endpoint.
6. In a **different** app shell, set `PROOF_FIT_DATABASE_URL` to the restricted login connection string via your local secret manager. Do not set the admin DSN in the app process. Start `python -B -m app.main`, bound to IPv4 loopback. Open `http://127.0.0.1:8765/workspace`. Existing archive viewer remains at `/`. Use the issued token to open the tenant workspace, save a snapshot and inspect it after re-login.

This is local only. Never expose it by a tunnel, public bind address or reverse proxy. The service refuses owner/superuser/bypass-RLS credentials and validates required table RLS. SQL is parameterized; tenant/member IDs derive from authenticated credential, not request input. DB RLS also fences unscoped and cross-tenant records. A process with arbitrary SQL access to the runtime connection can set transaction scope; this is not a malicious-database-client security boundary. Per-member assessment/corpus/agent admission and execution metrics are implemented locally; no SSO, global/unauthenticated rate limit, TLS termination, centralized identity management, audit retention policy, or production session protocol yet.

### API surface

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | /healthz | None | Local archive and workspace mode (not provider health) |
| GET | /api/scenarios | None | Public disposable archived-fixture replay scenarios |
| GET | /api/fixtures/{version}/matrix | None | Public historical evidence matrix |
| GET | /api/fixtures/{version}/receipts/{requirement_id} | None | Public historical receipt |
| GET | /api/workspace/me | Bearer | Current scoped tenant/member |
| GET | /api/workspace/assessments | Bearer | Latest 100 tenant-owned assessments |
| POST | /api/workspace/assessments | Bearer | Save a server-computed historical snapshot; JSON ≤4 KiB, no-echo errors, 20/member/minute |
| GET | /api/workspace/assessments/{uuid} | Bearer | Tenant-scoped historical assessment; absent/other-tenant returns 404 |
| POST | /api/workspace/documents | Bearer | Ingest one manually supplied versioned plain-text source |
| GET | /api/workspace/documents | Bearer | Recent 100 tenant source metadata records |
| GET | /api/workspace/documents/{uuid} | Bearer | Tenant source metadata; absent/other-tenant returns 404 |
| GET / POST | /api/workspace/assessments/{id}/feedback | Bearer | Member-private latest usefulness rating and bounded recent counts; POST rating helpful/not_helpful/null |
| POST | /api/workspace/search | Bearer | Version-filtered cited chunks; mode lexical (default), semantic or hybrid |
| GET | /api/workspace/retrieval-capabilities | Bearer | Enabled retrieval modes |
| GET | /api/workspace/memory | Bearer | List up to 100 member-private memory summaries, with citation metadata |
| POST | /api/workspace/memory | Bearer | Explicitly consent to saving one member-authored summary and local vector |
| GET | /api/workspace/memory/{uuid} | Bearer | Retrieve own memory; absent/other member returns 404 |
| POST | /api/workspace/memory/search | Bearer | Version-scoped, member-private local vector retrieval |
| DELETE | /api/workspace/memory/{uuid} | Bearer | Explicit owner forget; deletes active memory row and vector |
| POST | /api/workspace/documents/{document_id}/embed | Bearer | Idempotently embed existing tenant source when enabled |
| POST | /api/workspace/agent-runs | Bearer | Idempotent scripted MCP read plan; no note is saved |
| GET | /api/workspace/agent-runs | Bearer | Last 30 member-owned durable runs |
| GET | /api/workspace/agent-runs/{uuid} | Bearer | Member-scoped trace and proposed effect |
| POST | /api/workspace/agent-runs/{uuid}/approve | Bearer | Explicit digest-bound local note commit |
| POST | /api/workspace/embedding-jobs | Bearer | Enqueue existing tenant document with client job UUID |
| GET | /api/workspace/embedding-jobs | Bearer | Last 100 member-owned jobs |
| GET | /api/workspace/embedding-jobs/{uuid} | Bearer | Durable scoped job and attempts |
| POST | /api/workspace/embedding-jobs/{uuid}/cancel | Bearer | Cancel only a queued job |
| GET | /api/workspace/metrics | Bearer | Member-only measured operation and local model batch counts, p95, error and usage coverage |

POST accepts `{"label":"Integration review","version":"1.23.8","scenario_id":null}`. Extra fields are rejected; the caller cannot supply its own tenant identity or forge a live result. Missing/expired/revoked credentials return 401 on syntactically valid requests; invalid request bodies may return 422 before credential processing. Missing workspace DB returns 503. Browser network/transport failure during save is intentionally uncertain: refresh saved records before retrying, not automatic mutation retries.

## P7: durable local embedding queue

An explicitly queued document can be embedded later, including one originally ingested while local models were disabled. Existing synchronous ingestion and manual embedding endpoints are unchanged. The Angular **Embedding queue** section records the selected indexed source, shows persisted status/attempt history and supports queued cancellation. It never starts a worker automatically. The API accepts only a client-generated `job_id` UUID and a tenant-visible `document_id` UUID, with a pinned server-side model ID. A repeated identical job UUID returns the same durable status; reuse for another document is rejected. The member can enqueue only 20 pending jobs, list the last 100, and inspect known IDs. Job/attempt rows are member- and tenant-scoped via RLS, while corpus evidence remains tenant-shared.

Use a **separate private local worker shell** with the restricted `PROOF_FIT_DATABASE_URL`, `PROOF_FIT_MODEL_DIR` (verified installed model files), and short-lived `PROOF_FIT_WORKER_TOKEN` for the member who enqueued the jobs, supplied by your local secret manager. Never print or commit credentials. No admin DSN is used.

```sh
python -B -m app.embedding_worker --max-jobs 5
```

The worker claims at most 1–20 attempts per invocation and exits when no eligible job remains or when the shared synchronous embedding budget (4 per member per minute) is exhausted. Queue enqueue and cancel each have separate 30/minute member limits. A rate-limited claim rolls back and does not consume an attempt. P5 records metadata-only HTTP admission and actual worker/model batch traces; no token estimates, source text or provider charge claims. Model startup is opt-in; no external model requests. The hosted configuration does not start this worker or provide automatic processing. Hosted use or configured remote database work requires separately authorized rollout; no hosted worker has been verified. Lease claims commit before execution. Reclaims close expired attempts, and the maximum three claims includes crash recovery. Before embedding, the worker checks its exact unexpired lease and locks the job row. The embedding effects (existing immutable document/model/ordinal uniqueness) and terminal successful job/attempt records commit together. A process exit during execution rolls back both. A lost response is not a reason to create another job. Refresh the status or retry the same client UUID. Separate jobs may repeat CPU work but cannot duplicate stored embeddings. Running jobs are not cancellable, and an expired lease is reconciled only when a worker next claims; there is no automatic scheduler, global cross-member worker, external write or production queue claim.

```mermaid
sequenceDiagram
    actor Member
    participant API as Workspace API
    participant DB as PostgreSQL
    participant Worker as Scoped local CLI
    Member->>API: Enqueue existing document UUID and job UUID
    API->>DB: Authenticate and persist member-owned job
    DB-->>API: Queued record
    Worker->>DB: Scoped claim with lease and attempt
    Worker->>DB: Validate lease and lock job
    Worker->>Worker: Run pinned local ONNX encoder
    Worker->>DB: Commit embeddings and success atomically
    Member->>API: Refresh status and attempt history
    API-->>Member: Persisted outcome
```

Actual tests use disposable PostgreSQL and a separate worker subprocess; deterministic failure fixtures cover concurrent claims, fencing, lost lease, terminal retry count, abrupt worker process exit and rollback after embedding insertion. The opt-in local-model suite runs the actual CLI and validates subsequent semantic retrieval. Chromium exercises enqueue response-loss readback, cancellation, signed-in/out and cross-tenant denied status. Fixture failure injection is not a real-world SLA or benchmark.

## P3: actual local semantic and hybrid retrieval

Lexical remains the default and does not require model downloads. Optional semantic mode uses real Apache-2.0 model weights, explicitly downloaded once and verified against the pinned SHA-256 manifest. This feature is tested on an x86-64 CPU with AVX2, not Apple Silicon or GPU. The app does not fetch model files or invoke external model providers at runtime.

```sh
pip install -r requirements-semantic.txt
python -B scripts/fetch_semantic_models.py .models
export PROOF_FIT_MODEL_DIR="$PWD/.models"
python -B -m app.main
```

The model cards are [all-MiniLM-L6-v2 (exact revision)](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) and [ms-marco-MiniLM-L6-v2 (exact revision)](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/tree/233902d25c440f23af6f7d6e94d2946bac0bee0a). ONNX Runtime 1.23.2 and Tokenizers 0.22.2 run on CPU; model files total about 46 MB plus tokenizers and are excluded from Git. The first encoder uses normalized mean pooled token embeddings (384 dimensions, tokenized inputs truncated at 256 tokens); the optional cross-encoder reranker scores query/passage pairs truncated at 512 tokens. Source citation text remains complete and is never interpreted as instructions. Forced row-level security and composite tenant/chunk keys isolate vector storage. Search uses bounded exact cosine over at most 512 chunks of the selected tenant/version, a fixed 0.24 cosine heuristic, and stable reciprocal-rank fusion (RRF k=60) with the lexical rank from the same database snapshot. Hybrid reranks at most 20 fused candidates. Scores are not calibrated confidence or answer probabilities. No vector extension required; large ANN indexes, retention and quotas remain future work.

New documents are embedded atomically at ingestion when models are enabled; choose **Load version documents** to enumerate all documents in the selected version up to the 512-document bound (including older ones beyond the recent list), then **Embed existing source** for previously stored documents. Missing embeddings or oversized version corpora return HTTP 409 rather than pretending a partial result is complete. With no models, semantic/hybrid requests return 503, not fabricated lexical results. The UI shows available retrieval modes and actual model provenance on results. Search returns source chunk, offsets and SHA-256 citation fingerprints, not generated answers; instruction-like source text remains inert.

### Measured, preregistered synthetic retrieval comparison

[Frozen deck](fixtures/semantic-gold.json), [model manifest](fixtures/semantic-models.json), [raw actual API run](evidence/retrieval/semantic-gold-run.json). Ten synthetic engineering documents, 15 queries (exact tokens, paraphrase and multi-relevance), plus two no-answer controls. Real disposable PostgreSQL and real local ONNX inference:

| Mode | Recall@3 | MRR@3 | No-answer controls with zero hits |
| --- | ---: | ---: | ---: |
| Lexical | 0.333 | 0.333 | 2/2 |
| Semantic | 1.000 | 1.000 | 2/2 |
| Hybrid + actual reranker | 1.000 | 0.889 | 2/2 |

The reranker did **not** improve MRR over semantic-only on this deck; no universal quality, real-world benchmark, robustness, latency advantage or LLM-as-a-judge claim. Raw shared-machine end-to-end timings are included only as observations. Actual Chromium and disposable PostgreSQL browser smoke passed with the real hybrid mode, inert markup, cross-tenant empty retrieval and committed-response-loss recovery. CI explicitly downloads checked public weights and runs the real model regression matrix and model-enabled browser smoke; the no-model standard suite confirms disabled modes and RLS. Reproduce: `PROOF_FIT_MODEL_DIR="$PWD/.models" python -B -m unittest discover -s tests -p test_semantic_pg.py -v` after installing disposable `pgserver==0.1.4`. All inference is local and consumes local CPU; no billed provider calls, token-based cost or generated RAG answer functionality.

## P2: versioned lexical retrieval foundation

In the authenticated workspace, enter a document title, HTTPS citation URL, source version, and manually supplied plain text. Click **Index source**, then enter a lexical query and click **Search corpus**. The source version filters the search; use the same exact version label. Changing the query, version or retrieval mode clears prior evidence and discards delayed responses before they can populate the next selection or memory source picker. Alternatively:

```json
{"title":"Integration pagination fixture","source_url":"https://docs.example.invalid/fixture","source_version":"v1","text":"Pagination uses page and limit parameters."}
```

POST this body to `/api/workspace/documents`, then POST `{"query":"page limit","source_version":"v1","limit":5}` to `/api/workspace/search` with the same workspace bearer credential. Results contain document and chunk SHA-256, exact zero-based Unicode character offsets (end exclusive), chunk ordinal, source version, supplied citation URL and excerpt. The service never fetches citation URLs, local files, or executes source instructions. A supplied citation is attribution metadata, not verified source ownership or content from that URL.

Text is limited to 65,536 UTF-8 bytes, JSON request bodies stream-limited to 420,000 bytes for ingestion / 4,096 bytes for search, with plain HTTPS citation URLs (no userinfo, queries or fragments). Validation rejects NUL and invalid metadata without echoing source text. Exact source slices are partitioned into at most 1,000 code points with 100-code-point overlap, preserving offsets and hashing source and chunks. PostgreSQL `plainto_tsquery('simple', ...)` + stored tsvector + GIN indexes + `ts_rank_cd` gives lexical ranked **chunks**, not semantic relevance, stemming, embeddings, reranking, or generated answers. Tenant and version boundaries, foreign keys and forced RLS enforce separate scoped documents/chunks; input cannot select tenant IDs. Angular renders source content as inert text. The local database holds submitted plaintext, so use synthetic or otherwise allowed non-sensitive source text only; PII handling/redaction, deletion/retention workflows and storage quotas are not implemented. Re-ingesting creates another document (no deduplication). If indexing returns an uncertain transport result, explicitly refresh the recent indexed-document list before deciding whether to retry. A missing recent-list entry does not prove the write failed. Do not use real credentials, confidential documents or production deployment.

![Actual P2 tenant workspace showing lexical source corpus, exact cited chunk and explicitly recovered uncertain test write](evidence/app-qa/lexical-workspace-desktop.png)

[Local P2 verification record](evidence/app-qa/lexical-verification.json) documents the 46-test suite, actual Angular/Chromium flow and controlled committed-response-loss recovery. The screenshot uses synthetic test content only.

### Frozen lexical evaluation

[fixtures/retrieval-gold.json](fixtures/retrieval-gold.json) freezes six public synthetic engineering fixture texts, eight explicit relevant-document query sets and a no-answer control. The actual PostgreSQL integration test indexes the corpus, retrieves the top three chunks, deduplicates returned document titles, and calculates mean Recall@3 and MRR@3 compared with these fixed labels. Measured local result: 8/8 queries, Recall@3 **1.000**, MRR@3 **1.000**, no-answer query zero hits. This small deliberately controlled lexical fixture is not a held-out real-world RAG benchmark or model-quality claim. The complete source ingestion/hashes, cross-tenant known-ID/search denial, invalid URL, body-limit and inert-markup tests are part of existing CI.

## Guarded agent workbench: real protocol, scripted plan

The authenticated Angular workspace contains a **Guarded MCP** panel. Use the same version tag and a query against the source corpus you previously indexed, then click **Plan evidence note**. The fixed plan calls the official local MCP server over SDK memory streams, lists the exact registered tool, reads the versioned tenant corpus, validates the structured citation result, and proposes a local note only if citations exist. The source content is never interpreted as instructions. The search uses the lexical retrieval path, not a model.

```mermaid
sequenceDiagram
    actor Member
    participant UI as Angular workspace
    participant API as Authenticated API/workflow
    participant M as MCP client and local server
    participant DB as Forced-RLS PostgreSQL
    Member->>UI: Enter query and source version
    UI->>API: POST run UUID and query
    API->>DB: Establish tenant/member scoped transaction
    API->>M: initialize, list_tools, search_corpus
    M->>DB: Parameterized bounded lexical retrieval
    M-->>API: Validated citation identities
    API->>DB: Persist plan result and trace
    API-->>UI: Exact note-effect digest / abstain
    Member->>UI: Review citations and explicitly approve
    UI->>API: POST approve with exact effect hash
    API->>DB: Lock run and verify digest, membership and expiry
    API->>M: initialize, list_tools, save_evidence_note
    M->>DB: One member-scoped note
    M-->>API: Structured effect receipt
    API->>DB: Commit receipt and note together
    API-->>UI: Saved (safe readback after lost response)
```

A proposed note is **not saved** until the member explicitly approves its exact displayed SHA-256 effect digest. The approval expires after 15 minutes; the tool registry cannot choose another action, destination or scope. Both note and run update commit in one database transaction. A mismatched or unverified tool result rolls back the local note. Retrying the same run UUID/request or the same approved digest returns the durable committed result; conflicting requests fail. No blanket exactly-once promise is made for external tools. Run/trace and notes are isolated by both tenant and member with forced RLS, while the read tool can access only the current tenant's versioned source corpus.

Durably recorded tool attempts include actual measured latency, outcome and SHA-256 identities for arguments, input schema and validated result. An unverified write rolls back both note and approval transition, so its failed attempt is not a committed tool receipt. Raw source text and the raw query are not persisted in these receipts. Source titles and citation URLs are retained as provided metadata; hashes are integrity IDs, not anonymization. Use only appropriate non-sensitive local data. A read can attempt twice for a structured/protocol error; a write is not automatically retried. The browser can refresh the recent runs after a lost response, or retry the same request identifier. This guarded workflow does not expose a remote MCP endpoint, call a language model, provide token/cost statistics, or implement general autonomous reasoning. The separate P3 corpus modes can perform opt-in local embedding and reranker inference. Durable notes are local run context, separate from optional explicitly consented vector memory. The official SDK initializes and sends real MCP tool requests, without network calls or credentials beyond the existing scoped database connection.

## P5: local execution observability and model controls

### Persisted assessment admission

Apply numbered migration `0009_assessment_admission.sql` for the assessment-create operation. Incoming JSON is stream-limited to 4,096 bytes, errors never echo rejected input, and the existing database-clock member admission allows 20 creation requests per minute. The immutable matrix is computed server-side; rejected requests perform no assessment writes. The activity dashboard records only bounded request outcome metadata, not raw assessment labels, credentials, or evidence.

### Member-private assessment usefulness feedback

Apply numbered migration `0008_assessment_feedback.sql`. Open a persisted assessment, select **Helpful** or **Not helpful**, or clear your rating. The member sees their current rating and counts for up to 100 most recently rated assessments, not other members' opinions. An explicit refresh reconciles an uncertain write without retrying it. No free text, external model call, aggregate tenant profiling, or inferred correctness; neither evidence nor verdict is changed. POST accepts only `{"rating":"helpful"}`, `{"rating":"not_helpful"}` or `{"rating":null}`. Forced member RLS, composite tenant/assessment and member foreign keys, narrow update privileges, and a database-backed 20-write/minute admission budget are checked. The dashboard traces mutation metadata only.

```mermaid
flowchart LR
  A[Persisted immutable assessment] --> U[Member reviews evidence]
  U -->|Explicit rating| F[Authenticated feedback API]
  F -->|Member RLS, one current vote| P[(PostgreSQL feedback)]
  P -->|Exact rating and latest 100 counts| U
  F -->|Metadata only| M[Measured activity dashboard]
```

See [measured metrics, atomic admission and tested structured-output/PII guardrails](docs/observability.md). The workspace dashboard reports actual member request metadata and optional real local ONNX model-batch token counts; it does not infer missing model tokens, cost or live provider quality. **Download metrics JSON** saves the already-displayed member-scoped aggregate as a schema-versioned activity snapshot with an export timestamp, bounded window/count/truncation, per-operation p95 latency, error counts, measured coverage and unchanged null values. This client-side export makes no new server query, includes neither a bearer credential nor source text, and does not assert quality or provider verification; it is not a signed attestation. Sign out clears the in-app snapshot; downloaded files stay on the user’s device. No generated answer, authoritative LLM judge or public hosting is claimed. P9 below separately evaluates a real local LLM without enabling it in the app.

## Deployment and operational posture

The [Docker and Compose runtime](deploy/HOSTING.md) is the verified way to run
this web application locally: Angular assets and FastAPI in one non-root
application container, PostgreSQL on a private network, separately scoped
migration/admin credentials and a loopback-only application port.

The [Vercel hosting runbook](deploy/VERCEL.md) provides a staged configuration
for an owner-protected, free-tier hosted workspace. It is **not a deployed URL**.
The intended first hosted profile is lexical retrieval only; local ONNX semantic
and reranking remain optional. No external provider or public registration is
enabled. A dedicated PostgreSQL project, owner account authorization, verified
TLS, exact HTTPS origin, separate least-privilege credentials and live smoke
tests are required before publishing a link.

~~~mermaid
flowchart TD
    B[Owner browser] --> |Vercel Authentication, exact HTTPS| G[Protected Vercel ingress]
    G --> |Same-origin Angular + API| F[FastAPI hosted policy]
    F --> |Scoped runtime role, verified TLS| P[(Dedicated PostgreSQL with forced RLS)]
    O[Offline migration and token operator] --> |Separate admin credential| P
    F --> |Approved note + actual metrics| P
    C[Optional Cloudflare redirect] -. Only after verified deployment .-> G
    style P fill:#305580,color:#fff
    style F fill:#234f46,color:#fff
~~~

The three GitHub Actions (Proof-of-Fit CI, container smoke, semantic model
verification) exercise the local runtime and are not deployment workflows.
A provider deployment is a separate release gate; no live status is inferred
from CI or archived evidence.

### Test the project

```sh
# Optional packaged PostgreSQL 16.2 binary only for isolated local test fixtures:
pip install pgserver==0.1.4
python -B -m unittest discover -s tests -v
# Or set PG_BIN_DIR to an installed supported PostgreSQL bin directory.
# Database tests skip if both psycopg and a local PostgreSQL binary are unavailable.
(cd frontend && npm ci --no-fund --no-audit && npm run build)
```

The real database test harness starts randomly addressed loopback PostgreSQL with distinct generated SCRAM credentials, no Unix socket or external listener, applies the migration, and disposes of the instance. It tests actual authorization and forced RLS (including direct SQL), token expiration/revocation, immutable historical save/readback, forged tenant/evidence payloads, NUL label validation and cross-tenant denial without leaking row existence. Never point tests at an existing database.

Run the end-to-end smoke from the repository root (Linux x86_64, using the pinned Playwright and bundled Chromium test binary installed by npm):
```sh
PLAYWRIGHT_MODULE="$PWD/frontend/node_modules/playwright-core/index.js" \
CHROMIUM_MODULE="$PWD/frontend/node_modules/@sparticuz/chromium/build/index.js" \
python -B -m scripts.workspace_browser_smoke
```
Alternatively use a locally installed Chromium via `CHROMIUM_EXECUTABLE` and set `PLAYWRIGHT_MODULE` to its Playwright entrypoint. The runner creates and destroys its own PostgreSQL fixture. Browser tests perform no model calls or external requests. The CI workflow declares this same browser step; hosted results can be inspected once the workflow executes. The packaged Linux headless Chromium flags include disabled browser sandboxing; use only for these disposable, network-intercepted local fixtures, not arbitrary websites or production browser use. The older archive smoke supports an installed sandboxed Chromium.

## P8: explicit long-term vector evidence memory

This is an **opt-in, member-operated** memory, separate from the scripted run and tool receipts. It is not automatic chat history, a generated summary, or an agent context injection mechanism. Apply `0007_consented_vector_memory.sql` after earlier numbered migrations, enable the same P3 local model files if wanted, and use the authenticated **Consented long-term evidence memory** panel. Search the versioned source corpus first, select a real cited chunk, write a concise non-sensitive summary, and explicitly confirm consent. The server verifies the citation in the authenticated tenant without reading its raw text for memory. It embeds **only** the member-authored summary, stores the normalized 384-dimensional vector and summary hash, and preserves a reference to the immutable source chunk. Source URL/title/version/offsets and hashes are derived from the existing document/chunk on read, not accepted as invented citation metadata. No external inference or billed provider.

```mermaid
sequenceDiagram
    actor Owner as Authenticated member
    participant UI as Angular panel
    participant API as Memory API
    participant DB as PostgreSQL member + tenant RLS
    participant M as Pinned local MiniLM
    Owner->>UI: Select source citation, author summary, affirm consent
    UI->>API: POST memory with exact request UUID
    API->>DB: Scoped transaction, private member lock, verify citation and quota
    API->>M: Embed summary only
    M-->>API: Valid normalized vector
    API->>DB: Insert one consented memory row
    DB-->>UI: Summary and verified source citation, no vector exposed
    Owner->>UI: Version-scoped memory query
    UI->>API: POST memory/search
    API->>DB: Read only this member's matching-version vectors
    API->>M: Embed query locally
    API-->>UI: Bounded cosine-ranked summary/citations
    Owner->>UI: Confirm forget
    UI->>API: DELETE memory UUID
    API->>DB: Delete active row, summary and vector
```

Memory summaries are <=600 characters and <=1,200 UTF-8 bytes; at most 100 active memories per member. P5 database-clock admission also bounds each member to 12 memory save requests and 20 memory search requests per minute; exhausted requests return 429 before inference. The metrics dashboard records only bounded operation/model metadata and measured real local embedding batches, not raw summary or query content, source IDs or credentials. A transaction-scoped member lock serializes concurrent saves/deletes and checks quota before inference. Exactly repeated UUID/content/source returns the same saved row while that row exists; conflicts do not overwrite. If a save response is lost, refresh and reconcile the original ID, or explicitly retry that same ID. No automatic retry, auto-eviction or auto-recall. Queries are bounded to 250 characters, results <=10 and exact source version, cosine heuristic 0.24 is not calibrated confidence. Other members of the same tenant and all other tenants get unknown-memory 404 for known IDs. No model files (including the current private hosted profile): save/search fail closed, listing/forget remain available. Raw vector values are never returned in normal API responses.

The explicit consent gate rejects unchecked/forged consent, extra fields, raw oversize text and conservative sensitive-looking patterns (emails, URL text, long numeric and token-like strings, obvious credential assignments). **This is not comprehensive PII detection or anonymization**; names and context can evade pattern checks. Use appropriate non-sensitive synthetic/approved summaries. Instruction-like text is rendered inert and passed to the embedding-only model as data, not to a tool or generative agent. Owner forget deletes the active memory row and vector in PostgreSQL; it does not delete cited sources, prior run notes, exported copies or backups, and does not promise physical secure erasure. An explicit fresh request may save a new summary later. Tenant/operator DB administrative access remains a separate trust boundary.

Verified with actual disposable PostgreSQL plus the pinned ONNX runtime: 4/4 model-enabled test methods (consent/disabled guards, failure rollback/direct RLS, summary-only actual embedding call and provenance, same-tenant member/cross-tenant isolation, idempotent save, vector recall, owner forget even when models disabled, concurrent 99→100 quota with only one embedding). Actual model-enabled Chromium workflow passed consent gating, deliberately lost committed save response recovery, vector retrieval, inert markup, owner persistence after sign-out/re-login and two-step forget, another tenant denial, responsive widths and no unexpected outbound or JavaScript errors. Additional regression gates use the existing local semantic CI. No learned user preferences, automatic document/PII retention, generated answer or production hosting claim.

## P9: optional offline advisory LLM evaluation

[Reproducible local LLM-as-a-judge experiment](docs/LOCAL_JUDGE_EVAL.md): actual Qwen2.5 1.5B Q4_K_M inference through llama.cpp, P5 bounded structured-output controls, and a frozen, human-authored 15-case synthetic answer key. **NO-GO for authoritative use**: 15/15 schema-valid, 14/15 citation-valid, 6/15 exact verdict and citations (40%), one critical false support. Median case latency 3.9 s, p95 26.1 s; recorded model usage 3,219 input / 340 output tokens, no paid provider calls. No infrastructure cost or customer quality claim.

The checked-in [measured result](evidence/judge/qwen2.5-1.5b-q4_k_m.json) is verified offline in CI; real inference reruns are explicit, local-only and optional. See the linked graphical workflow and commands. The web app still relies on deterministic evidence and human approval; there is no production language-model activation, authoritative judgment, customer content submitted to a judge, or model weights committed.

```sh
python -B -m scripts.local_judge_eval verify
python -B -m unittest discover -s tests -p test_local_judge_eval.py -v
```

## Research history: Phase 0

A buyer or forward-deployed engineer needs to prove whether a candidate API satisfies specific integration requirements, not merely receive a confident summary of vendor documentation. This small local pilot binds exact requirements, provider version, source citations, approval scope, actual observations, and deterministic verdicts into replayable evidence. It is **not** an LLM, an autonomous tool runtime, or a production service.

## Decision

**GO for technical feasibility / conditional portfolio continuation. NO-GO for claims of a novel commercial product or measured human-effort improvement.**

Both actual Gitea versions processed: Linux amd64 **1.23.8 and 1.24.6**, official release binaries validated against official SHA-256 sidecars and frozen digests. New disposable localhost SQLite instance per execution; no remote accounts. Forgejo release URL returned HTTP 429; no Forgejo executable or provider results claimed. The two targets are releases of one product, not a competing-vendor evaluation.

| Outcome | Gitea 1.23.8 | Gitea 1.24.6 |
|---|---:|---:|
| Verified | 9 | 9 |
| Failed buyer requirement | 1 | 1 |
| Unknown | 2 | 2 |
| Docs-only | 0 | 0 |
| Frozen independent expectation agreement | 12/12 | 12/12 |
| Informed manual worksheet baseline agreement | 12/12 | 12/12 |
| Actual probe observations | 30 | 30 |
| Actual setup observations | 18 | 18 |
| Requirement rows with versioned citation reference | 11/12 | 11/12 |
| Machine probe elapsed (excludes setup) | 2.686 s | 5.169 s |

The **FAILED** buyer requirement was idempotency: two explicitly approved identical local issue creates using the same Idempotency-Key produced two *distinct persisted issue numbers*. This is a requirement mismatch, not a claim the provider promised idempotency or has a newly discovered defect. Both releases otherwise verified pagination, scope denial, exact labels, close/reopen state, absent-issue response, private isolation, authentic signed issue-open webhook, invalid-title rejection, and own-profile lookup. The request-count and exact issue-ID receipt evidence is in the two report files.

R11 deliberately abstains because current SSH-signature documentation cannot be carried backward to pinned version families. R12 had no approved rollback-on-webhook-failure experiment. Neither is a negative claim about feature availability.

The baseline is a strong local deterministic engineer worksheet consuming **the identical raw probe observations and source metadata** with independently coded controls; it achieves the same labels. This proves feasibility and correctness on defined cases, not time savings or superiority over Postman Agent Mode/APITestGenie. No human trial has been conducted; machine time is not operator effort. Do not extrapolate the small sample into production safety.

### Actual evidence and initial failures

- `evidence/run-3/gitea-*.json`: original actual runs, with 8 verified, 1 failed, 3 unknown each. R05 was initially classified unknown because the evaluator mistakenly required 200 for issue PATCH; both provider releases actually returned documented 201 on PATCH and independent subsequent GETs returned 200 with the expected states. Exact source tags confirm this.
- `evidence/final/gitea-*.json`: corrected **offline re-adjudication** of R05 only, references original report/file digests, preserves original observations and all unaffected receipts. No API rerun is claimed.
- `evidence/final/comparison.json`: offline validated agreement with independent frozen predictions and competent worksheet, counts and machine timing.
- Previous attempts preserved: private unauthenticated version endpoint gave 403; initial setup credential had insufficient nested user scope; one initial setup transport timed out. Fixed fixture setup, not provider data, and reran fresh isolated sandboxes. The separate run-2 observation of 1.24.6 is included.
- `independent-gold.json`: independent labels frozen before any requirement scenario invocation. `PREREGISTRATION.md` records control refinements and the post-run evaluator correction. Gold labels unchanged.

### Reproduce (Linux x86_64, Bash, Python 3.12+)

The committed evidence can be verified without network access or provider execution:

```sh
python3 -B -m unittest discover -s tests -v
python3 -B -m proof_of_fit.review evidence/final/gitea-1.23.8.json evidence/final/gitea-1.24.6.json
```

To run the actual provider checks, use a disposable Linux environment with enough disk for the two official binary files (~218 MB total). These old versions must not be exposed publicly.

```sh
scripts/acquire.sh
python3 -B -m proof_of_fit.runner --approve-sandbox --output evidence/reproduction
python3 -B -m proof_of_fit.review evidence/reproduction/gitea-1.23.8.json evidence/reproduction/gitea-1.24.6.json
```

The explicit flag authorizes the predefined local fixture operations only. Rerun uses fresh fixture identities, new ports, temporary directories, and receipt digests. Binary digests are checked again at startup. Docs source snapshots are acquired from explicit URL lists, hashed for traceability; version-family documentation can change under the same URL, so compare the source hash before equating two runs. Source-code references use exact release tags and line links. Binaries, provider databases, logs containing credentials, raw token responses and downloaded source files are not distributed; the acquisition script fetches the authorized public originals.

Reproduce the disclosed adjudication correction on saved original evidence without network:

```sh
python3 -B -m proof_of_fit.reclassify evidence/run-3/gitea-1.23.8.json evidence/run-3/gitea-1.24.6.json --output evidence/reclassified
```

## Safety and evidence scope

- Fixed HTTP method/path allowlists and fixed mutation scenario list; explicit opt-in required. Target always a locally spawned binary on IPv4 loopback. No arbitrary endpoint, redirects, LLM-generated command or provider connector. Request/response capture is bounded; secrets removed from fixture payloads and token API responses omitted.
- Temporary random account credentials and SQLite database, disabled SSH, registrations, mail and actions; webhook allowlist loopback only. Disposing the temp directory/process after use; no paid or real-account operations.
- Digest-sealed observations bind candidate/run and requirement; report verifier independently recomputes deterministic verdicts and the worksheet comparison. SHA-256 seals detect accidental tampering/inconsistent verdicts only, not a fully forged report from someone who controls the local store. Future authentic receipts require secure signing/attestation and independently trusted runner identity.
- Actual evidence retained only necessary sanitized response fields and SHA-256 of originally received bytes; it does not claim to contain full raw provider data or cryptographic attestation. Hook HMAC checked against raw bytes in the local receiver; stored verification facts and digest, not secret.
- Offline tests cover unapproved writes, external paths, wrong scopes, malformed or missing observations, cross-run/cross-candidate evidence, false green status, mismatched idempotency key, invalid or missing webhook proof, secret-field redaction, and the Gitea 201 correction. Scope is the defined tests only.
- At Phase 0 there was no general AI/agent inference, MCP transport, tenant service, browser dashboard, deployed queue, cloud or live provider integration beyond the two local actual instances. Current local P1 workspace adds tenant storage and browser UI as described above, not the remaining production features. Product roadmap is conditional; see [BUILD_PLAN.md](BUILD_PLAN.md).

## Original Phase 0 proposed architecture (historical roadmap)

Angular UI and authenticated MCP clients → FastAPI/Pydantic coordinator → version-aware retrieval, explicit approval and scoped runner → local approved API fixture. PostgreSQL/pgvector stores source/version/evidence and job leases; tracing and metrics expose observed rather than fabricated model quality, costs and latency.

The narrow next hypothesis is not test-generation: a **portable evidence contract and version-change proof diff** that tracks buyer-specific requirements, clearly marks stale/unknown evidence and offers independently repeatable verification. Run a blind timed human/operator comparison against actual strong workflows (including Postman Agent Mode and APITestGenie, if available without unauthorized expenditure) before a standalone product recommendation. Target ≥25% reviewer-effort reduction with equal quality and zero unsupported greens in the defined suite. If not demonstrated, keep as portfolio case study or narrow further.

### Sources

- Gitea API version families: [1.23](https://docs.gitea.com/1.23/development/api-usage/), [1.24](https://docs.gitea.com/1.24/development/api-usage/).
- Official [1.23 webhooks](https://docs.gitea.com/1.23/usage/webhooks/) and [1.24 webhooks](https://docs.gitea.com/1.24/usage/webhooks/).
- Tagged issue handlers [v1.23.8](https://github.com/go-gitea/gitea/blob/v1.23.8/routers/api/v1/repo/issue.go#L756), [v1.24.6](https://github.com/go-gitea/gitea/blob/v1.24.6/routers/api/v1/repo/issue.go#L756).
- Tagged scopes/access routing [v1.23.8](https://github.com/go-gitea/gitea/blob/v1.23.8/routers/api/v1/api.go#L296), [v1.24.6](https://github.com/go-gitea/gitea/blob/v1.24.6/routers/api/v1/api.go#L319).
- Competitors: [Postman Agent Mode](https://learning.postman.com/docs/use/agent-mode/overview), [APITestGenie paper](https://arxiv.org/abs/2604.02039), [replication code](https://github.com/Andrepereira2001/ApiTestGenie), [Qase](https://www.qase.io/ai-software-testing/). No vendor test or market superiority claims.

## Phase 0B: evidence drift validation

See [READY_TO_BUILD.md](READY_TO_BUILD.md) for the decision and scoped full-stack build-ready specification. Both real previous releases' receipts are checked, then 16 preregistered simulated manifest-change scenarios are replayed with gold withheld from workflow functions. Three methods all achieved 192/192 correct decisions and zero false retained verified verdicts. Indexed reconciliation used 336 comparisons versus 1,122 for the direct worksheet (70.1% fewer), but the equally optimized cached worksheet matched 336. No human-effort, competitive-superiority, new-provider-execution or production-readiness claim.

Reproduce offline: `python3 -B -m proof_of_fit.drift --out /tmp/proof-of-fit-drift.json`. Raw repetitions are `evidence/drift-comparison.json` and `evidence/drift-comparison-repeat.json`; 27 deterministic tests cover Phase 0 and 0B. Prior report verification and cache/index construction are recorded separately from tiny in-process comparison timings. GO for portfolio MVP only.

## Initial read-only product slice (P1 preparation, historical)

A runnable **read-only archive/replay viewer** built from the actual Phase 0 Gitea receipts, not a newly tested service. The startup lifespan validates both historical reports using their existing sealed observations and deterministic verdict logic. The UI inspects real archived proof and simulates configuration/version/source changes. No internet/provider calls, external accounts, mutations, AI calls, or deployment are needed.

### Start

On a local environment with Python and the listed dependencies installed:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-app.txt
python3 -B -m app.main
```

Install command requires package-registry access when dependencies aren't cached. App starts only on `http://127.0.0.1:8765`; do not expose it via a public tunnel/proxy or change the bind address. The original archive viewer intentionally has no production authentication or database. The separate current P1 workspace described above is optional and uses local tenant authentication. Only disposable fixture evidence is included. The server never starts Gitea or calls its endpoints. Archive status is historical, not a live health check. Inbound webhook body hash is not an HTTP response hash; display them separately. Cross-origin browser requests and unexpected Host headers are rejected, CSP disables inline scripts and embedding, assets use same-origin fetch, and displayed text is escaped by the browser DOM. This is a defense-in-depth loopback demo, not a production security boundary.

### Architecture

```text
Browser (transitional HTML/CSS/JS)
   | HTTP GET (loopback only)
   v
FastAPI / Pydantic response models
   | validated at startup
   v
Immutable archived receipts -> deterministic verdict re-adjudication
   |                                    |
   |                             dependency index replay
   v                                    v
actual historical archive           simulated stale state
```

Static viewer: release selection, observed verdict matrix, 16 predeclared changed-manifest scenarios, and receipt detail with source digests, step statuses and inbound webhook HMAC result. Immutable previous verdicts remain visible; affected replay rows become stale/UNKNOWN; unrelated rows retain their prior archived statuses. New target/version execution is deliberately absent, not simulated as actual verification.

- GET `/healthz`: archive startup state, not provider health.
- GET `/api/scenarios`: approved fixed replay scenarios only.
- GET `/api/fixtures/1.23.8/matrix` (also `1.24.6`), optional `?scenario=<id>`: actual prior outcomes plus replay simulation; separate flags for historical/current and live verification.
- GET `/api/fixtures/1.24.6/receipts/R08`: signed webhook proof and source refs, no raw request/response bodies.
- GET `/openapi.json`: typed schema.
- No write, arbitrary target, auth bypass, untrusted manifest or probe execution route.

### Acceptance and verification

```bash
python3 -B -m unittest discover -s tests -v
# Optional browser verification requires preinstalled Playwright Python and Chromium:
python3 -B -m scripts.browser_smoke --chromium /usr/bin/chromium
```

Archive integration tests exercise 24 detail receipts, both matrices, all 16 frozen simulated manifests and invalid scopes. Browser smoke runs actual loopback HTTP in installed Chromium, inspects both versions, checks the signed webhook result, full/source-selective drift, and captures JS errors. Existing 27 research tests remain unchanged. Run browser smoke only in an environment where Chromium sandbox can start; do not disable security merely to make the demo pass.

**What remains P1:** actual Angular SPA, database migrations/PostgreSQL/pgvector and RLS, real OIDC authentication and tenant isolation, authorized writable project/requirement operations, production-grade policy, CI pipeline and approval-gated deployment. The transitional static SPA and immutable catalog are intentionally scoped for the local first slice. No paid model/hosting, public repo, external platform test, provider credentials, or production deployment is claimed. See READY_TO_BUILD.md for the remaining implementation gates.

Current local check: **32/32 tests passed** (27 pilot + 5 app integration methods), including actual API response parsing and every frozen replay. The browser smoke was attempted but blocked before navigation: system Chromium wrapper points at missing `/usr/lib/chromium/chromium`, and Playwright's bundled browser executable is absent. No UI browser success or screenshot is claimed. The HTTP client integration emitted a Starlette deprecation warning regarding its httpx compatibility; test suite still passed, dependency migration is a later tracked item.

### Independent final validation (supersedes the initial browser blocker)

The final application code `acb26c3adafc3c184cfeac45338940d4204b42b2` passed **34/34 tests**. The exact documented command was run through real loopback HTTP: health 200, two validated archives and 12 historical matrix rows with live verification explicitly false, then the owned server was terminated. A separate QA agent found three concrete defects: (1) valid archive under the wrong release filename; (2) resealed display requirement label not bound to the canonical specification; (3) narrow viewport page overflow. All three were fixed and independently retested. The agent used an already installed isolated serverless Chromium 158.0.8127.0 runtime to work around the broken system wrapper; its arguments include `--no-sandbox`, and only the trusted local archive fixture was opened. Normal browser smoke command above retains sandboxing. Actual browser checks passed both release selectors, R08 signed webhook HMAC/citations, 12 stale configuration and four stale source cases, historical disclaimer, 0 external requests, 0 JS errors, and matched document widths at 320/375/640/1280 pixels (table scrolls separately). See `evidence/app-qa/verification.json` and desktop/mobile screenshots. The included portable smoke script now adds viewport assertions; it still requires a functioning local sandboxed browser. Code unchanged after reviewed application commit; only test/docs/evidence updated. The UI remains a local, read-only transitional slice, not full P1 completion.
