from __future__ import annotations
import argparse, base64, hashlib, hmac, http.client, json, os, re, secrets, socket, subprocess, tempfile, threading, time, urllib.parse, uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .evidence import digest, sanitize, seal, sha_file, utc

VERSIONS={"1.23.8":"827037e7ca940866918abc62a7488736923396c467fcb4acd0dd9829bb6a6f4c",
          "1.24.6":"bb09d565d7e22ed07a9525d22e6f7c468ec00b58484a9691d61ff70940452676"}
REPO="/api/v1/repos/pofowner/evaluation"
OTHER="/api/v1/repos/pofowner/restricted"
PUBLIC="/api/v1/repos/pofowner/public-control"
ALLOWED={
 "GET": [r"/api/v1/version",r"/api/v1/user",re.escape(REPO)+r"/issues(?:/\d+)?",re.escape(OTHER)+r"/issues",re.escape(PUBLIC)+r"/issues"],
 "POST":[r"/api/v1/users/(?:pofowner|pofrestricted)/tokens",r"/api/v1/user/repos",re.escape(REPO)+r"/(?:labels|issues|hooks)",re.escape(OTHER)+r"/issues",re.escape(PUBLIC)+r"/issues"],
 "PATCH":[re.escape(REPO)+r"/issues/\d+"]
}
# Operation-level authority. Exact steps are fixed by this pilot, not proposed by documents or models.
APPROVED_MUTATIONS={
 ("SETUP","owner_ro_token"),("SETUP","owner_rw_token"),("SETUP","owner_profile_token"),("SETUP","restricted_token"),
 ("SETUP","repo"),("SETUP","restricted_repo"),("SETUP","public_repo"),("SETUP","public_seed"),("SETUP","label_a"),("SETUP","label_b"),
 *{("SETUP",f"seed_{i}") for i in range(1,6)},("SETUP","private_marker"),
 ("R02","forbidden_create"),("R04","create"),("R05","close"),("R05","reopen"),
 ("R08","hook_create"),("R08","issue_create"),("R09","first_create"),("R09","second_create"),("R10","bad_create"),("R10","missing_title")}
def validate_request(method,path,approval,scope,step):
    if method not in ALLOWED or not any(re.fullmatch(p,path) for p in ALLOWED[method]):
        raise PermissionError("operation outside disposable fixture allowlist")
    if method!="GET" and ((scope,step) not in APPROVED_MUTATIONS or not approval):
        raise PermissionError("mutation not approved")
    if method!="GET":
        if scope=="SETUP":
            allowed={"owner_ro_token":"POST /api/v1/users/pofowner/tokens","owner_rw_token":"POST /api/v1/users/pofowner/tokens","owner_profile_token":"POST /api/v1/users/pofowner/tokens","restricted_token":"POST /api/v1/users/pofrestricted/tokens",
                     "repo":"POST /api/v1/user/repos","restricted_repo":"POST /api/v1/user/repos","public_repo":"POST /api/v1/user/repos","public_seed":"POST "+PUBLIC+"/issues","label_a":"POST "+REPO+"/labels","label_b":"POST "+REPO+"/labels","private_marker":"POST "+OTHER+"/issues"}
            expected=allowed.get(step,"POST "+REPO+"/issues" if re.fullmatch(r"seed_[1-5]",step) else "")
            if method+" "+path!=expected: raise PermissionError("setup scope mismatch")
        elif scope=="R05":
            if method!="PATCH" or not re.fullmatch(re.escape(REPO)+r"/issues/\d+",path):raise PermissionError("patch scope mismatch")
        elif scope=="R08" and step=="hook_create":
            if method!="POST" or path!=REPO+"/hooks":raise PermissionError("hook scope mismatch")
        elif method!="POST" or path!=REPO+"/issues":raise PermissionError("scenario scope mismatch")

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0)); return s.getsockname()[1]
def reduced_body(body):
    # Keep observations necessary to verify counts, labels, identity, failure status and safe fixture responses.
    if isinstance(body,list): return [reduced_body(i) for i in body]
    if isinstance(body,dict):
        keys={"version","number","id","login","name","title","state","labels","message","url","private","error","errors","scopes","description"}
        return {k:reduced_body(v) for k,v in body.items() if k in keys}
    return body if isinstance(body,(str,int,float,bool,type(None))) else None

