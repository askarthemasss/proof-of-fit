"""Member-authored usefulness feedback; no model call or evidence mutation."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from .workspace_api import Strict, authorized, bounded_json

router = APIRouter(prefix="/api/workspace")
Rating = Literal["helpful", "not_helpful"]
MAX_SUMMARY = 100

class FeedbackInput(Strict):
    rating: Rating | None

class FeedbackView(Strict):
    rating: Rating | None
    updated_at: datetime | None
    helpful: int
    not_helpful: int
    truncated: bool

def verify_feedback_table(cursor):
    cursor.execute("""SELECT c.relrowsecurity AND c.relforcerowsecurity
            AND NOT pg_has_role(current_user,c.relowner,'MEMBER')
            AND has_table_privilege(current_user,c.oid,'SELECT')
            AND has_table_privilege(current_user,c.oid,'INSERT')
            AND has_table_privilege(current_user,c.oid,'DELETE')
            AND has_column_privilege(current_user,c.oid,'rating','UPDATE')
            AND has_column_privilege(current_user,c.oid,'updated_at','UPDATE')
            AND NOT has_column_privilege(current_user,c.oid,'tenant_id','UPDATE')
            AND NOT has_column_privilege(current_user,c.oid,'member_id','UPDATE')
            AND NOT has_column_privilege(current_user,c.oid,'assessment_id','UPDATE')
            AND NOT has_table_privilege(current_user,c.oid,'TRUNCATE') AS safe
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname='proof_fit' AND c.relname='assessment_feedback'""")
    row=cursor.fetchone()
    if not row or not row["safe"]:
        raise RuntimeError("Apply feedback migration with forced member RLS and narrow runtime privileges.")

def ensure_assessment(cursor, assessment_id):
    cursor.execute("SELECT id FROM proof_fit.assessment WHERE id=%s", (assessment_id,))
    if cursor.fetchone() is None:
        raise HTTPException(404,"Unknown assessment")

def load_feedback(cursor, assessment_id):
    # One SQL statement gives the requested rating and recent counts from the
    # same read snapshot, even when another browser updates a different vote.
    cursor.execute("""WITH current_vote AS (
        SELECT rating,updated_at FROM proof_fit.assessment_feedback WHERE assessment_id=%s
    ), recent AS (
        SELECT rating,updated_at,assessment_id FROM proof_fit.assessment_feedback
        ORDER BY updated_at DESC, assessment_id LIMIT %s
    ), counted AS (
        SELECT rating,row_number() OVER (ORDER BY updated_at DESC, assessment_id) AS ordinal FROM recent
    )
    SELECT (SELECT rating FROM current_vote) AS rating,
           (SELECT updated_at FROM current_vote) AS updated_at,
           count(*) FILTER (WHERE rating='helpful' AND ordinal<=%s) AS helpful,
           count(*) FILTER (WHERE rating='not_helpful' AND ordinal<=%s) AS not_helpful,
           count(*)>%s AS truncated
    FROM counted""", (assessment_id,MAX_SUMMARY+1,MAX_SUMMARY,MAX_SUMMARY,MAX_SUMMARY))
    return FeedbackView(**cursor.fetchone())

@router.get("/assessments/{assessment_id}/feedback", response_model=FeedbackView)
def get_feedback(request: Request, assessment_id: UUID):
    with authorized(request) as (_,cursor,_):
        ensure_assessment(cursor,assessment_id)
        return load_feedback(cursor,assessment_id)

def persist_feedback(request,assessment_id,body):
    with authorized(request) as (_,cursor,principal):
        ensure_assessment(cursor,assessment_id)
        if body.rating is None:
            cursor.execute("DELETE FROM proof_fit.assessment_feedback WHERE assessment_id=%s",(assessment_id,))
        else:
            cursor.execute("""INSERT INTO proof_fit.assessment_feedback AS f
                (tenant_id,member_id,assessment_id,rating) VALUES (%s,%s,%s,%s)
                ON CONFLICT (tenant_id,member_id,assessment_id) DO UPDATE SET
                 rating=excluded.rating, updated_at=statement_timestamp()
                WHERE f.rating IS DISTINCT FROM excluded.rating""",
                (principal["tenant_id"],principal["member_id"],assessment_id,body.rating))
        return load_feedback(cursor,assessment_id)

@router.post("/assessments/{assessment_id}/feedback", response_model=FeedbackView)
async def set_feedback(request: Request, assessment_id: UUID):
    body=await bounded_json(request,FeedbackInput,512)
    return await run_in_threadpool(persist_feedback,request,assessment_id,body)
