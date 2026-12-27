-- Apply after 0001_workspace.sql in the same dedicated database.
CREATE TABLE proof_fit.source_document (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    created_by uuid NOT NULL,
    title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 120),
    source_url text NOT NULL CHECK (char_length(source_url) BETWEEN 1 AND 2048),
    source_version text NOT NULL CHECK (char_length(source_version) BETWEEN 1 AND 80),
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    chunk_count integer NOT NULL CHECK (chunk_count BETWEEN 1 AND 150),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    UNIQUE (tenant_id,id),
    FOREIGN KEY (tenant_id,created_by) REFERENCES proof_fit.member(tenant_id,id)
);
CREATE TABLE proof_fit.source_chunk (
    tenant_id uuid NOT NULL,
    document_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal BETWEEN 0 AND 149),
    start_offset integer NOT NULL CHECK (start_offset >= 0),
    end_offset integer NOT NULL CHECK (end_offset > start_offset),
    text text NOT NULL CHECK (char_length(text) = end_offset-start_offset AND char_length(text) <= 1000),
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    lexemes tsvector GENERATED ALWAYS AS (to_tsvector('simple',text)) STORED,
    PRIMARY KEY (tenant_id,document_id,ordinal),
    FOREIGN KEY (tenant_id,document_id) REFERENCES proof_fit.source_document(tenant_id,id)
);
CREATE INDEX source_chunk_lexemes ON proof_fit.source_chunk USING gin(lexemes);
CREATE INDEX source_document_tenant_version ON proof_fit.source_document(tenant_id,source_version,id);
ALTER TABLE proof_fit.source_document ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.source_document FORCE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.source_chunk ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.source_chunk FORCE ROW LEVEL SECURITY;
CREATE POLICY document_read ON proof_fit.source_document FOR SELECT TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true));
CREATE POLICY document_insert ON proof_fit.source_document FOR INSERT TO proof_fit_app
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true) AND created_by::text=current_setting('proof_fit.member_id',true));
CREATE POLICY chunk_read ON proof_fit.source_chunk FOR SELECT TO proof_fit_app
USING (tenant_id::text=current_setting('proof_fit.tenant_id',true));
CREATE POLICY chunk_insert ON proof_fit.source_chunk FOR INSERT TO proof_fit_app
WITH CHECK (tenant_id::text=current_setting('proof_fit.tenant_id',true));
GRANT SELECT,INSERT ON proof_fit.source_document,proof_fit.source_chunk TO proof_fit_app;
