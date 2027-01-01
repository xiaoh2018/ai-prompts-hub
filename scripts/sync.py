#!/usr/bin/env python3
"""Sync AI video prompts from 6 upstream open-source repos, dedupe, write data/prompts.json.
Only prompt data is taken; each entry keeps source repo + license attribution.
Run locally or in GitHub Actions (daily). No upstream code is executed."""
import hashlib, json, os, re, sys, urllib.request
from datetime import datetime, timezone

RAW = "https://raw.githubusercontent.com/{repo}/main/{path}"
SOURCES = [
    ("lukaizj/video-prompt-hub", "MIT", "data/prompts.json"),
    ("museaigen/awesome-muse-prompts", "MIT", "data/prompts.json"),
    ("LearnPrompt/awesome-seedance", "MIT", "data/cases.json"),
    ("cclank/lanshu-awesome-ai-video-kit", "MIT", "prompts/data/all-prompts.json"),
    ("FreeCreateApp/awesome-ai-video-prompts", "MIT", "prompts/library.json"),
    ("Li-Evan/awesome-ai-video-prompts", "CC-BY-4.0", None),  # site/p/*.json shards
]

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "video-prompts-sync"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def s(v):
    return v.strip() if isinstance(v, str) else ""

def lst(v):
    if isinstance(v, list):
        return [str(x) for x in v if x]
    return [v] if isinstance(v, str) and v else []

def norm(title, category, models, tags, prompt, prompt_zh, source, license_, url="", cover="", video="", kind="", ratio=""):
    prompt, prompt_zh = s(prompt), s(prompt_zh)
    if len(prompt) < 20 and len(prompt_zh) < 20:
        return None
    d = {"title": s(title) or "未命名", "category": s(category) or "其他",
         "models": lst(models)[:3], "tags": lst(tags)[:4],
         "prompt": prompt, "promptZh": prompt_zh,
         "source": source, "license": license_}
    if s(url):
        d["sourceUrl"] = s(url)
    if s(cover).startswith("http"):
        d["cover"] = s(cover)
    if s(video).startswith("http"):
        d["video"] = s(video)
    d["type"] = "video" if s(video) or kind in ("video","Video") else ("image" if kind in ("image","Image") else "video")
    if s(ratio): d["ratio"]=s(ratio)
    return {k: v for k, v in d.items() if v not in ("", [], None)}

def extract(repo, license_, data):
    out = []
    if repo.endswith("video-prompt-hub"):
        for x in data.get("prompts", []):
            out.append(norm(x.get("title"), x.get("category"), x.get("models"), x.get("tags"),
                            x.get("prompt"), x.get("promptZh"), repo, license_, "",
                            RAW.format(repo=repo, path=f"site/media/{x.get('id')}.jpg") if x.get("id") else "", "", "video", x.get("aspect")))
    elif repo.endswith("awesome-muse-prompts"):
        for x in data.get("prompts", []):
            out.append(norm(x.get("titleZh") or x.get("titleEn"), x.get("topicSlug"),
                            [x.get("modelName")], x.get("tagsZh") or x.get("tagsEn"),
                            x.get("promptEn"), x.get("promptZh"), repo, license_, x.get("sourceUrl"), x.get("coverUrl"), x.get("resultUrl") if str(x.get("resultUrl","")).endswith(".mp4") else "", x.get("kind"), x.get("ratio")))
    elif repo.endswith("awesome-seedance"):
        for x in data.get("cases", []):
            out.append(norm(x.get("title"), x.get("category"), x.get("models"), [],
                            x.get("promptFull"), "", repo, license_, x.get("sourceUrl"), x.get("posterUrl"), x.get("mediaUrl") if x.get("mediaType")=="video" else "", x.get("mediaType")))
    elif repo.endswith("lanshu-awesome-ai-video-kit"):
        for x in data.get("prompts", []):
            out.append(norm(x.get("title"), x.get("category"), [x.get("model")], x.get("tags"),
                            x.get("prompt"), "", repo, license_))
    elif repo.startswith("FreeCreateApp"):
        for x in data.get("prompts", []):
            out.append(norm(x.get("title") or x.get("name"), x.get("category") or x.get("family"),
                            x.get("models") or [x.get("model")], x.get("tags"),
                            x.get("prompt") or x.get("text") or x.get("content"),
                            x.get("promptZh") or "", repo, license_, x.get("sourceUrl") or x.get("url"), x.get("image") if str(x.get("image","")).startswith("http") else "", "", x.get("kind")))
    return [x for x in out if x]

