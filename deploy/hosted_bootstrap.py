"""Explicit operator-only bootstrap for a new, dedicated PostgreSQL database.

Not invoked at app startup, by Vercel, by a public HTTP endpoint, or by CI using
real accounts. Secrets come from private environment and hidden terminal input.
"""
import argparse
import getpass
import os
import re
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app.hosting_policy import canonical_https_origin

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = re.compile(r"[A-Za-z0-9_-]{32,128}\Z")


class BootstrapError(RuntimeError):
    pass


def private_admin_dsn(value: str) -> str:
    try:
        fields = conninfo_to_dict(value)
        if (
            fields.get("sslmode") != "verify-full" or not fields.get("host")
            or not fields.get("user") or not fields.get("password")
            or not fields.get("dbname") or fields.get("hostaddr")
            or fields.get("service") or fields.get("options")
        ):
            raise ValueError
        canonical_https_origin("https://" + fields["host"])
        return make_conninfo(value, gssencmode="disable", sslrootcert=fields.get("sslrootcert") or "system")
    except Exception:
        raise BootstrapError("Use a private administrative DSN for the dedicated database with verified TLS.") from None


def bootstrap(connection, runtime_password: str, migrations: Path = ROOT / "migrations") -> None:
    if not PASSWORD.fullmatch(runtime_password):
        raise BootstrapError("Provide a strong URL-safe runtime password (32–128 characters).")
    files = sorted(migrations.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    if not files or not files[0].name.startswith("0001_"):
        raise BootstrapError("Versioned schema migrations are unavailable.")
    with connection.transaction(), connection.cursor() as cur:
        # Refuse reuse or collision; no DROP/TRUNCATE/repair behavior.
        cur.execute("SELECT pg_advisory_xact_lock(534792023981)")
        cur.execute("""
            SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='proof_fit')
                OR EXISTS (SELECT 1 FROM pg_roles
                       WHERE rolname IN ('proof_fit_app','proof_fit_owner','proof_fit_runtime'))
                OR EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                   WHERE n.nspname NOT IN ('pg_catalog','information_schema')
                   AND n.nspname NOT LIKE 'pg\\_%' ESCAPE '\\'
                   AND c.relkind IN ('r','p','v','m','f'))
        """)
        if cur.fetchone()[0]:
            raise BootstrapError("Database or cluster is not empty/dedicated; refusing to modify it.")
        cur.execute("SELECT current_user,current_database()")
        admin, database = cur.fetchone()
        cur.execute("CREATE ROLE proof_fit_owner NOLOGIN NOSUPERUSER NOCREATEDB CREATEROLE NOBYPASSRLS")
        # PostgreSQL >=16 role creator may need explicit SET membership.
        cur.execute(sql.SQL("GRANT proof_fit_owner TO {} WITH INHERIT TRUE, SET TRUE").format(sql.Identifier(admin)))
        cur.execute(sql.SQL("GRANT CREATE ON DATABASE {} TO proof_fit_owner").format(sql.Identifier(database)))
        cur.execute("SET LOCAL ROLE proof_fit_owner")
        for migration in files:
            cur.execute(migration.read_text(encoding="utf-8"))
        cur.execute(sql.SQL("""
            CREATE ROLE proof_fit_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
                PASSWORD {}
        """).format(sql.Literal(runtime_password)))
        cur.execute("GRANT proof_fit_app TO proof_fit_runtime")
        cur.execute("RESET ROLE")
        cur.execute("ALTER ROLE proof_fit_owner NOCREATEROLE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-empty-dedicated-db", action="store_true")
    args = parser.parse_args()
    if not args.confirm_empty_dedicated_db:
        parser.error("Confirm the intended, newly created dedicated database first.")
    try:
        dsn = private_admin_dsn(os.environ.get("PROOF_FIT_ADMIN_DATABASE_URL", ""))
        # Operator may provide this via a private environment or hidden terminal
        # prompt. Do not print/password CLI arguments or include in source.
        password = os.environ.get("PROOF_FIT_NEW_RUNTIME_PASSWORD") or getpass.getpass("New runtime password: ")
        with psycopg.connect(dsn, connect_timeout=5) as connection:
            bootstrap(connection, password)
    except (psycopg.Error, BootstrapError, OSError):
        parser.exit(1, "Hosted bootstrap refused or failed; inspect the dedicated setup privately. No credentials displayed.\n")
    print("Dedicated schema initialized. Use only the proof_fit_runtime login for the web service. "
          "Provision an individual expiring token separately with app.workspace_admin.")


if __name__ == "__main__":
    main()
