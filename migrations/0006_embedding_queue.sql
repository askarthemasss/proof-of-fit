-- Local scoped queue; no cross-tenant worker access or external write effect.
CREATE TABLE proof_fit.embedding_job (
  tenant_id uuid NOT NULL,
  member_id uuid NOT NULL,
  id uuid NOT NULL,
  document_id uuid NOT NULL,
  model_id text NOT NULL CHECK (char_length(model_id) BETWEEN 1 AND 120),
  state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','succeeded','failed','cancelled')),
  attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
  lease_id uuid,
  lease_expires_at timestamptz,
  error_code text CHECK (error_code IN ('lease_expired','model_unavailable','storage_error','unexpected_error')),
  embedded_chunks integer CHECK (embedded_chunks BETWEEN 1 AND 150),
  created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
  updated_at timestamptz NOT NULL DEFAULT statement_timestamp(),
  PRIMARY KEY (tenant_id,member_id,id),
  FOREIGN KEY (tenant_id,member_id) REFERENCES proof_fit.member(tenant_id,id),
  FOREIGN KEY (tenant_id,document_id) REFERENCES proof_fit.source_document(tenant_id,id),
  CHECK ((state='running')=(lease_id IS NOT NULL AND lease_expires_at IS NOT NULL)),
  CHECK ((lease_id IS NULL)=(lease_expires_at IS NULL)),
  CHECK ((state='succeeded')=(embedded_chunks IS NOT NULL))
);
CREATE INDEX embedding_job_member_recent ON proof_fit.embedding_job(tenant_id,member_id,created_at DESC,id);
CREATE INDEX embedding_job_member_pending ON proof_fit.embedding_job(tenant_id,member_id,created_at,id)
  WHERE state IN ('queued','running');
CREATE TABLE proof_fit.embedding_attempt (
  tenant_id uuid NOT NULL,
  member_id uuid NOT NULL,
  job_id uuid NOT NULL,
  attempt integer NOT NULL CHECK (attempt BETWEEN 1 AND 3),
  state text NOT NULL CHECK (state IN ('running','succeeded','failed','expired')),
  started_at timestamptz NOT NULL DEFAULT statement_timestamp(),
  finished_at timestamptz,
  error_code text CHECK (error_code IN ('lease_expired','model_unavailable','storage_error','unexpected_error')),
  PRIMARY KEY (tenant_id,member_id,job_id,attempt),
  FOREIGN KEY (tenant_id,member_id,job_id) REFERENCES proof_fit.embedding_job(tenant_id,member_id,id),
  CHECK ((state='running')=(finished_at IS NULL))
);
ALTER TABLE proof_fit.embedding_job ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.embedding_job FORCE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.embedding_attempt ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.embedding_attempt FORCE ROW LEVEL SECURITY;
CREATE POLICY embedding_job_member ON proof_fit.embedding_job FOR ALL TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true))
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
CREATE POLICY embedding_attempt_member ON proof_fit.embedding_attempt FOR ALL TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true))
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
GRANT SELECT,INSERT ON proof_fit.embedding_job,proof_fit.embedding_attempt TO proof_fit_app;
GRANT UPDATE(state,attempts,lease_id,lease_expires_at,error_code,embedded_chunks,updated_at) ON proof_fit.embedding_job TO proof_fit_app;
GRANT UPDATE(state,finished_at,error_code) ON proof_fit.embedding_attempt TO proof_fit_app;

-- P5 operation allowlists: keep prior observations/admission counters valid.
ALTER TABLE proof_fit.trace_event DROP CONSTRAINT trace_event_operation_check;
ALTER TABLE proof_fit.trace_event ADD CONSTRAINT trace_event_operation_check CHECK
 (operation IN ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','structured_attempt','embedding_batch','rerank_batch','embedding_enqueue','embedding_cancel','embedding_worker'));
ALTER TABLE proof_fit.rate_limit DROP CONSTRAINT rate_limit_operation_check;
ALTER TABLE proof_fit.rate_limit ADD CONSTRAINT rate_limit_operation_check CHECK
 (operation IN ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','embedding_enqueue','embedding_cancel'));
