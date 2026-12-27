"""Offline evidence verification + independent, explicit engineering worksheet baseline."""
from pathlib import Path
import argparse, collections, json
from .evidence import *
from .verdicts import decide
from .sandbox import VERSIONS
ROOT=Path(__file__).resolve().parent.parent

def verified_report(report):
    reqs=read_json(ROOT/"requirements.json")
    if not validate_seal(report):raise ValueError("top-level digest mismatch")
    ctx=report["context"];rcpts=report["receipts"]
    version=ctx["candidate"].removeprefix("gitea-")
    if ctx["binary_sha256"]!=VERSIONS.get(version):raise ValueError("wrong binary")
    if len(rcpts)!=len(reqs):raise ValueError("requirement count mismatch")
    for rec,req in zip(rcpts,reqs,strict=True):
        if not validate_seal(rec):raise ValueError("receipt digest mismatch")
        if rec["requirement_id"]!=req["id"] or rec["requirement_sha256"]!=digest(req) or rec["requirement"]!=req["requirement"]:raise ValueError("requirement spec mismatch")
        if any(rec[f]!=ctx[f] for f in ("candidate","run_id","binary_sha256","config_sha256","approval_sha256")):raise ValueError("context mismatch")
        if any(not validate_seal(e) for e in rec["observations"]):raise ValueError("observation hash mismatch")
        if rec["citations"]!=[report["sources"][s] for s in req["sources"] if s in report["sources"]]:raise ValueError("citation mismatch")
        outcome=decide(req,rec["observations"],report["fixture"],report["sources"],ctx)
        if (rec["status"],rec["reason"],rec["evidence_complete"])!=outcome:raise ValueError("verdict cannot be reproduced")
    for event in report["setup_observations"]:
        if not validate_seal(event) or event["candidate"]!=ctx["candidate"] or event["run_id"]!=ctx["run_id"]:raise ValueError("setup provenance mismatch")
    return True

def worksheet_baseline(report):
    """Prewritten competent engineer's direct checks. Does not inspect candidate verdict or reason.
    Same source material, fixture setup and HTTP traces, so this is a correctness and evidence comparison,
    not a time-saving or human trial. UNKNOWN whenever a required observation is missing.
    """
    reqs=read_json(ROOT/"requirements.json");f=report["fixture"];result={}
    for raw,req in zip(report["receipts"],reqs,strict=True):
        rid=req["id"];o={e["step"]:e for e in raw["observations"]}
        if rid=="R11":
            result[rid]="DOC_ONLY" if report["sources"].get("api-usage",{}).get("ssh_http_signature_mentioned") else "UNKNOWN";continue
        if rid=="R12" or list(o)!=req["steps"]:result[rid]="UNKNOWN";continue
        st=lambda n:o[n]["status"]
        row=lambda n:o[n]["response"]
        idset=lambda n:{x["number"] for x in row(n)}
        try:
            controls=True
            passed=False
            if rid=="R01":
                controls=st("profile")==200;passed=row("profile")["login"]=="pofowner"
            elif rid=="R02":
                controls=st("before")==st("after")==200 and idset("before")==set(f["seed_ids"]) and st("forbidden_create") in (403,201)
                passed=st("forbidden_create")==403 and idset("before")==idset("after")
            elif rid=="R03":
                keys=[f"page_{i}" for i in range(1,5)]
                controls=all(st(k)==200 for k in keys)
                numbers=[x["number"] for k in keys for x in row(k)]
                passed=set(numbers)==set(f["seed_ids"]) and len(numbers)==5 and [len(row(k)) for k in keys]==[2,2,1,0]
            elif rid=="R04":
                controls=st("create")==201 and st("readback")==200 and row("create")["number"]==row("readback")["number"] and row("readback")["title"]=="pof-labeled"
                passed={x["id"] for x in row("readback")["labels"]}==set(f["labels"]) and len(row("readback")["labels"])==2
            elif rid=="R05":
                controls=(st("close")==st("reopen")==201 and st("closed_readback")==st("open_readback")==200 and all(row(k)["number"]==f["seed_ids"][0] for k in o))
                passed=(row("closed_readback")["state"],row("open_readback")["state"])==("closed","open")
            elif rid=="R06":
                controls=st("positive_control")==200 and row("positive_control")["number"]==f["seed_ids"][0] and st("missing") in (404,200)
                passed=st("missing")==404
            elif rid=="R07":
                controls=(st("positive_control")==200 and st("restricted_positive")==200 and "pof-private-marker-not-for-restricted-user" in [x["title"] for x in row("positive_control")] and "pof-public-control" in [x["title"] for x in row("restricted_positive")] and st("denied_private") in (403,404,200))
                passed=st("denied_private") in (403,404) and "pof-private-marker" not in str(row("denied_private"))
            elif rid=="R08":
                controls=st("hook_create")==201 and st("issue_create")==201
                w=row("webhook_received")
                passed=(w["issue_number"],w["hmac_valid"],w["event"],w["action"],w["repository"])==(row("issue_create")["number"],True,"issues","opened","pofowner/evaluation")
            elif rid=="R09":
                new=idset("after")-idset("before")
                matches={x["number"] for x in row("after") if x["title"]=="pof-idempotency-check"}
                c1,c2=o["first_create"],o["second_create"]
                controls=(st("before")==st("after")==200 and st("first_create")==201 and st("second_create") in (201,200,409,422) and c1["request"]==c2["request"] and c1["approved_headers"]==c2["approved_headers"] and bool(c1["approved_headers"]["Idempotency-Key"]) and matches==new)
                passed=len(matches)==1
            elif rid=="R10":
                controls=st("before")==st("after")==200 and all(st(k) in (400,422,201) for k in ("bad_create","missing_title"))
                passed=all(st(k) in (400,422) for k in ("bad_create","missing_title")) and idset("before")==idset("after")
            result[rid]="VERIFIED" if controls and passed else ("FAILED" if controls else "UNKNOWN")
        except (KeyError,TypeError,ValueError,AttributeError):result[rid]="UNKNOWN"
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("reports",nargs="+",type=Path);p.add_argument("--output",type=Path)
    args=p.parse_args()
    predictions=read_json(ROOT/"independent-gold.json")["predictions"]
    summaries=[]
    for file in args.reports:
        record=read_json(file);verified_report(record)
        baseline=worksheet_baseline(record);verdicts={r["requirement_id"]:r["status"] for r in record["receipts"]}
        rows=[{"requirement":k,"predicted":predictions[k],"proof_of_fit":v,"strong_worksheet_baseline":baseline[k]} for k,v in verdicts.items()]
        info={"candidate":record["context"]["candidate"],"receipt_integrity":True,
              "counts":dict(collections.Counter(verdicts.values())),"agreement_predeclared":sum(verdicts[k]==predictions[k] for k in verdicts),
              "agreement_baseline":sum(verdicts[k]==baseline[k] for k in verdicts),"total":len(verdicts),
              "probe_observations":record["counts"]["probe_observations"],"setup_observations":record["counts"]["setup"],
              "citations_present":sum(bool(r["citations"]) for r in record["receipts"]),"probe_wall_time_s":record["probe_elapsed_seconds"],"rows":rows}
        summaries.append(info)
        print(info["candidate"],info["counts"],"independent prediction",info["agreement_predeclared"],"/",info["total"],"baseline",info["agreement_baseline"],"/",info["total"])
    if args.output:write_json(args.output,{"benchmark":"Same sources, actual HTTP traces, independent manual worksheet assertions; no separate operator trial; no 25% human-effort claim.","summaries":summaries})
if __name__=="__main__":main()
