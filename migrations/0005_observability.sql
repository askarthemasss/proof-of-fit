-- Append-only, member-scoped execution metadata. Never store prompts, raw document
-- text, tool arguments/results, access tokens, or exception messages here.
CREATE TABLE proof_fit.trace_event (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    member_id uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','structured_attempt','embedding_batch','rerank_batch')),
    model_version text CHECK (model_version ~ '^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,95}$'),
    prompt_version text CHECK (prompt_version ~ '^[a-zA-Z0-9][a-zA-Z0-9_.+-]{0,95}$'),
    status text NOT NULL CHECK (status IN ('ok','rejected','error')),
    error_code text CHECK (error_code IN ('invalid_input','not_allowed','not_found','conflict','unavailable','internal_error','invalid_output','timeout','adapter_error','rate_limited')),
    duration_ms double precision NOT NULL CHECK (duration_ms >= 0 AND duration_ms <= 86400000),
    input_tokens bigint CHECK (input_tokens >= 0 AND input_tokens <= 1000000000),
    output_tokens bigint CHECK (output_tokens >= 0 AND output_tokens <= 1000000000),
    cost_usd numeric(20,8) CHECK (cost_usd >= 0 AND cost_usd <> 'NaN'::numeric),
    cost_provenance text NOT NULL CHECK (cost_provenance IN ('unmeasured','no_provider_charge','provider_reported')),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    CHECK ((status='ok' AND error_code IS NULL) OR (status<>'ok' AND error_code IS NOT NULL)),
    CHECK ((cost_provenance='unmeasured' AND cost_usd IS NULL) OR
           (cost_provenance='no_provider_charge' AND cost_usd=0) OR
           (cost_provenance='provider_reported' AND cost_usd IS NOT NULL)),
    FOREIGN KEY (tenant_id,member_id) REFERENCES proof_fit.member(tenant_id,id)
);
CREATE INDEX trace_event_member_recent ON proof_fit.trace_event(tenant_id,member_id,created_at DESC,id);
ALTER TABLE proof_fit.trace_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.trace_event FORCE ROW LEVEL SECURITY;
CREATE POLICY trace_read ON proof_fit.trace_event FOR SELECT TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
CREATE POLICY trace_append ON proof_fit.trace_event FOR INSERT TO proof_fit_app
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
GRANT SELECT,INSERT ON proof_fit.trace_event TO proof_fit_app;

-- One mutable current-window counter per member and operation (not a growing
-- history of rate buckets). Atomic admission, including concurrent processes.
CREATE TABLE proof_fit.rate_limit (
    tenant_id uuid NOT NULL,
    member_id uuid NOT NULL,
    operation text NOT NULL CHECK (operation IN ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve')),
    bucket_start timestamptz NOT NULL,
    hits integer NOT NULL CHECK (hits BETWEEN 1 AND 60),
    PRIMARY KEY (tenant_id,member_id,operation),
    FOREIGN KEY (tenant_id,member_id) REFERENCES proof_fit.member(tenant_id,id)
);
ALTER TABLE proof_fit.rate_limit ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.rate_limit FORCE ROW LEVEL SECURITY;
CREATE POLICY rate_read ON proof_fit.rate_limit FOR SELECT TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
CREATE POLICY rate_insert ON proof_fit.rate_limit FOR INSERT TO proof_fit_app
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
CREATE POLICY rate_update ON proof_fit.rate_limit FOR UPDATE TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true))
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
GRANT SELECT,INSERT ON proof_fit.rate_limit TO proof_fit_app;
GRANT UPDATE(bucket_start,hits) ON proof_fit.rate_limit TO proof_fit_app;
