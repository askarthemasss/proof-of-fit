"""Scoped PostgreSQL workspace, separate from the read-only public fixture viewer."""
from contextlib import contextmanager
import hashlib
import re
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")

class AuthenticationError(Exception):
    pass

class WorkspaceStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=5)

    def validate_role(self):
        with self.connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT r.rolsuper, r.rolbypassrls,
                      pg_has_role(current_user, 'proof_fit_app', 'MEMBER') AS app_member,
                      pg_has_role(current_user, c.relowner, 'MEMBER') AS owner_member,
                      c.relrowsecurity, c.relforcerowsecurity,
                      has_table_privilege(current_user, 'proof_fit.access_token','SELECT') AS token_read
                    FROM pg_roles r CROSS JOIN pg_class c
                    WHERE r.rolname = current_user
                    AND c.oid = 'proof_fit.assessment'::regclass
                """)
                row = cursor.fetchone()
                if not row or row["rolsuper"] or row["rolbypassrls"] or not row["app_member"] or row["owner_member"] or row["token_read"] or not row["relrowsecurity"] or not row["relforcerowsecurity"]:
                    raise RuntimeError("Use a non-owner, non-superuser API database login with RLS and narrow auth permissions.")
                cursor.execute("""
                    SELECT count(*) AS protected FROM pg_class c
                    JOIN pg_namespace n ON c.relnamespace=n.oid
                    WHERE n.nspname='proof_fit' AND c.relname IN ('source_document','source_chunk','source_embedding')
                    AND c.relrowsecurity AND c.relforcerowsecurity
                    AND NOT pg_has_role(current_user,c.relowner,'MEMBER')
                """)
                if cursor.fetchone()["protected"] != 3:
                    raise RuntimeError("Apply the retrieval migration with forced RLS and use a non-owner API runtime role.")
                from .observability import verify_trace_table
                from .rate_control import verify_rate_table
                verify_trace_table(cursor)
                verify_rate_table(cursor)
                from .assessment_feedback import verify_feedback_table
                verify_feedback_table(cursor)

    @contextmanager
    def scoped(self, token: str):
        if not TOKEN_RE.fullmatch(token):
            raise AuthenticationError
        digest = hashlib.sha256(token.encode("ascii")).digest()
        with self.connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT * FROM proof_fit.authenticate(%s)", (digest,))
                principal = cursor.fetchone()
                if not principal:
                    raise AuthenticationError
                cursor.execute("SELECT set_config('proof_fit.tenant_id',%s,true), set_config('proof_fit.member_id',%s,true)",
                               (str(principal["tenant_id"]), str(principal["member_id"])))
                yield cursor, principal

    @staticmethod
    def list_assessments(cursor):
        cursor.execute("""SELECT id,label,version,scenario_id,created_at
            FROM proof_fit.assessment ORDER BY created_at DESC,id LIMIT 100""")
        return cursor.fetchall()

    @staticmethod
    def get_assessment(cursor, assessment_id: UUID):
        cursor.execute("""SELECT id,label,version,scenario_id,created_at,evidence
            FROM proof_fit.assessment WHERE id=%s""", (assessment_id,))
        return cursor.fetchone()

    @staticmethod
    def create_assessment(cursor, principal, label, version, scenario_id, matrix):
        identifier = uuid4()
        cursor.execute("""INSERT INTO proof_fit.assessment
            (id,tenant_id,created_by,label,version,scenario_id,evidence)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (identifier, principal["tenant_id"], principal["member_id"], label, version,
             scenario_id, Jsonb(matrix)))
        return WorkspaceStore.get_assessment(cursor, identifier)
