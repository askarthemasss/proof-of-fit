"""Database-backed per-member fixed-window admission. No process-local counter."""
from types import MappingProxyType

from .observability import Operation

LIMITS_PER_MINUTE=MappingProxyType({
    Operation.CORPUS_INGEST:12,
    Operation.CORPUS_SEARCH:60,
    Operation.DOCUMENT_EMBED:4,
    Operation.AGENT_RUN:20,
    Operation.AGENT_APPROVE:30,
    Operation.ASSESSMENT_CREATE:20,
    Operation.ASSESSMENT_FEEDBACK:20,
    Operation.MEMORY_SAVE:12,
    Operation.MEMORY_SEARCH:20,
    Operation.EMBEDDING_ENQUEUE:30,
    Operation.EMBEDDING_CANCEL:30,
})

def verify_rate_table(cursor):
    cursor.execute("""SELECT c.relrowsecurity AND c.relforcerowsecurity
        AND NOT pg_has_role(current_user,c.relowner,'MEMBER')
        AND has_table_privilege(current_user,c.oid,'SELECT')
        AND has_table_privilege(current_user,c.oid,'INSERT')
        AND has_column_privilege(current_user,c.oid,'bucket_start','UPDATE')
        AND has_column_privilege(current_user,c.oid,'hits','UPDATE')
        AND NOT has_table_privilege(current_user,c.oid,'DELETE,TRUNCATE')
        AND NOT has_column_privilege(current_user,c.oid,'tenant_id','UPDATE')
        AND NOT has_column_privilege(current_user,c.oid,'member_id','UPDATE')
        AND NOT has_column_privilege(current_user,c.oid,'operation','UPDATE') AS safe
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='proof_fit' AND c.relname='rate_limit'""")
    row=cursor.fetchone()
    if not row or not row["safe"]:
        raise RuntimeError("Apply rate-control migration with forced RLS and narrow runtime privileges.")

def reserve_operation(cursor,principal,operation: Operation) -> bool:
    """Reserve one action in current DB clock minute; atomically fail when full."""
    maximum=LIMITS_PER_MINUTE.get(operation)
    if maximum is None:
        raise ValueError("No admission budget registered")
    cursor.execute("""INSERT INTO proof_fit.rate_limit AS r
        (tenant_id,member_id,operation,bucket_start,hits)
        VALUES (%s,%s,%s,date_trunc('minute',statement_timestamp()),1)
        ON CONFLICT (tenant_id,member_id,operation) DO UPDATE SET
            bucket_start=excluded.bucket_start,
            hits=CASE WHEN r.bucket_start<excluded.bucket_start THEN 1 ELSE r.hits+1 END
        WHERE r.bucket_start<excluded.bucket_start OR
             (r.bucket_start=excluded.bucket_start AND r.hits<%s)
        RETURNING hits""",
        (principal["tenant_id"],principal["member_id"],operation.value,maximum))
    return cursor.fetchone() is not None
