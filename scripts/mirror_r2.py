#!/usr/bin/env python3
"""Mirror prompt videos to Cloudflare R2 bucket prompts-media (Cf001).
Original URLs stay primary; R2 is backup. Skips objects already present.
Usage: python3 scripts/mirror_r2.py [--limit N] [--workers 4]
Writes scripts/mirror-manifest.json {video_url: {key,size,ok,error}}"""
import argparse, concurrent.futures, hashlib, json, os, sys, tempfile
import urllib.request, urllib.error, urllib.parse
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

ACC = "c3b9b0dd5adc3b5269761247ff51e84a"
BUCKET = "prompts-media"
BASE = "https://api.cloudflare.com/client/v4"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "scripts", "mirror-manifest.json")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        raise RuntimeError("redirect refused")

def cf(method, path, data=None, ctype="application/json"):
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": ctype})
    add_surrogate_to_request(req, "custom.cloudflare-global",
                             allowed_hosts=["api.cloudflare.com"])
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=300) as r:
            return r.status, read_json_response(r)
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            body = {}
        return e.code, body

def list_existing():
    keys, cursor = {}, None
    while True:
        q = "?per_page=1000" + (f"&cursor={urllib.parse.quote(cursor)}" if cursor else "")
        st, d = cf("GET", f"/accounts/{ACC}/r2/buckets/{BUCKET}/objects{q}")
        if not d.get("success"):
            print("list objects failed", st, d.get("errors")); return keys
        for o in d.get("result") or []:
            keys[o["key"]] = o.get("size")
        info = d.get("result_info") or {}
        cursor = info.get("cursor")
        if not info.get("is_truncated") or not cursor:
            return keys

def key_for(url):
    name = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
    if not name.endswith(".mp4"):
        name = hashlib.sha256(url.encode()).hexdigest()[:16] + ".mp4"
    return "videos/" + name

def mirror_one(url, existing):
    key = key_for(url)
    if key in existing:
        return url, {"key": key, "size": existing[key], "ok": True, "skipped": True}
    tmp = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 prompts-mirror"})
        with urllib.request.urlopen(req, timeout=180) as r:
            ctype = r.headers.get("Content-Type", "video/mp4")
            tmpdir = os.path.join(ROOT, ".mirror-tmp"); os.makedirs(tmpdir, exist_ok=True)
            fd, tmp = tempfile.mkstemp(suffix=".mp4", dir=tmpdir); size = 0
            with os.fdopen(fd, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk); size += len(chunk)
        if size < 10000:
            return url, {"key": key, "size": size, "ok": False, "error": "too small"}
        with open(tmp, "rb") as f:
            data = f.read()
        st, d = cf("PUT", f"/accounts/{ACC}/r2/buckets/{BUCKET}/objects/{urllib.parse.quote(key)}",
                   data=data, ctype="video/mp4")
        if not d.get("success"):
            return url, {"key": key, "size": size, "ok": False,
                         "error": f"upload http {st} {d.get('errors')}"}
        return url, {"key": key, "size": size, "ok": True}
    except Exception as e:
        return url, {"key": key, "ok": False, "error": repr(e)[:200]}
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    urls = []
    import glob as _glob
    for path in sorted(_glob.glob(os.path.join(ROOT, "data", "prompts-*.json"))):
        with open(path) as f:
            for r in json.load(f):
                v = r.get("video") or ""
                if v and v != "None":
                    urls.append(v)
    urls = sorted(set(urls))
    if args.limit:
        urls = urls[:args.limit]
    existing = list_existing()
    print(f"videos {len(urls)} existing objects {len(existing)}", flush=True)
    manifest = {}
    if os.path.exists(MANIFEST):
        manifest = json.load(open(MANIFEST))
    done = ok = 0
    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(mirror_one, u, existing): u for u in urls}
        for fut in concurrent.futures.as_completed(futs):
            url, res = fut.result()
            manifest[url] = res; done += 1; ok += bool(res.get("ok"))
            if done % 25 == 0 or done == len(urls):
                print(f"{done}/{len(urls)} ok {ok}", flush=True)
                json.dump(manifest, open(MANIFEST, "w"), ensure_ascii=False)
    json.dump(manifest, open(MANIFEST, "w"), ensure_ascii=False)
    fails = {u: r for u, r in manifest.items() if not r.get("ok")}
    total = sum(r.get("size") or 0 for r in manifest.values() if r.get("ok"))
    print(f"DONE ok {ok}/{len(urls)} total_bytes {total} fails {len(fails)}")
    for u, r in list(fails.items())[:20]:
        print("FAIL", u, r.get("error"))

if __name__ == "__main__":
    main()
