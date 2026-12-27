-- Local bounded exact cosine corpus; no extension or network required.
CREATE TABLE proof_fit.source_embedding (
  tenant_id uuid NOT NULL,
  document_id uuid NOT NULL,
  ordinal integer NOT NULL,
  model_id text NOT NULL CHECK (char_length(model_id) BETWEEN 1 AND 120),
  vector real[] NOT NULL CHECK (array_ndims(vector)=1 AND cardinality(vector)=384 AND array_position(vector,NULL) IS NULL),
  PRIMARY KEY (tenant_id,document_id,ordinal,model_id),
  FOREIGN KEY (tenant_id,document_id,ordinal) REFERENCES proof_fit.source_chunk(tenant_id,document_id,ordinal)
);
ALTER TABLE proof_fit.source_embedding ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.source_embedding FORCE ROW LEVEL SECURITY;
CREATE POLICY embedding_read ON proof_fit.source_embedding FOR SELECT TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true));
CREATE POLICY embedding_insert ON proof_fit.source_embedding FOR INSERT TO proof_fit_app
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true));
GRANT SELECT,INSERT ON proof_fit.source_embedding TO proof_fit_app;
