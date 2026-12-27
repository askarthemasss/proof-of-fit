-- Dedicated Proof-of-Fit database; apply after the workspace/retrieval migrations.
-- Agent runs and notes are scoped to BOTH authenticated tenant and member.
CREATE TABLE proof_fit.agent_run (
    tenant_id uuid NOT NULL,
    member_id uuid NOT NULL,
    id uuid NOT NULL,
    request_sha256 text NOT NULL CHECK (request_sha256 ~ '^[0-9a-f]{64}$'),
    source_version text NOT NULL CHECK (char_length(source_version) BETWEEN 1 AND 80),
    state text NOT NULL CHECK (state IN ('planning','awaiting_approval','no_match','failed','saved')),
    citations jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(citations)='array' AND jsonb_array_length(citations)<=3),
    trace jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(trace)='array' AND jsonb_array_length(trace)<=3),
    effect_sha256 text CHECK (effect_sha256 ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    approval_expires_at timestamptz NOT NULL DEFAULT statement_timestamp()+interval '15 minutes',
    PRIMARY KEY (tenant_id,member_id,id),
    FOREIGN KEY (tenant_id,member_id) REFERENCES proof_fit.member(tenant_id,id),
    CHECK ((state IN ('awaiting_approval','saved'))=(effect_sha256 IS NOT NULL))
);
CREATE INDEX agent_run_recent ON proof_fit.agent_run(tenant_id,member_id,created_at DESC,id);
CREATE TABLE proof_fit.agent_note (
    tenant_id uuid NOT NULL,
    member_id uuid NOT NULL,
    run_id uuid NOT NULL,
    effect_sha256 text NOT NULL CHECK (effect_sha256 ~ '^[0-9a-f]{64}$'),
    citations jsonb NOT NULL CHECK (jsonb_typeof(citations)='array' AND jsonb_array_length(citations) BETWEEN 1 AND 3),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    PRIMARY KEY (tenant_id,member_id,run_id),
    FOREIGN KEY (tenant_id,member_id,run_id) REFERENCES proof_fit.agent_run(tenant_id,member_id,id)
);
ALTER TABLE proof_fit.agent_run ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.agent_run FORCE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.agent_note ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.agent_note FORCE ROW LEVEL SECURITY;
CREATE POLICY agent_run_member ON proof_fit.agent_run FOR ALL TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true)
   AND member_id::text=current_setting('proof_fit.member_id',true))
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true)
   AND member_id::text=current_setting('proof_fit.member_id',true));
CREATE POLICY agent_note_member ON proof_fit.agent_note FOR ALL TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true)
   AND member_id::text=current_setting('proof_fit.member_id',true))
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true)
   AND member_id::text=current_setting('proof_fit.member_id',true));
GRANT SELECT,INSERT ON proof_fit.agent_run,proof_fit.agent_note TO proof_fit_app;
GRANT UPDATE(state,citations,trace,effect_sha256) ON proof_fit.agent_run TO proof_fit_app;
