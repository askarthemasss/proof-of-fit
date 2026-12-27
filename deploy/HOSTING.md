# Deployment readiness and a free-hosting path

Status: **local container workflow**, not a hosted endpoint or a claim of deployed
AI features. The repository is public but the existing workspace is deliberately
localhost-only. Do not use a tunnel or publish its container port directly.
The container workflow includes a disposable PostgreSQL instance, tenant-specific
bearer credentials, actual historical evidence, and the Angular client. Model
weights, paid API requests, external tenant data and live provider execution are
not part of this baseline.

## Run locally (Docker Engine/Desktop with Compose v2)

From a clean checkout, with network access only needed to build/pull dependencies:

```sh
python3 deploy/generate_secrets.py
docker compose up --build --wait
docker compose run --rm admin provision --tenant "Local reviewer" --name "Reviewer"
```

Open http://127.0.0.1:8765/workspace and enter the one-time-issued token shown in
your terminal. The token expires after 8 hours. Do not copy it into source code,
a URL, an issue, a chat, or CI logs. The local read-only archive stays at `/`.
Choose a different free local port with `PROOF_FIT_LOCAL_PORT` if necessary.
No administrator credential is mounted into the API container. The application
image runs as UID 10001 with a read-only filesystem; runtime role checks refuse
ownership/superuser/bypass-RLS permissions. The database is on an internal
network with no published database port. A separate bridge provides the app's
loopback HTTP binding (not an outbound-network sandbox). The migration initializer applies
versioned SQL files to an empty volume under a separate non-login role; do not
run fixture migrations on an existing unrelated database.

```sh
docker compose ps
# Stop containers, preserve your local data and credentials:
docker compose down
```

Do not regenerate credentials while retaining the database volume. PostgreSQL
image initialization runs only when the volume is empty; schema upgrades of an
existing volume need a reviewed migration and backup. Deleting the named volume
is destructive and is appropriate only for a disposable CI fixture. The
container CI uses an isolated volume and checks actual HTTP assets, auth, tenant
isolation, assessment and lexical retrieval without exposing tokens. It is
separate from the normal Angular/browser/PostgreSQL regression workflow.

## Free-tier comparison (documentation reviewed 2026-12-27)

