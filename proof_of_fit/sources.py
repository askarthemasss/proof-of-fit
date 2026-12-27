from html.parser import HTMLParser
import re
from pathlib import Path
from .evidence import sha_file
class Article(HTMLParser):
    def __init__(self):super().__init__();self.depth=0;self.chunks=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in {"article","main"}: self.depth+=1
        if tag in {"script","style"}:self.skip+=1
    def handle_endtag(self,tag):
        if tag in {"article","main"} and self.depth:self.depth-=1
        if tag in {"script","style"} and self.skip:self.skip-=1
    def handle_data(self,data):
        if self.depth and not self.skip:self.chunks.append(data)
def source_manifest(root,version):
    family=".".join(version.split(".")[:2]); docs=Path(root)/".cache/docs"
    spec=[
      ("api-usage",docs/f"gitea-{family}-api-usage.html",f"https://docs.gitea.com/{family}/development/api-usage/","version-family","token scopes / pagination"),
      ("webhooks",docs/f"gitea-{family}-webhooks.html",f"https://docs.gitea.com/{family}/usage/webhooks/","version-family","webhook payload and signature"),
      ("tag-auth",docs/f"gitea-{version}-tag-auth.go",f"https://github.com/go-gitea/gitea/blob/v{version}/routers/api/v1/api.go","exact-tag","request scope and repository access"),
      ("tag-issue",docs/f"gitea-{version}-tag-issue.go",f"https://github.com/go-gitea/gitea/blob/v{version}/routers/api/v1/repo/issue.go","exact-tag","issue handlers"),
    ]
    ans={}
    for name,p,url,scope,section in spec:
        if not p.exists():continue
        raw=p.read_text(errors="replace");text=raw
        if p.suffix==".html":
            a=Article();a.feed(raw);text=" ".join(a.chunks)
            if not text.strip():continue
        sections=[]
        if p.suffix==".html":
            anchors=re.findall(r'<h[1-3] id="([^"]+)"',raw)
            wanted={"api-usage":["authentication","generating-and-listing-api-tokens","oauth2-provider","pagination"],"webhooks":["event-information","example"]}[name]
            sections=[url+"#"+a for a in wanted if a in anchors]
        else:
            patterns={"tag-auth":["func tokenRequiresScopes","func reqToken","func repoAssignment"],"tag-issue":["func ListIssues","func GetIssue","func CreateIssue","func EditIssue"]}[name]
            for term in patterns:
                lines=[i for i,line in enumerate(raw.splitlines(),1) if line.startswith(term)]
                if lines: sections.append(url+"#L"+str(lines[0]))
        highlight=re.search(r"SSH.{0,160}(?:HTTP.signature|signature.authentication)|HTTP.signature.{0,160}SSH",text,re.I|re.S)
        ans[name]={"id":name,"url":url,"scope":scope,"section":section,"source_sha256":sha_file(p),"section_links":sections,
                   "ssh_http_signature_mentioned":bool(highlight) if name=="api-usage" else None}
    return ans
