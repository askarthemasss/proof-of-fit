"""Durable member-scoped queue for local document embeddings."""
from uuid import uuid4

from .retrieval import get_document
from .semantic_models import MODEL_ID, ModelUnavailable
from .semantic_retrieval import index_document

MAX_ATTEMPTS = 3
MAX_PENDING = 20
LEASE_SECONDS = 120

_FIELDS = "id,document_id,model_id,state,attempts,error_code,embedded_chunks,created_at,updated_at,lease_expires_at"


class UnknownDocument(Exception):
    pass


class QueueConflict(Exception):
    pass


def validate_queue_role(store):
    with store.connect() as connection, connection.cursor() as cursor:
        cursor.execute("""
            SELECT count(*) AS protected FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
            WHERE n.nspname='proof_fit' AND c.relname IN ('embedding_job','embedding_attempt')
              AND c.relrowsecurity AND c.relforcerowsecurity
              AND NOT pg_has_role(current_user,c.relowner,'MEMBER')
              AND has_table_privilege(current_user,c.oid,'SELECT')
              AND has_table_privilege(current_user,c.oid,'INSERT')
              AND NOT has_table_privilege(current_user,c.oid,'DELETE,TRUNCATE')
              AND NOT has_column_privilege(current_user,c.oid,'tenant_id','UPDATE')
              AND NOT has_column_privilege(current_user,c.oid,'member_id','UPDATE')
        """)
        if cursor.fetchone()["protected"] != 2:
            raise RuntimeError("Apply the embedding queue migration with forced RLS and use a non-owner API runtime role.")


def get_job(cursor, job_id):
    # Fetch the state and its history from one MVCC snapshot. A claim or
    # completion between two READ COMMITTED statements could otherwise pair
    # an older job state with a newer attempt history.
    cursor.execute(f"""SELECT {_FIELDS},COALESCE((
        SELECT jsonb_agg(jsonb_build_object('attempt',a.attempt,'state',a.state,
            'started_at',a.started_at,'finished_at',a.finished_at,'error_code',a.error_code)
            ORDER BY a.attempt)
        FROM proof_fit.embedding_attempt a WHERE a.tenant_id=j.tenant_id
          AND a.member_id=j.member_id AND a.job_id=j.id), '[]'::jsonb) AS history
        FROM proof_fit.embedding_job j WHERE j.id=%s""", (job_id,))
    return cursor.fetchone()


def list_jobs(cursor):
    cursor.execute(f"SELECT {_FIELDS} FROM proof_fit.embedding_job ORDER BY created_at DESC,id LIMIT 100")
    return cursor.fetchall()


def enqueue(cursor, principal, job_id, document_id):
    # Serialize one member's capacity/idempotency checks, never trust IDs from body for scope.
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                   (f"embedding/{principal['tenant_id']}/{principal['member_id']}",))
    previous = get_job(cursor, job_id)
    if previous:
        if previous["document_id"] != document_id or previous["model_id"] != MODEL_ID:
            raise QueueConflict
        return previous
    if get_document(cursor, document_id) is None:
        raise UnknownDocument
    cursor.execute("SELECT count(*) AS n FROM proof_fit.embedding_job WHERE state IN ('queued','running')")
    if cursor.fetchone()["n"] >= MAX_PENDING:
        raise QueueConflict
    cursor.execute("""INSERT INTO proof_fit.embedding_job(tenant_id,member_id,id,document_id,model_id)
        VALUES (%s,%s,%s,%s,%s)""", (principal["tenant_id"],principal["member_id"],job_id,document_id,MODEL_ID))
    return get_job(cursor, job_id)


def cancel(cursor, job_id):
    cursor.execute("""UPDATE proof_fit.embedding_job SET state='cancelled',updated_at=statement_timestamp()
        WHERE id=%s AND state='queued'""", (job_id,))
    row = get_job(cursor, job_id)
    if row and row["state"] != "cancelled":
        raise QueueConflict
    return row


