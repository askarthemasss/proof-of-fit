#!/bin/sh
# Official postgres image invokes this only for a new volume.
set -eu
psql --no-psqlrc -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE proof_fit_owner NOLOGIN NOSUPERUSER NOCREATEDB CREATEROLE NOBYPASSRLS;
GRANT CREATE ON DATABASE proof_fit TO proof_fit_owner;
SQL
for migration in /migrations/*.sql; do
    psql --no-psqlrc --single-transaction -v ON_ERROR_STOP=1 \
      --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
      -c 'SET LOCAL ROLE proof_fit_owner' -f "$migration"
done
# Separate runtime login, no ownership or administrator membership.
# psql reads a local environment variable (never a command-line password).
export PROOF_FIT_NEW_DB_PASSWORD="$(cat /run/secrets/db_runtime_password)"
psql --no-psqlrc -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv runtime_password PROOF_FIT_NEW_DB_PASSWORD
CREATE ROLE proof_fit_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
 PASSWORD :'runtime_password';
GRANT proof_fit_app TO proof_fit_runtime;
ALTER ROLE proof_fit_owner NOCREATEROLE;
SQL
unset PROOF_FIT_NEW_DB_PASSWORD
