from __future__ import annotations
import argparse, collections, json, secrets, sys,time
from pathlib import Path
from .evidence import *
from .sandbox import controlled_instance,REPO,OTHER,PUBLIC,HookServer,VERSIONS
from .sources import source_manifest

ROOT=Path(__file__).resolve().parent.parent
def run_probes(client,creds,fixtures,sc):
    rw=creds["owner_rw_token"];ro=creds["owner_ro_token"];profile=creds["owner_profile_token"];restricted=creds["restricted_token"]
    r=lambda step,method,path,**kwargs:client.request(sc,step,method,path,**kwargs)
    listall=lambda step:r(step,"GET",REPO+"/issues",query={"limit":50,"state":"all"},token=ro)
    if sc=="R01": r("profile","GET","/api/v1/user",token=profile)
    elif sc=="R02":
        listall("before");r("forbidden_create","POST",REPO+"/issues",body={"title":"pof-forbidden"},token=ro);listall("after")
    elif sc=="R03":
        for i in range(1,5):r(f"page_{i}","GET",REPO+"/issues",query={"page":i,"limit":2,"state":"all"},token=ro)
    elif sc=="R04":
        status,p,_=r("create","POST",REPO+"/issues",body={"title":"pof-labeled","labels":fixtures["labels"]},token=rw)
        if status==201 and isinstance(p,dict) and type(p.get("number")) is int:
            r("readback","GET",REPO+f"/issues/{p['number']}",token=ro)
    elif sc=="R05":
        issue=REPO+f"/issues/{fixtures['seed_ids'][0]}"
        r("close","PATCH",issue,body={"state":"closed"},token=rw)
        r("closed_readback","GET",issue,token=ro)
        r("reopen","PATCH",issue,body={"state":"open"},token=rw)
        r("open_readback","GET",issue,token=ro)
    elif sc=="R06":
        r("positive_control","GET",REPO+f"/issues/{fixtures['seed_ids'][0]}",token=ro)
        r("missing","GET",REPO+"/issues/9999999",token=ro)
    elif sc=="R07":
        r("positive_control","GET",OTHER+"/issues",token=rw)
        r("restricted_positive","GET",PUBLIC+"/issues",token=restricted)
        r("denied_private","GET",OTHER+"/issues",token=restricted)
    elif sc=="R08":
        secret=secrets.token_hex(32);receiver=HookServer(secret)
        try:
            status,p,_=r("hook_create","POST",REPO+"/hooks",body={"type":"gitea","config":{"url":receiver.url,"content_type":"json","secret":secret},"events":["issues"],"active":True},token=rw)
            if status==201:
                status,p,_=r("issue_create","POST",REPO+"/issues",body={"title":"pof-signed-webhook"},token=rw)
                if status==201 and isinstance(p,dict) and type(p.get("number")) is int:
                    event=receiver.await_issue(p["number"])
                    if event:client.event(sc,"webhook_received",event)
        finally:receiver.close()
    elif sc=="R09":
        listall("before");key="pof-"+client.ctx["run_id"]
        for step in ["first_create","second_create"]:
            r(step,"POST",REPO+"/issues",body={"title":"pof-idempotency-check"},extra={"Idempotency-Key":key},token=rw)
        listall("after")
    elif sc=="R10":
        listall("before")
        r("bad_create","POST",REPO+"/issues",body={"title":""},token=rw)
        r("missing_title","POST",REPO+"/issues",body={},token=rw)
        listall("after")
    elif sc not in ("R11","R12"):raise ValueError("unknown scenario")

def adjudicate(req,observations,fixtures,sources,ctx):
    # Imported from standalone pure verifier, intentionally no LLM may set the verdict.
    from .verdicts import decide
    status,reason,complete=decide(req,observations,fixtures,sources,ctx)
    citations=[sources[s] for s in req["sources"] if s in sources]
    return make_receipt(ctx,req,status,reason,observations,citations,evidence_complete=complete)

def evaluate_version(version,approval,output_dir):
    reqs=read_json(ROOT/"requirements.json");sources=source_manifest(ROOT,version)
    with controlled_instance(ROOT,version,approval) as (ctx,client,creds,fixtures):
        start=time.monotonic();receipts=[];failures=[]
        setup=[e for e in client.observations if e["scope"]=="SETUP"]
        for req in reqs:
            scope=req["id"];before=len(client.observations)
            try:run_probes(client,creds,fixtures,scope)
            except Exception as exc:failures.append({"requirement":scope,"error_type":type(exc).__name__})
            events=client.observations[before:]
            rec=adjudicate(req,events,fixtures,sources,ctx)
            receipts.append(rec)
            print(version,scope,rec["status"],rec["reason"],flush=True)
        out=seal({"context":ctx,"fixture":fixtures,"sources":sources,"setup_observations":setup,
                  "receipts":receipts,"probe_errors":failures,"probe_elapsed_seconds":round(time.monotonic()-start,3),
                  "counts":{"setup":len(setup),"probe_observations":sum(len(r["observations"]) for r in receipts)},
                  "created_at":utc()})
        write_json(output_dir/f"gitea-{version}.json",out);return out

def main():
    p=argparse.ArgumentParser(description="Execute preregistered Proof-of-Fit tests only against disposable local Gitea")
    p.add_argument("--approve-sandbox",action="store_true",help="explicitly authorize fixed local fixture mutations only")
    p.add_argument("--version",choices=VERSIONS,action="append")
    p.add_argument("--output",type=Path,default=ROOT/"evidence")
    args=p.parse_args()
    if not args.approve_sandbox:p.error("refusing to create any fixture without --approve-sandbox")
    args.output.mkdir(parents=True,exist_ok=True)
    status=0
    for version in args.version or VERSIONS:
        try:evaluate_version(version,True,args.output)
        except Exception as exc:
            print(version,"UNAVAILABLE",type(exc).__name__,str(exc),file=sys.stderr)
            write_json(args.output/f"gitea-{version}-unavailable.json",{"candidate":"gitea-"+version,"result":"UNAVAILABLE","error_type":type(exc).__name__,"reason":str(exc),"created_at":utc()});status=1
    return status
if __name__=="__main__":raise SystemExit(main())