def extract_li_evan(repo, license_):
    out = []
    # list shards via GitHub API
    req = urllib.request.Request(
        "https://api.github.com/repos/Li-Evan/awesome-ai-video-prompts/contents/site/p",
        headers={"User-Agent": "video-prompts-sync", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        files = json.loads(r.read().decode())
    for f in files:
        if not f["name"].endswith(".json"):
            continue
        try:
            shard = fetch(f["download_url"])
        except Exception as e:
            print("shard fail", f["name"], e); continue
        items = shard.values() if isinstance(shard, dict) else shard
        for x in items:
            if not isinstance(x, dict):
                continue
            out.append(norm(x.get("title") or x.get("title_zh") or x.get("name"),
                            x.get("category") or x.get("group"),
                            x.get("models") or [x.get("model")], x.get("tags"),
                            x.get("prompt") or x.get("prompt_en") or "",
                            x.get("prompt_zh") or x.get("promptZh") or "",
                            repo, license_, x.get("source_url") or x.get("url") or ""))
    return [x for x in out if x]

def main():
    all_items, stats = [], {}
    for repo, license_, path in SOURCES:
        try:
            items = extract_li_evan(repo, license_) if path is None else \
                extract(repo, license_, fetch(RAW.format(repo=repo, path=path)))
        except Exception as e:
            print("FAIL", repo, e); items = []
        stats[repo] = len(items)
        print(repo, len(items))
        all_items += items
    # goodcase.ai main domain rate-limits (429) media; media subdomain serves same files
    for x in all_items:
        for f in ("video", "cover"):
            if x.get(f, "").startswith("https://goodcase.ai/media/"):
                x[f] = x[f].replace("https://goodcase.ai/media/", "https://media.goodcase.ai/media/", 1)
    # R2 backup address is deterministic: media.wetool.eu.org/videos/<basename>
    # (mirrored by scripts/mirror_r2.py; original stays primary)
    for x in all_items:
        v = x.get("video", "")
        if v.startswith(("https://media.goodcase.ai/", "https://img.museaigen.com/")) and v.endswith(".mp4"):
            x["videoBackup"] = "https://media.wetool.eu.org/videos/" + v.rsplit("/", 1)[-1]
    seen, deduped = {}, []
    for x in all_items:
        key = hashlib.sha256(re.sub(r"\s+", " ", (x["prompt"] or x["promptZh"]).lower())[:600].encode()).hexdigest()
        if key in seen:
            # merge: keep first entry but fill missing media/link fields from duplicates
            keep = seen[key]
            for f in ("video", "videoBackup", "cover", "sourceUrl", "ratio", "promptZh"):
                if not keep.get(f) and x.get(f):
                    keep[f] = x[f]
            if keep.get("video"):
                keep["type"] = "video"
            continue
        seen[key] = x; deduped.append(x)
    os.makedirs("data", exist_ok=True)
    shards, cur, size = [], [], 0
    for x in deduped:
        n = len(json.dumps(x, ensure_ascii=False).encode())
        if cur and size + n > 4_000_000:
            shards.append(cur); cur, size = [], 0
        cur.append(x); size += n
    if cur:
        shards.append(cur)
    names = []
    for i, shard in enumerate(shards):
        name = f"prompts-{i}.json"; names.append(name)
        with open(f"data/{name}", "w", encoding="utf-8") as f:
            json.dump(shard, f, ensure_ascii=False, separators=(",", ":"))
    manifest = {"updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "total": len(deduped), "sources": stats, "shards": names}
    with open("data/index.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, separators=(",", ":"))
    print("total deduped", len(deduped), "shards", len(names))

if __name__ == "__main__":
    main()
