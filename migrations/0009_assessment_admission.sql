-- Extend metadata-only admission and tracing to persisted assessment writes.
ALTER TABLE proof_fit.trace_event DROP CONSTRAINT trace_event_operation_check;
ALTER TABLE proof_fit.trace_event ADD CONSTRAINT trace_event_operation_check CHECK (operation IN
 ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','structured_attempt',
  'embedding_batch','rerank_batch','embedding_enqueue','embedding_cancel','embedding_worker','memory_save','memory_search','assessment_feedback','assessment_create'));
ALTER TABLE proof_fit.rate_limit DROP CONSTRAINT rate_limit_operation_check;
ALTER TABLE proof_fit.rate_limit ADD CONSTRAINT rate_limit_operation_check CHECK (operation IN
 ('corpus_ingest','corpus_search','document_embed','agent_run','agent_approve','embedding_enqueue','embedding_cancel','memory_save','memory_search','assessment_feedback','assessment_create'));
