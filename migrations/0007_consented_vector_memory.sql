-- Explicit member-authored memory, distinct from short-lived agent run context.
CREATE TABLE proof_fit.evidence_memory (
    tenant_id uuid NOT NULL,
    member_id uuid NOT NULL,
    id uuid NOT NULL,
    summary text NOT NULL CHECK (char_length(summary) BETWEEN 1 AND 600 AND octet_length(summary)<=1200),
    summary_sha256 text NOT NULL CHECK (summary_sha256 ~ '^[0-9a-f]{64}$'),
    document_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal BETWEEN 0 AND 149),
    model_id text NOT NULL CHECK (char_length(model_id) BETWEEN 1 AND 120),
    vector real[] NOT NULL CHECK (array_ndims(vector)=1 AND cardinality(vector)=384 AND array_position(vector,NULL) IS NULL),
    consent_version text NOT NULL CHECK (consent_version='member_manual_summary_v1'),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    PRIMARY KEY (tenant_id,member_id,id),
    FOREIGN KEY (tenant_id,member_id) REFERENCES proof_fit.member(tenant_id,id),
    FOREIGN KEY (tenant_id,document_id,ordinal) REFERENCES proof_fit.source_chunk(tenant_id,document_id,ordinal)
);
CREATE INDEX evidence_memory_recent ON proof_fit.evidence_memory(tenant_id,member_id,created_at DESC,id);
ALTER TABLE proof_fit.evidence_memory ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.evidence_memory FORCE ROW LEVEL SECURITY;
CREATE POLICY memory_member ON proof_fit.evidence_memory FOR ALL TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true))
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
GRANT SELECT,INSERT,DELETE ON proof_fit.evidence_memory TO proof_fit_app;

-- Extend existing metadata-only operation/admission domains. P7 worker operation
-- names are retained so the integrated migration does not remove earlier budgets.
ALTER TABLE proof_fit.trace_event DROP CONSTRAINT trace_event_operation_check;
ALTER TABLE proof_fit.trace_event ADD CONSTRAINT trace_event_operation_check CHECK (operation IN
 ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','structured_attempt',
  'embedding_batch','rerank_batch','embedding_enqueue','embedding_cancel','embedding_worker','memory_save','memory_search'));
ALTER TABLE proof_fit.rate_limit DROP CONSTRAINT rate_limit_operation_check;
ALTER TABLE proof_fit.rate_limit ADD CONSTRAINT rate_limit_operation_check CHECK (operation IN
 ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','embedding_enqueue','embedding_cancel','memory_save','memory_search'));