class Client:
    def __init__(self,port,ctx,approval):
        if not (1<=port<=65535):raise ValueError("invalid controlled port")
        self.port,self.ctx,self.approval=port,ctx,approval
        self.observations=[]
    def request(self,scope,step,method,path,*,query=None,body=None,token=None,basic=None,extra=None,expose_response=True):
        validate_request(method,path,self.approval,scope,step)
        if query and (set(query)-{"page","limit","state"}): raise PermissionError("unapproved query")
        if extra and set(extra)!={"Idempotency-Key"}:raise PermissionError("unapproved request headers")
        headers={"Accept":"application/json","Content-Type":"application/json"}
        if token is not None:headers["Authorization"]="token "+token
        elif basic is not None:headers["Authorization"]="Basic "+base64.b64encode((":".join(basic)).encode()).decode()
        headers.update(extra or {})
        started=time.monotonic_ns();started_at=utc()
        connection=http.client.HTTPConnection("127.0.0.1",self.port,timeout=30 if scope=="SETUP" else 15)
        full_path=path+("?" + urllib.parse.urlencode(query) if query else "")
        # no redirects, external addresses, retry or proxy handling.
        try:
            connection.request(method,full_path,body=json.dumps(body).encode() if body is not None else None,headers=headers)
            result=connection.getresponse()
            raw=result.read(2_000_001)
            if len(raw)>2_000_000:raise ValueError("response above configured bound")
            try:payload=json.loads(raw)
            except (ValueError,UnicodeDecodeError):payload=None
            detail=reduced_body(sanitize(payload)) if expose_response else {"redacted":True}
            evt=seal({"candidate":self.ctx["candidate"],"run_id":self.ctx["run_id"],"scope":scope,"step":step,
              "method":method,"path":full_path,"request":sanitize(body),"credential_kind":"scoped-token" if token else ("basic" if basic else "none"),
              "status":result.status,"response":detail,"approved_headers":extra or {},"raw_response_sha256":None if not expose_response else hashlib.sha256(raw).hexdigest(),
              "started_at":started_at,"elapsed_ms":round((time.monotonic_ns()-started)/1e6,3)})
            self.observations.append(evt)
            return result.status,payload,evt
        finally:connection.close()
    def event(self,scope,step,payload):
        evt=seal({"candidate":self.ctx["candidate"],"run_id":self.ctx["run_id"],"scope":scope,"step":step,
                  "method":"OBSERVE","path":"local-hook-receiver","request":None,"status":200,"response":sanitize(payload),"started_at":utc(),"elapsed_ms":0})
        self.observations.append(evt);return evt

class HookServer:
    def __init__(self,secret):
        self.events=[]; self.secret=secret; self.cv=threading.Condition()
        outer=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                if self.path!="/hook": self.send_error(404);return
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=2_000_000:self.send_error(413);return
                body=self.rfile.read(length)
                expected=hmac.new(outer.secret.encode(),body,hashlib.sha256).hexdigest()
                header=self.headers.get("X-Gitea-Signature","")
                try:parsed=json.loads(body)
                except ValueError:parsed={}
                n=(parsed.get("issue") or {}).get("number")
                record={"hmac_valid":hmac.compare_digest(header,expected),"issue_number":n,"action":parsed.get("action"),"event":self.headers.get("X-Gitea-Event"),"repository":(parsed.get("repository") or {}).get("full_name"),"raw_body_sha256":hashlib.sha256(body).hexdigest(),"received_at":utc()}
                with outer.cv:outer.events.append(record);outer.cv.notify_all()
                self.send_response(200);self.end_headers();self.wfile.write(b"ok")
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    @property
    def url(self): return f"http://127.0.0.1:{self.server.server_address[1]}/hook"
    def await_issue(self,n,timeout=30):
        deadline=time.monotonic()+timeout
        with self.cv:
            while True:
                if any(e.get("issue_number")==n for e in self.events):
                    return next(e for e in self.events if e.get("issue_number")==n)
                left=deadline-time.monotonic()
                if left<=0:return None
                self.cv.wait(left)
    def close(self):self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)

