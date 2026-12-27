# P5: measured workspace activity and bounded controls

This is a local engineering slice, not a public AI production deployment. The new
metrics panel reflects actual API requests against your authenticated workspace;
it does not contain simulated request volumes, token totals, or costs.

```mermaid
flowchart LR
  UI[Angular MetricsPanel] -->|GET /api/workspace/metrics| API[FastAPI with bearer identity]
  R[Authenticated corpus and agent request] --> H[Host and origin validation]
  H --> A[PostgreSQL atomic per-member admission]
  A -->|Admitted| W[Actual workspace operation]
  A -->|Over limit or DB unavailable| E[429 or 503]
  W --> S[Response or failure]
  E --> T[Measure server time and outcome only]
  S --> T
  T -->|Fresh authorized transaction| D[(Append-only member trace RLS)]
  API -->|Member-scoped latest 1000 / 24h| D
  API --> M[p95 / counts / coverage]
  M --> UI
```

## Actual implementation

- Apply `migrations/0005_observability.sql` after the prior numbered migrations.
  The API refuses a missing trace/admission schema, disabled or non-forced RLS,
  owner membership, or excess relevant runtime permissions.
- `proof_fit.trace_event` stores an operation identifier, explicit outcome and
  closed error category, measured monotonic server elapsed milliseconds, optional
  server-selected prompt/model versions and optional usage. It stores **no**
  source text, query, prompt, output, URL, headers, access-token material,
  exception class name, stack or message. Rows are append-only to the runtime
  login and fenced by tenant **and member** RLS.
- Operation tracing times the server-side admission and request execution through
  endpoint/DB completion. It does not measure delivery to the browser or the
  trace insertion itself. Failed/rejected operations have closed categories.
  Telemetry is best effort: a database outage or revoked credential can prevent
  trace persistence; it cannot make the original action appear to fail, retry
  it or enlarge its authority. Invalid credentials are not assigned a member.
- Select **Refresh metrics** in the Angular workspace, or use authenticated
  GET `/api/workspace/metrics`. Data covers this member only, latest 1,000 events
  over 24 hours; truncation is explicit. P95 is nearest-rank over observed
  operation/version durations. Metrics keep model and prompt versions separate. Counters track errors and rejected requests separately.
  Counts are observed events, not all attempts when telemetry was unavailable.
- Input/output token counts or provider costs remain null unless measured or
  explicitly reported by an adapter. A known zero provider charge is distinct
  from unmeasured usage; neither proves hosting or hardware is free. The UI
  reports measurement coverage beside totals. Local corpus request-level traces
  have no token/cost estimate; model-helper scripted tests are not LLM usage.
  The request-local collector is bounded at 64 actual model batch events;
  embedding/reranker instrumentation records measured tokenizer
  input counts, model IDs, and local provider-charge-zero only when the
  real local batch runs. No generative output token count is inferred.

## Admission policy

One PostgreSQL counter row exists per member and expensive operation. Atomic
UPSERT reserves admission at the database-clock minute, so independent app
processes cannot use separate budgets. Current limits: 12 corpus ingestion,
60 corpus search, 4 manual document embedding, 20 agent run, 30 agent approval/effect, 12 explicitly consented memory saves and 20 private memory vector searches per
minute. Embedding and agent routes have separate counters. Explicit local queue workers share the synchronous document embedding budget; queue enqueue and cancellation have 30/minute member budgets, and actual worker/model batches emit scoped metadata. Valid bearer requests
count even if body validation subsequently rejects them; unknown credentials
cannot allocate another member's row. Exhaustion returns HTTP 429 with a
conservative Retry-After of 60 seconds; DB admission failure returns 503 without
running the operation. Fixed minute windows are not rolling windows or global
quotas; unauthenticated request rate limits, global concurrency, source storage
quotas, retention/cleanup, and provider budget enforcement still need separate
production controls.

## Structured model-control library

`app/model_controls.py` is a tested **read-only adapter interface**; no LLM is
configured by this module, and it never invokes MCP/external commands. A
server-owned adapter list controls primary retry and bounded fallback (at most
two registered adapters and four attempts); version IDs and prompt content
digests are explicit. Pydantic strict JSON validation forbids unknown properties
at every object level. Duplicate JSON keys and invalid results are rejected and not echoed back; the retry hint is
fixed. Attempts emit measured duration, closed errors and only supplied usage. Adapter implementations must enforce their own timeouts; bounded attempt count is not a deadline guarantee. Trace failure never causes automatic retry of a successful model result.

The optional process-local cache defaults off, admits deterministic adapters
only, stores validated serialized results under tenant AND member scope and
prompt/model/schema/input digests, and is bounded by size and TTL. A cache hit
does not invent an adapter call. It is not distributed provider-side prompt
caching and must never be used for actions.

Recognized email, formatted telephone and bearer patterns are masked before
an adapter sees the untrusted text. Instruction and text are separate inputs to
the adapter, with text serialized as data. This is not comprehensive PII
recognition, source-document redaction or a guarantee that a future LLM will
ignore injection. The enforceable boundaries are no direct tool authority in
the helper and strict output validation; the guarded agent's own permissions
remain independent. Do not ingest credentials or private documents.

## Verification (isolated P2 integration baseline)

Local exact code passed 57/57 Python tests with actual disposable PostgreSQL,
including concurrent 12-of-16 admission in one minute, member/tenant isolation,
append-only trace permissions, error recording after rollback, strict output and
cache tests. Production Angular build was 140.55 kB initial bundle; actual local
Chromium smoke displayed three measured operation events, unmeasured token/cost,
zero events for tenant B before its own actions, four responsive widths, and no
unexpected JS errors or outbound requests. These are historical branch-local
results, not a claim about integrated P3/P4, public deployment, LLM-as-judge or
production observability. Final integration CI and evidence must be checked on
the final merge head.

The subsequent combined local preview against P3 real ONNX retrieval and P4
guarded MCP passed 71/71 model-enabled Python tests, followed by a dedicated
real-model metrics regression (one more test) verifying input tokens > 0 for
actual embedding/reranker batches, null output tokens, known zero provider
charges and no other-member exposure. Angular built a 152.66 kB initial bundle.
Real Chromium exercised both hybrid retrieval and approval recovery, displayed
member-scoped observed metrics, proved the second tenant had zero activity
before its own actions, and showed no unexpected JavaScript errors or outbound
requests. These tests used only disposable PostgreSQL and verified local model
files; no real external AI provider or hosted app was invoked.