def _close_attempt(cursor, job_id, attempt, state, code=None):
    cursor.execute("""UPDATE proof_fit.embedding_attempt SET state=%s,error_code=%s,finished_at=statement_timestamp()
        WHERE job_id=%s AND attempt=%s AND state='running'""", (state,code,job_id,attempt))
    if cursor.rowcount != 1:
        raise RuntimeError("Missing running attempt")


def claim(cursor, principal):
    # A dead worker leaves a committed lease. No mutable external effect is performed.
    # Reconcile expired attempts and allow at most three claims per job.
    for _ in range(MAX_PENDING):
        cursor.execute("""SELECT id,document_id,model_id,state,attempts FROM proof_fit.embedding_job
            WHERE model_id=%s AND (state='queued' OR (state='running' AND lease_expires_at<=statement_timestamp()))
            ORDER BY created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED""", (MODEL_ID,))
        row = cursor.fetchone()
        if row is None:
            return None
        if row["state"] == "running":
            _close_attempt(cursor,row["id"],row["attempts"],"expired","lease_expired")
            if row["attempts"] >= MAX_ATTEMPTS:
                cursor.execute("""UPDATE proof_fit.embedding_job SET state='failed',lease_id=NULL,lease_expires_at=NULL,
                    error_code='lease_expired',updated_at=statement_timestamp() WHERE id=%s""", (row["id"],))
                continue
        lease = uuid4()
        cursor.execute("""UPDATE proof_fit.embedding_job SET state='running',attempts=attempts+1,
            lease_id=%s,lease_expires_at=statement_timestamp()+make_interval(secs=>%s),
            error_code=NULL,updated_at=statement_timestamp() WHERE id=%s RETURNING attempts""",
                       (lease,LEASE_SECONDS,row["id"]))
        attempt = cursor.fetchone()["attempts"]
        cursor.execute("""INSERT INTO proof_fit.embedding_attempt(tenant_id,member_id,job_id,attempt,state)
            VALUES (%s,%s,%s,%s,'running')""", (principal["tenant_id"],principal["member_id"],row["id"],attempt))
        return {"id":row["id"],"lease_id":lease,"attempt":attempt}
    return None


def _owned_lock(cursor, ticket):
    cursor.execute("""SELECT id,document_id,model_id,attempts FROM proof_fit.embedding_job
        WHERE id=%s AND state='running' AND lease_id=%s AND attempts=%s
          AND lease_expires_at>clock_timestamp() FOR UPDATE""",
                   (ticket["id"],ticket["lease_id"],ticket["attempt"]))
    return cursor.fetchone()


def execute_claim(cursor, principal, ticket, models):
    # Lock and validate fencing token before the work. A concurrent reclaim skips this
    # row until commit. If the process dies, BOTH embeddings and outcome roll back.
    row = _owned_lock(cursor,ticket)
    if row is None:
        return False
    if row["model_id"] != MODEL_ID:
        raise ModelUnavailable("Unsupported pinned embedding model")
    count = index_document(cursor,principal,row["document_id"],models)
    if not 1<=count<=150:
        raise ModelUnavailable("Invalid document embedding count")
    _close_attempt(cursor,row["id"],row["attempts"],"succeeded")
    cursor.execute("""UPDATE proof_fit.embedding_job SET state='succeeded',embedded_chunks=%s,
        lease_id=NULL,lease_expires_at=NULL,error_code=NULL,updated_at=clock_timestamp() WHERE id=%s""",
                   (count,row["id"]))
    return True


def fail_claim(cursor, ticket, code):
    row = _owned_lock(cursor,ticket)
    if row is None:
        return False
    _close_attempt(cursor,row["id"],row["attempts"],"failed",code)
    state = "failed" if row["attempts"]>=MAX_ATTEMPTS else "queued"
    cursor.execute("""UPDATE proof_fit.embedding_job SET state=%s,error_code=%s,
        lease_id=NULL,lease_expires_at=NULL,updated_at=clock_timestamp() WHERE id=%s""",
                   (state,code,row["id"]))
    return True
