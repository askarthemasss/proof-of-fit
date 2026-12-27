-- Private member opinions about saved assessments, never a verdict.
ALTER TABLE proof_fit.assessment ADD CONSTRAINT assessment_tenant_id_unique UNIQUE (tenant_id,id);
CREATE TABLE proof_fit.assessment_feedback (
    tenant_id uuid NOT NULL,
    member_id uuid NOT NULL,
    assessment_id uuid NOT NULL,
    rating text NOT NULL CHECK (rating IN ('helpful','not_helpful')),
    updated_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    PRIMARY KEY (tenant_id,member_id,assessment_id),
    FOREIGN KEY (tenant_id,member_id) REFERENCES proof_fit.member(tenant_id,id),
    FOREIGN KEY (tenant_id,assessment_id) REFERENCES proof_fit.assessment(tenant_id,id)
);
CREATE INDEX assessment_feedback_recent ON proof_fit.assessment_feedback(tenant_id,member_id,updated_at DESC,assessment_id);
ALTER TABLE proof_fit.assessment_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.assessment_feedback FORCE ROW LEVEL SECURITY;
CREATE POLICY feedback_member ON proof_fit.assessment_feedback FOR ALL TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true))
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND member_id::text=current_setting('proof_fit.member_id',true));
GRANT SELECT,INSERT,DELETE ON proof_fit.assessment_feedback TO proof_fit_app;
GRANT UPDATE (rating,updated_at) ON proof_fit.assessment_feedback TO proof_fit_app;
ALTER TABLE proof_fit.trace_event DROP CONSTRAINT trace_event_operation_check;
ALTER TABLE proof_fit.trace_event ADD CONSTRAINT trace_event_operation_check CHECK (operation IN
 ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','structured_attempt',
  'embedding_batch','rerank_batch','embedding_enqueue','embedding_cancel','embedding_worker','memory_save','memory_search','assessment_feedback'));
ALTER TABLE proof_fit.rate_limit DROP CONSTRAINT rate_limit_operation_check;
ALTER TABLE proof_fit.rate_limit ADD CONSTRAINT rate_limit_operation_check CHECK (operation IN
 ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','embedding_enqueue','embedding_cancel','memory_save','memory_search','assessment_feedback'));
