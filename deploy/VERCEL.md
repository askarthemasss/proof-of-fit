# Hosted Proof-of-Fit: gated personal demo

No hosted URL is claimed by this document. The intended first deployment is
owner-protected, with actual tenant credentials and the verified lexical
runtime. The local semantic/model integration is not automatically enabled in
the hosted profile. Do not advertise production AI metrics or unrestricted
public inference.

## Dedicated free database

The [Vercel-managed Neon integration](https://neon.com/docs/guides/vercel-managed-integration)
lists a free plan, without card (verify in the owner's actual team before
creating anything). Current known marketplace plan is `Free` / `free_v3`.
If the owner has not installed this integration, they must approve its terms
and use their own account. Do not accept terms or add payment details on their
behalf.

1. Open [Neon on Vercel Marketplace](https://vercel.com/marketplace/neon), select
   Create New Neon Account, the intended Hobby team, the exact Free plan and a
   suitable region, e.g. near the selected Vercel Function region.
2. Disable default optional Neon Auth (the app manages its own restricted
   bearer identities), leave Realtime off, use password authentication rather
   than the beta OIDC flow for this reviewed psycopg runtime, name a new
   dedicated Proof-of-Fit project, and confirm no payment method/upgrade.
3. **Skip automatic Vercel project connection.** Native integration normally
   injects `neondb_owner` credentials, including preview branches, which is
   inappropriate for this API's least-privilege runtime. Use Open in Neon
   from the storage resource to sign in to its console using the owner account.
   Leave preview branching and automatic database migrations disabled.
4. Privately place the dedicated database's administrative **direct** DSN
   in the operator's environment as `PROOF_FIT_ADMIN_DATABASE_URL`, requiring
   `sslmode=verify-full` and a valid CA (the bootstrap defaults to system CA).
   Never place this credential in Vercel build or runtime environments.
   Generate a strong, URL-safe password locally in a private secret manager.
   Run the following command in the reviewed checkout only after checking
   the intended database is new and dedicated:
   ```sh
   python -m deploy.hosted_bootstrap --confirm-empty-dedicated-db
   ```
   Enter the new runtime password at the hidden prompt or load it securely as
   `PROOF_FIT_NEW_RUNTIME_PASSWORD`. The operator bootstrap refuses reuse,
   applies all numbered migrations in order, creates separate no-login owner
   and narrow runtime roles, and never prints credentials. It was exercised
   against disposable PostgreSQL; hosted provider role privileges/TLS must
   still be verified with the actual newly authorized project.
5. Provision individual, separately revocable reviewer tokens privately:
   ```sh
   python -m app.workspace_admin provision --tenant "Owner workspace" --name "Owner"
   ```
   This displays one 8-hour token locally. Do not paste into a public issue,
   commit, shared chat, URL, logs or persistent browser storage. Revoke using
   the documented local administrative command after the smoke test or when
   access is no longer desired.

## Vercel application

Create/import only the reviewed final public repository commit into the verified
Hobby team, with **no** automatic database injection or automatic unreviewed
deployment. Configure [Vercel Authentication for **All Deployments**](https://vercel.com/changelog/protect-production-deployments-for-free-on-every-plan)
(first release, including production domain) at no additional cost on all plans.
This protects the link itself while the application's own credentials and RLS
protect tenant data. Give the owner access, not broad public registration.
If the owner later explicitly chooses a public portfolio release, use a
separate reviewed policy and quota protection. Never share a mutable tenant
credential publicly.

- Configure a secret `PROOF_FIT_DATABASE_URL` containing **only** the
  `proof_fit_runtime` connection, with password, verified TLS and correct
  database/host. A direct or transaction-pooled URL can be used after real
  provider smoke verification. No admin DSN, no broad `DATABASE_URL` fallback,
  no frontend-prefixed secret. Don't reveal values after saving.
- Set `PROOF_FIT_HOSTED_ORIGIN=https://<exact-confirmed-production-host>`
  for Production. No path, wildcard, user info or port. On a protected preview
  with a separate dedicated test database, set
  `PROOF_FIT_HOSTED_USE_VERCEL_PREVIEW=1` (not the production origin);
  the policy derives this deployment's exact hostname only from Vercel's
  environment, never from incoming request headers.
- Keep all model paths and model API credentials absent. The first hosted
  profile is explicitly lexical-only; the runtime refuses configured local
  model weights until the hosted package resource use can be verified.
- The native FastAPI configuration builds Angular with npm's locked
  dependencies in `frontend/` and uses the Python workspace requirements.
  Browser binaries, tests, private local files and model caches are excluded
  from the deployment. The hosted package size and cold start must still be
  measured on a real protected deployment; no published link before verification.
- Configure the Hobby project's one free [WAF rate rule](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting)
  for the workspace API (e.g. fixed per-IP limit after measuring normal UI use),
  in addition to verified database-backed per-member admission when available.
  Verify real limit behavior with a small controlled burst, not traffic flooding.
- Stage and smoke-test the exact reviewed commit behind All Deployments
  authentication. Confirm unauthorized users cannot reach the protected
  deployment, correct owner login opens same-origin Angular assets, unauthenticated
  app token gets 401, valid test tenant can use real persistent ingestion/search,
  different tenant cannot read known IDs, invalid Host/Origin/forwarded metadata
  are denied, and no production token appears in network output or logs. Expire/
  revoke fixture credentials afterward. HTTP scope must be verified HTTPS;
  do not relax it if a platform proxy is misconfigured.
- Only after real end-to-end verification, publish the canonical protected
  link/approved production URL and optionally add a static Cloudflare redirect.
  A Cloudflare frontend without a working backend would be misleading. Never
  cache private API/auth responses, proxy arbitrary upstream URLs, or put
  credentials in a redirect.

For full local reproduction, see [HOSTING.md](HOSTING.md), including the
non-root Docker + real PostgreSQL container CI. Keep release evidence tied to
the tested commit and deployment status; Vercel quota exhaustion, account
permission failure or unverified endpoint remains a blocker, not success.

### Background indexing scope

The P7 embedding queue may record member-owned work, but the hosted configuration does not create or start a worker. Processing is explicit via the separately configured local CLI and pinned ONNX files. No hosted worker schedule or hosted queue execution has been verified. Apply the queue migration with the other numbered migrations before starting the revised app.
