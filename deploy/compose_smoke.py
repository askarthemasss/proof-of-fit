"""Disposable Compose CI smoke; refuses non-loopback targets and prints no credentials."""
import http.client
import json
import os
import re
import subprocess
from urllib.parse import urlsplit

BASE = urlsplit(os.environ.get("PROOF_FIT_SMOKE_URL", "http://127.0.0.1:8765"))
if BASE.scheme != "http" or BASE.hostname != "127.0.0.1" or BASE.path not in ("", "/") or BASE.query or BASE.fragment:
    raise SystemExit("Only the disposable local Compose service may be tested.")

def exchange(path, expected, *, token=None, method="GET", data=None, extra=None, as_json=True):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = "application/json"
    headers.update(extra or {})
    conn = http.client.HTTPConnection(BASE.hostname, BASE.port, timeout=20)
    try:
        conn.request(method, path, body=json.dumps(data) if data is not None else None, headers=headers)
        res = conn.getresponse()
        body = res.read()
        assert res.status == expected, f"{method} {path} expected {expected}, got {res.status}"
        return json.loads(body) if as_json else body
    finally:
        conn.close()

def provision(label):
    result = subprocess.run(
        ["docker", "compose", "run", "--rm", "--no-deps", "-T", "admin", "provision",
         "--tenant", label, "--name", label],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, "Administrative provision failed"
    match = re.search(r"Bearer token \(expires in 8 hours\): ([A-Za-z0-9_-]{43})", result.stdout)
    assert match, "Administrative output did not contain a newly provisioned token"
    return match.group(1)

def main():
    health = exchange("/healthz", 200)
    assert health["workspace_enabled"] is True and health["live_provider"] is False
    assert b"<proof-workspace" in exchange("/workspace", 200, as_json=False)
    html = exchange("/workspace", 200, as_json=False).decode()
    asset = re.search(r'src="(/workspace-assets/[^"]+\.js)"', html)
    assert asset and exchange(asset.group(1), 200, as_json=False), "Angular asset missing"
    exchange("/api/workspace/me", 401)
    exchange("/healthz", 400, extra={"Host": "untrusted.invalid"}, as_json=False)
    exchange("/healthz", 403, extra={"Origin": "https://untrusted.invalid"})
    a, b = provision("Fixture A"), provision("Fixture B")
    assert exchange("/api/workspace/me", 200, token=a)["tenant_name"] == "Fixture A"
    saved = exchange("/api/workspace/assessments", 201, token=a, method="POST",
                     data={"label": "Container smoke", "version": "1.23.8"})
    assert saved["evidence"]["live_verification"] is False
    exchange("/api/workspace/assessments/" + saved["id"], 200, token=a)
    exchange("/api/workspace/assessments/" + saved["id"], 404, token=b)
    assert exchange("/api/workspace/assessments", 200, token=b) == []
    doc = exchange("/api/workspace/documents", 201, token=a, method="POST", data={
        "title": "Local container document", "source_version": "v1",
        "source_url": "https://example.invalid/fixture", "text": "Secretless lexical smoke"})
    hits = exchange("/api/workspace/search", 200, token=a, method="POST",
                    data={"query": "lexical", "source_version": "v1"})
    assert hits and hits[0]["document_id"] == doc["id"]
    assert exchange("/api/workspace/search", 200, token=b, method="POST",
                    data={"query": "lexical", "source_version": "v1"}) == []
    exchange("/api/workspace/documents/" + doc["id"], 404, token=b)
    print("Local container smoke passed: assets, origin, auth, historical assessment and real tenant retrieval.")

if __name__ == "__main__":
    main()