| Service | Fit / constraints |
| --- | --- |
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) + [FastAPI](https://vercel.com/docs/frameworks/backend/fastapi) | Personal, non-commercial use; caps rather than paid overages. Python Functions can expose the API and serve Angular assets same-origin. Default Python bundle limit 500 MB uncompressed, 2 GB memory / 1 vCPU, 300 s per request and 4.5 MB default request/response limits ([limits](https://vercel.com/docs/functions/limitations)). Model runtimes need actual measured bundle, peak RSS and cold-start latency; do not assume the larger beta function size or background daemons are free. |
| [Cloudflare Pages](https://developers.cloudflare.com/pages/platform/limits/) | Excellent free static hosting. Static Angular alone is **not** a functional tenant workspace. Pages Functions share Workers limits ([pricing](https://developers.cloudflare.com/pages/functions/pricing/)); Python Workers are not a drop-in conventional Python + native psycopg/ML process. [Containers](https://developers.cloudflare.com/containers/platform/pricing/) require the paid Workers plan. Use Cloudflare only as a redirect to the independently verified canonical full-stack deployment, or an explicitly reviewed same-origin proxy. |
| [Render Free Docker web service](https://render.com/docs/free) | No-card free web services share 750 instance-hours/workspace monthly, sleep after 15 minutes idle, may need roughly a minute to resume. No-card limit exhaustion suspends service/builds rather than billing; free database expires after 30 days. Use an external dedicated free PostgreSQL instead. Filesystem ephemeral; no persistent worker or cron claim. Verify actual model memory against the selected Free instance. |
| [Neon Free PostgreSQL](https://neon.com/docs/introduction/plans) | Current free plan lists 100 CU-hours and 1 GB storage/project, 5 GB monthly public transfer/project. [Pricing](https://neon.com/pricing) documents no-card free use and suspension when compute/transfer caps are reached. Use a dedicated project and a least-privileged runtime role, not another app's database or migration-owner DSN. |
| [Cloud Run price model](https://cloud.google.com/run/pricing) | Free-tier allowance, but usage beyond the allowance can incur charges; image storage and egress may also bill. Not an unconditional zero-cost deployment. No billing account changes, resources or paid tests recommended under a strict free-only requirement. |

Plan names alone cannot establish account-level eligibility or remaining daily
deploy limits. Confirm the selected account and actual usage before creating
anything. Do not add a card, paid integration, paid token or upgrade merely
to make a demo work. Do not keep free instances artificially awake.

## Hosted implementation and release gates

For a personal low-traffic portfolio demo, prefer a Vercel Hobby project hosting
one FastAPI service with the compiled Angular client, using **dedicated** Neon
Free PostgreSQL. Render Free is a fallback if the conventional Docker stack
fits its actual memory envelope and an account is available. Avoid using an
unrelated existing database. A cardless free dedicated DB or other explicitly
authorized free resource is required; no placeholder credentials.

1. Verify account plan and quota; create one dedicated free DB only with owner
   authorization. Apply migrations through a private administrative connection,
   confirm the migration-owner/runtime role separation and FORCE RLS, and use
   verified TLS for the runtime connection. Enter `PROOF_FIT_DATABASE_URL`
   into the backend's secret store, never public Angular config. Keep the
   admin DSN offline. Provision individual test tokens privately and revoke
   them after smoke tests; do not publish a shared mutable demo token.
2. Make a separately reviewed hosted application change. Current FastAPI
   deliberately restricts Host to localhost/127.0.0.1/testserver and rejects
   cross-origin requests. Hosted mode needs an exact approved HTTPS canonical
   origin/host policy, HTTPS-aware proxy trust limited to the platform, refusal
   of malformed/forged forwarding/origin headers, and explicit startup
   failure if workspace DB credentials are missing. Do not globally allow
   hosts, accept arbitrary CORS, or turn off tenant checks. Require server-side
   global/unauthenticated rate/abuse limits and robust per-tenant operator provisioning (current atomic member request budgets are not global quotas); retain short
   expiry, revocation, secrets-only env, bounded input, CSP and no-store on
   private responses. Health should distinguish readiness/DB status from public
   historical evidence. Verify no credentials or private documents leak to
   assets/logs/traces.
3. Use Vercel's FastAPI runtime with exact pinned runtime requirements and
   production Angular output under `frontend/dist/workspace/browser`, plus
   the reviewed historical files needed at runtime. Include only required
   build/runtime inputs; exclude test/browser binaries and local model caches.
   Confirm actual package size, peak memory and per-request duration. The
   default lexical-only runtime must not claim embeddings/reranking/LLM features
   unavailable on the deployed service. Persistent agents and queues need
   explicitly tested durable storage/recovery and cannot rely on sleeping
   serverless processes. For Render Docker, add a reviewed production entry
   point binding `0.0.0.0:$PORT` and validating the same canonical origin;
   the local Compose artifact is not that hosted configuration.
4. Stage a protected preview from the exact reviewed commit, separate test
   tenant(s) and isolated credentials. Verify final-head Codex review and CI,
   actual browser load and sign-in, real PostgreSQL cross-tenant denial,
   document ingestion/search/citations, expired/revoked token behavior, exact
   active feature flags, and provider error/no-secret handling. Verify real
   cold-start latency and resource usage; no synthetic cost or AI quality
   numbers presented as production telemetry. Revoke fixture tokens afterward.
   Require owner-approved release gates, then verify canonical production links
   against their deployed revision. Keep reversible rollback instructions and
   do not auto-deploy unreviewed branches with production secrets.
5. Only after canonical full-stack verification, optionally add a Cloudflare
   Pages redirect to that exact HTTPS origin. No bearer tokens or routing
   secrets in static assets. If a separate frontend/proxy is chosen instead,
   use same-origin API routing, bounded requests, a fixed upstream allowlist
   and secure trusted-proxy header policy; test all authenticated flows through
   that domain as well. No mock static workspace advertised as a live app.

No provider accounts, DBs, remote deployments, credentials or paid resources
were created during this readiness work.
