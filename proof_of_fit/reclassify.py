"""Correctly re-adjudicate preserved immutable observations after documented evaluator correction.
The input is retained unchanged; outputs have separate seal and link to the original digest."""
import argparse
from pathlib import Path
from .evidence import *
from .runner import ROOT,adjudicate
from .review import verified_report

def reclassify_file(path,out):
    original=read_json(path)
    if not validate_seal(original):raise ValueError("original report is not sealed")
    ctx=original["context"]
    requirements=read_json(ROOT/"requirements.json")
    receipts=[];changes=[]
    for rec,req in zip(original["receipts"],requirements,strict=True):
        if not validate_seal(rec) or rec["requirement_sha256"]!=digest(req):raise ValueError("original requirement/receipt mismatch")
        if any(not validate_seal(e) for e in rec["observations"]):raise ValueError("original observation seal mismatch")
        new=adjudicate(req,rec["observations"],original["fixture"],original["sources"],ctx)
        if new["status"]!=rec["status"]:
            if req["id"]!="R05" or rec["status"]!="UNKNOWN" or new["status"]!="VERIFIED":raise ValueError("unexpected non-R05 outcome change")
            changes.append({"requirement":req["id"],"before":rec["status"],"after":new["status"],"original_receipt_sha256":rec["receipt_sha256"],"reason":"exact pinned EditIssue handler documents HTTP 201, separate readbacks 200 and correct issue/state"})
            receipts.append(new)
        else:
            if new["reason"]!=rec["reason"] or new["evidence_complete"]!=rec["evidence_complete"]:raise ValueError("unexpected existing verdict logic change")
            receipts.append(rec)
    final=seal({**original,"receipts":receipts,"reclassification":{"original_report_sha256":original["receipt_sha256"],"original_file_sha256":sha_file(path),"changed":changes,"created_at":utc(),"note":"No API rerun. Same raw observations and candidate configuration. Reclassified only documented status-code correction."}})
    verified_report(final)
    write_json(out,final)
def main():
    p=argparse.ArgumentParser();p.add_argument("files",nargs="+",type=Path);p.add_argument("--output",required=True,type=Path)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    for f in a.files:reclassify_file(f,a.output/f.name)
if __name__=="__main__":main()
