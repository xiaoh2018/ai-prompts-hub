#!/usr/bin/env python3
"""Deploy static site to Cloudflare Pages (Cf001) via API + bind prompts.wetool.eu.org."""
import base64, hashlib, json, mimetypes, os, sys, urllib.request, urllib.error, uuid
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

BASE = "https://api.cloudflare.com/client/v4"
ROOT = os.path.expanduser("~/workspace/tools/video-prompts-integrated")
import glob as _glob
FILES = ["index.html","a.html","b.html","c.html","compare.html","app.js", "data/index.json"] + sorted(
    os.path.relpath(p, ROOT) for p in _glob.glob(os.path.join(ROOT, "data/prompts-*.json")))

def call(method, path, body=None, raw_headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    if raw_headers:
        for k, v in raw_headers.items():
            req.add_header(k, v)
    else:
        add_surrogate_to_request(req, "custom.cloudflare-global", allowed_hosts=["api.cloudflare.com"])
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return read_json_response(r)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"success": False, "http_status": e.code}

def main():
    accounts = call("GET", "/accounts?per_page=50")["result"]
    acct = next(a for a in accounts if "Cf001" in a["name"])
    aid = acct["id"]
    zones = call("GET", "/zones?per_page=50")["result"]
    zone = next(z for z in zones if z["name"] == "wetool.eu.org")
    print("account", acct["name"], "zone", zone["name"])
    proj = call("POST", f"/accounts/{aid}/pages/projects",
                {"name": "video-prompts", "production_branch": "main"})
    print("create project", proj.get("success"), proj.get("errors"))
    tok = call("GET", f"/accounts/{aid}/pages/projects/video-prompts/upload-token")
    jwt = tok["result"]["jwt"]
    manifest, payload = {}, []
    for rel in FILES:
        content = open(os.path.join(ROOT, rel), "rb").read()
        # Pages asset hash: sha256 of base64 content, first 32 hex chars (wrangler-compatible enough for manifest key)
        b64 = base64.b64encode(content).decode()
        h = hashlib.sha256(b64.encode()).hexdigest()[:32]
        manifest["/" + rel] = h
        payload.append({"key": h, "value": b64, "metadata": {
            "contentType": mimetypes.guess_type(rel)[0] or "application/octet-stream"}, "base64": True})
        print(rel, len(content), h)
    up = call("POST", "/pages/assets/upload", payload, {"Authorization": f"Bearer {jwt}"})
    print("upload", up.get("success"), up.get("errors"))
    upsert = call("POST", "/pages/assets/upsert-hashes",
                  {"hashes": list(manifest.values())}, {"Authorization": f"Bearer {jwt}"})
    print("upsert", upsert.get("success"), upsert.get("errors"))
    # multipart deployment
    boundary = uuid.uuid4().hex
    parts = []
    for name, val in [("manifest", json.dumps(manifest)), ("branch", "main")]:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n")
    body = ("".join(parts) + f"--{boundary}--\r\n").encode()
    req = urllib.request.Request(f"{BASE}/accounts/{aid}/pages/projects/video-prompts/deployments",
                                 data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    add_surrogate_to_request(req, "custom.cloudflare-global", allowed_hosts=["api.cloudflare.com"])
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            dep = read_json_response(r)
    except urllib.error.HTTPError as e:
        dep = json.loads(e.read().decode())
    print("deployment", dep.get("success"), dep.get("errors"),
          (dep.get("result") or {}).get("url"))
    dom = call("POST", f"/accounts/{aid}/pages/projects/video-prompts/domains",
               {"name": "prompts.wetool.eu.org"})
    print("domain", dom.get("success"), dom.get("errors"))
    dns = call("POST", f"/zones/{zone['id']}/dns_records",
               {"type": "CNAME", "name": "prompts", "content": "video-prompts.pages.dev",
                "proxied": True, "ttl": 1})
    print("dns", dns.get("success"), dns.get("errors"))

if __name__ == "__main__":
    main()
