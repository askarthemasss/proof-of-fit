from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path

STATUS = {"VERIFIED","FAILED","UNKNOWN","DOC_ONLY","CONTRADICTORY"}
SECRET_KEYS = {"password","token","access_token","authorization","secret","sha1","secret_key","internal_token"}
def utc(): return datetime.now(timezone.utc).isoformat()
def canonical(data): return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
def digest(data): return hashlib.sha256(canonical(data)).hexdigest()
def sha_file(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def sanitize(value):
    if isinstance(value,dict): return {k:"[REDACTED]" if k.lower() in SECRET_KEYS else sanitize(v) for k,v in value.items()}
    if isinstance(value,list): return [sanitize(v) for v in value]
    return value
def write_json(path,data): Path(path).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
def read_json(path): return json.loads(Path(path).read_text())

def seal(record):
    raw = {k:v for k,v in record.items() if k!="receipt_sha256"}
    return {**raw, "receipt_sha256":digest(raw)}
def validate_seal(record): return seal(record)==record

def make_receipt(ctx, requirement, status, reason, observations, citations, *, evidence_complete=False):
    if status not in STATUS: raise ValueError("unknown status")
    if status in {"VERIFIED","FAILED","CONTRADICTORY"}:
        if not evidence_complete or not observations or any(not validate_seal(evt) for evt in observations):
            raise ValueError("observed verdict requires complete sealed observations")
        if any(evt.get("candidate") != ctx["candidate"] or evt.get("run_id") != ctx["run_id"] for evt in observations):
            raise ValueError("evidence scope mismatch")
    if status=="DOC_ONLY" and not citations: raise ValueError("docs-only needs a source")
    return seal({"candidate":ctx["candidate"],"run_id":ctx["run_id"],"binary_sha256":ctx["binary_sha256"],
       "config_sha256":ctx["config_sha256"],"approval_sha256":ctx["approval_sha256"],
       "requirement_id":requirement["id"],"requirement":requirement["requirement"],
       "requirement_sha256":digest(requirement),"status":status,"reason":reason,
       "evidence_complete":evidence_complete,"observations":observations,"citations":citations,"created_at":utc()})
