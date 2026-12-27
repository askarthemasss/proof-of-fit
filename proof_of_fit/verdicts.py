"""Deterministic assertion logic, not model-based evaluation."""
from .evidence import validate_seal
V, F, U, D = "VERIFIED","FAILED","UNKNOWN","DOC_ONLY"
def decide(req,obs,fixture,sources,ctx):
    key=req["id"]
    if key=="R11":
        src=sources.get("api-usage")
        if src and src.get("scope")=="version-family" and src.get("ssh_http_signature_mentioned") is True:
            return D,"Version-family docs mention the feature; execution deliberately absent.",False
        return U,"No version-correct SSH HTTP-signature evidence; newer docs cannot substantiate these releases.",False
    if key=="R12":return U,"Rollback-on-webhook-failure is not an approved probe.",False
    expected=req["steps"]
    def unknown(reason):return U,reason,False
    if len(obs)!=len(expected) or [e.get("step") for e in obs]!=expected:
        return unknown("Incomplete ordered observation set.")
    if any(not validate_seal(e) or e.get("scope")!=key or e.get("candidate")!=ctx["candidate"] or e.get("run_id")!=ctx["run_id"] for e in obs):
        return unknown("Receipt integrity or scope mismatch.")
    d={e["step"]:e for e in obs}
    def s(name):return d[name]["status"]
    def r(name):return d[name]["response"]
    def ids(name):
        value=r(name)
        if s(name)!=200 or not isinstance(value,list) or any(not isinstance(x,dict) or type(x.get("number"))!=int for x in value):raise ValueError("incomplete list")
        return [x["number"] for x in value]
    def result(passed,good,bad):return (V,good,True) if passed else (F,bad,True)
    try:
        if key=="R01":
            if s("profile")!=200 or not isinstance(r("profile"),dict):return unknown("Profile credential/read precondition failed.")
            return result(r("profile").get("login")=="pofowner","Expected own login returned.","Unexpected identity returned.")
        if key=="R02":
            before,after=ids("before"),ids("after")
            if set(before)!=set(fixture["seed_ids"]):return unknown("Missing seeded own-issue positive control.")
            if s("forbidden_create") not in (403,201):return unknown("Unexpected create response; no conclusion.")
            return result(s("forbidden_create")==403 and sorted(before)==sorted(after),"Read-only create denied and exact issue set unchanged.","Create denial or issue set invariant failed.")
        if key=="R03":
            lists=[ids(f"page_{i}") for i in range(1,5)];flat=sum(lists,[])
            return result([len(v) for v in lists]==[2,2,1,0] and sorted(flat)==sorted(fixture["seed_ids"]) and len(set(flat))==len(flat),"All five known IDs appeared once, terminal page empty.","Invalid paging, duplicates or omission.")
        if key=="R04":
            if s("create")!=201 or s("readback")!=200:return unknown("Create/read-back control failed.")
            created,persisted=r("create"),r("readback")
            if created.get("number")!=persisted.get("number") or persisted.get("title")!="pof-labeled":return unknown("Read-back identity mismatch.")
            labels=[x["id"] for x in persisted["labels"]]
            return result(sorted(labels)==sorted(fixture["labels"]),"Persisted issue has exactly the two existing label IDs.","Persisted labels mismatch.")
        if key=="R05":
            if s("close")!=201 or s("reopen")!=201 or s("closed_readback")!=200 or s("open_readback")!=200:return unknown("Patch/read-back control failed.")
            if any(r(n).get("number")!=fixture["seed_ids"][0] for n in expected):return unknown("Read-back identity mismatch.")
            return result(r("closed_readback").get("state")=="closed" and r("open_readback").get("state")=="open","Separate reads confirm both transitions.","One transition was not persisted.")
        if key=="R06":
            if s("positive_control")!=200 or r("positive_control").get("number")!=fixture["seed_ids"][0]:return unknown("Known issue positive control failed.")
            if s("missing") not in (404,200):return unknown("Unexpected missing-issue response.")
            return result(s("missing")==404,"Known issue readable; nonexistent index gives 404.","Nonexistent index unexpectedly returned success.")
        if key=="R07":
            pos,restricted=ids("positive_control"),ids("restricted_positive")
            if not pos or not restricted or not any(x.get("title")=="pof-private-marker-not-for-restricted-user" for x in r("positive_control")) or not any(x.get("title")=="pof-public-control" for x in r("restricted_positive")):return unknown("Owner/restricted positive controls failed.")
            if s("denied_private") not in (403,404,200):return unknown("Unexpected private-repo response.")
            return result(s("denied_private") in (403,404) and "pof-private-marker" not in str(r("denied_private")),"Working restricted token denied; no marker disclosed.","Private access/marker isolation failed.")
        if key=="R08":
            if s("hook_create")!=201 or s("issue_create")!=201:return unknown("Webhook configuration/issue control failed.")
            event=r("webhook_received")
            return result(event.get("issue_number")==r("issue_create").get("number") and event.get("hmac_valid") is True and event.get("event")=="issues" and event.get("action")=="opened" and event.get("repository")=="pofowner/evaluation","Real issue-open webhook matched repository/issue and raw-body HMAC.","Received webhook did not satisfy identity or HMAC requirement.")
        if key=="R09":
            before,after=ids("before"),ids("after")
            a,b=d["first_create"],d["second_create"]
            if a.get("approved_headers")!=b.get("approved_headers") or not a.get("approved_headers",{}).get("Idempotency-Key") or a["request"]!=b["request"]:return unknown("Request identity mismatch.")
            if s("first_create")!=201 or s("second_create") not in (201,200,409,422):return unknown("Both valid sends not established.")
            matching=[x["number"] for x in r("after") if x.get("title")=="pof-idempotency-check"]
            if len(set(after)-set(before))!=len(matching) or any(x in before for x in matching):return unknown("Unexpected unrelated issue changes.")
            return result(len(set(matching))==1,"Two same-key requests left exactly one new persisted record.","Two same-key sends yielded "+str(len(set(matching)))+" persisted records.")
        if key=="R10":
            before,after=ids("before"),ids("after")
            if any(s(n) not in (400,422,201) for n in ("bad_create","missing_title")):return unknown("Unexpected validation status.")
            return result(s("bad_create") in (400,422) and s("missing_title") in (400,422) and sorted(before)==sorted(after),"Empty and absent titles rejected without persisted writes.","One invalid create succeeded or changed stored issue set.")
    except (TypeError,KeyError,ValueError,AttributeError):return unknown("Malformed or incomplete observation data.")
    return unknown("No approved assertion.")