@contextmanager
def controlled_instance(root,version,approval):
    if not approval:raise PermissionError("explicit --approve-sandbox required")
    if version not in VERSIONS:raise ValueError("unpinned binary")
    binary=root/".cache/bin"/f"gitea-{version}-linux-amd64"
    if not binary.is_file() or sha_file(binary)!=VERSIONS[version]:raise RuntimeError("missing/unverified binary")
    run_id=uuid.uuid4().hex
    root_cache=root/".cache/runs";root_cache.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f"{version}-",dir=root_cache) as tmp:
        work=Path(tmp); cfg=work/"app.ini";port=free_port()
        pw1=secrets.token_urlsafe(18);pw2=secrets.token_urlsafe(18);secret=secrets.token_hex(32)
        config_template="""APP_NAME = Proof of Fit disposable
RUN_MODE = prod
[server]
DOMAIN = localhost
HTTP_ADDR = 127.0.0.1
HTTP_PORT = @PORT@
ROOT_URL = http://127.0.0.1:@PORT@/
DISABLE_SSH = true
START_SSH_SERVER = false
OFFLINE_MODE = true
[database]
DB_TYPE = sqlite3
PATH = @WORK@/db.sqlite
[repository]
ROOT = @WORK@/repositories
[security]
INSTALL_LOCK = true
SECRET_KEY = @SECRET@
[service]
DISABLE_REGISTRATION = true
REQUIRE_SIGNIN_VIEW = true
[session]
PROVIDER = memory
[mailer]
ENABLED = false
[openid]
ENABLE_OPENID_SIGNIN = false
ENABLE_OPENID_SIGNUP = false
[actions]
ENABLED = false
[webhook]
ALLOWED_HOST_LIST = loopback
DELIVER_TIMEOUT = 5
[cron]
ENABLED = false
[log]
MODE = console
LEVEL = Info
"""
        cfg.write_text(config_template.replace("@PORT@",str(port)).replace("@WORK@",str(work)).replace("@SECRET@",secret))
        env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":str(work),"GITEA_WORK_DIR":str(work),"GITEA_CUSTOM":str(work/"custom"),"GOMAXPROCS":"2","LANG":"C.UTF-8","USER":"agent","GITEA__security__DISABLE_GIT_HOOKS":"true"}
        argv=[str(binary),"--config",str(cfg)]
        ctx={"candidate":"gitea-"+version,"run_id":run_id,"binary_sha256":VERSIONS[version],
             "config_sha256":digest(config_template),"approval_sha256":digest({"mode":"disposable-loopback-only","approved_mutations":sorted([list(x) for x in APPROVED_MUTATIONS])})}
        with open(work/"gitea.log","wb") as log:
            proc=subprocess.Popen(argv+["web"],env=env,cwd=work,stdout=log,stderr=subprocess.STDOUT)
            try:
                client=Client(port,ctx,approval)
                deadline=time.monotonic()+60
                last="no connection"
                while True:
                    if proc.poll() is not None:raise RuntimeError(f"server exited {proc.returncode}")
                    try:
                        st,payload,_=client.request("SETUP","version","GET","/api/v1/version")
                        last=f"status={st}, version={payload.get('version') if isinstance(payload,dict) else None}"
                        if (st==200 and isinstance(payload,dict) and payload.get("version")==version) or st in (401,403):break
                    except (OSError,http.client.HTTPException) as e:last=type(e).__name__
                    if time.monotonic()>deadline:
                        tail=(work/"gitea.log").read_text(errors="replace")[-1000:]
                        for value in (secret,pw1,pw2):tail=tail.replace(value,"[REDACTED]")
                        raise RuntimeError(f"sandbox startup deadline exceeded: {last}; log: {tail}")
                    time.sleep(.2)
                for username,password,admin in [("pofowner",pw1,True),("pofrestricted",pw2,False)]:
                    args=argv+["admin","user","create","--username",username,"--password",password,"--email",username+"@example.invalid","--must-change-password=false"]
                    if admin:args.append("--admin")
                    p=subprocess.run(args,env=env,cwd=work,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=20)
                    if p.returncode:raise RuntimeError("fixture user creation failed")
                st,reported,_=client.request("SETUP","authenticated_version","GET","/api/v1/version",basic=("pofowner",pw1))
                if st!=200 or not isinstance(reported,dict) or reported.get("version")!=version:raise RuntimeError(f"authenticated version verification failed: {st}")
                creds={}
                for step,user,pw,scopes in [
                  ("owner_ro_token","pofowner",pw1,["read:issue","read:repository"]),
                  ("owner_rw_token","pofowner",pw1,["write:issue","write:repository","read:user"]),
                  ("owner_profile_token","pofowner",pw1,["read:user"]),
                  ("restricted_token","pofrestricted",pw2,["read:issue","read:repository"])]:
                    st,p,_=client.request("SETUP",step,"POST",f"/api/v1/users/{user}/tokens",
                                           body={"name":step,"scopes":scopes},basic=(user,pw),expose_response=False)
                    if st!=201 or not isinstance(p,dict) or not p.get("sha1"):raise RuntimeError(f"token creation failed {step}: {st}")
                    creds[step]=p["sha1"]
                # raw token values are exclusively in memory; no bearer headers in receipts.
                rw=creds["owner_rw_token"]
                def setup(step,path,body):
                    try:
                        st,p,_=client.request("SETUP",step,"POST",path,body=body,**({"basic":("pofowner",pw1)} if path=="/api/v1/user/repos" else {"token":rw}))
                    except (OSError,http.client.HTTPException) as exc:
                        raise RuntimeError(f"fixture step {step} transport unavailable: {type(exc).__name__}") from exc
                    if st!=201 or not isinstance(p,dict):raise RuntimeError(f"fixture creation failed {step}: {st}")
                    return p
                setup("repo","/api/v1/user/repos",{"name":"evaluation","private":True,"auto_init":False})
                setup("restricted_repo","/api/v1/user/repos",{"name":"restricted","private":True,"auto_init":False})
                setup("public_repo","/api/v1/user/repos",{"name":"public-control","private":False,"auto_init":False})
                setup("public_seed",PUBLIC+"/issues",{"title":"pof-public-control"})
                a=setup("label_a",REPO+"/labels",{"name":"pof-alpha","color":"#005599"})["id"]
                b=setup("label_b",REPO+"/labels",{"name":"pof-beta","color":"#990055"})["id"]
                seeds=[setup(f"seed_{i}",REPO+"/issues",{"title":f"pof-seed-{i}"})["number"] for i in range(1,6)]
                setup("private_marker",OTHER+"/issues",{"title":"pof-private-marker-not-for-restricted-user"})
                yield ctx,client,creds,{"seed_ids":seeds,"labels":[a,b]}
            finally:
                proc.terminate()
                try:proc.wait(timeout=8)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=8)
