-- Run against a dedicated disposable database using its migration-owner role.
-- The API login must be a member of proof_fit_app; never use the owner to serve requests.
CREATE ROLE proof_fit_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE SCHEMA proof_fit;
REVOKE ALL ON SCHEMA proof_fit FROM PUBLIC;
GRANT USAGE ON SCHEMA proof_fit TO proof_fit_app;

CREATE TABLE proof_fit.tenant (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 100)
);
CREATE TABLE proof_fit.member (
    tenant_id uuid NOT NULL REFERENCES proof_fit.tenant(id),
    id uuid NOT NULL,
    display_name text NOT NULL CHECK (char_length(display_name) BETWEEN 1 AND 100),
    PRIMARY KEY (tenant_id,id)
);
CREATE TABLE proof_fit.access_token (
    digest bytea PRIMARY KEY CHECK (octet_length(digest) = 32),
    tenant_id uuid NOT NULL,
    member_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    FOREIGN KEY (tenant_id,member_id) REFERENCES proof_fit.member(tenant_id,id)
);
-- Narrow credential lookup. No direct runtime access to token digests.
CREATE FUNCTION proof_fit.authenticate(p_digest bytea)
RETURNS TABLE (tenant_id uuid, member_id uuid, tenant_name text, display_name text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, proof_fit AS $$
    SELECT a.tenant_id, a.member_id, t.name, m.display_name
    FROM proof_fit.access_token a
    JOIN proof_fit.tenant t ON t.id = a.tenant_id
    JOIN proof_fit.member m ON m.tenant_id = a.tenant_id AND m.id = a.member_id
    WHERE a.digest = p_digest AND a.revoked_at IS NULL AND a.expires_at > statement_timestamp()
$$;
REVOKE ALL ON FUNCTION proof_fit.authenticate(bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION proof_fit.authenticate(bytea) TO proof_fit_app;

CREATE TABLE proof_fit.assessment (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    created_by uuid NOT NULL,
    label text NOT NULL CHECK (char_length(label) BETWEEN 1 AND 100),
    version text NOT NULL CHECK (version IN ('1.23.8','1.24.6')),
    scenario_id text,
    evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence) = 'object'),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    FOREIGN KEY (tenant_id,created_by) REFERENCES proof_fit.member(tenant_id,id)
);
CREATE INDEX assessment_tenant_recent ON proof_fit.assessment(tenant_id,created_at DESC,id);
ALTER TABLE proof_fit.assessment ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof_fit.assessment FORCE ROW LEVEL SECURITY;
CREATE POLICY assessment_read ON proof_fit.assessment FOR SELECT TO proof_fit_app
USING (tenant_id::text = current_setting('proof_fit.tenant_id',true));
CREATE POLICY assessment_insert ON proof_fit.assessment FOR INSERT TO proof_fit_app
WITH CHECK (
 tenant_id::text = current_setting('proof_fit.tenant_id',true) AND
 created_by::text = current_setting('proof_fit.member_id',true)
);
GRANT SELECT, INSERT ON proof_fit.assessment TO proof_fit_app;
