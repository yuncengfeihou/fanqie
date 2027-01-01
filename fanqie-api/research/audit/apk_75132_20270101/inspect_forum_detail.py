import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
recs = []
for line in LOG.read_text(encoding="utf-8").splitlines():
    try:
        r = json.loads(line)
    except Exception:
        continue
    if "/reading/ugc/forum/detail" in r["path"]:
        recs.append(r)
r = recs[-1]
print("ts", r["ts"], "query", {k: v for k, v in r["query"].items() if k in ("forum_id", "source_type", "query_gender", "last_enter_time", "tab_type", "sort_type", "offset", "count")})
b = json.loads(r["resp_body"])
d = b.get("data") or {}
print("data keys", list(d.keys()))
f = d.get("forum") or {}
print("forum keys", list(f.keys()))
for k in f:
    v = f[k]
    if isinstance(v, list):
        print("forum.", k, "list len", len(v), "first keys", list(v[0].keys())[:20] if v and isinstance(v[0], dict) else "")
    elif isinstance(v, dict):
        print("forum.", k, "dict keys", list(v.keys())[:20])
    else:
        print("forum.", k, "=", str(v)[:100])
# find post-like dicts
def walk(o, path=""):
    if isinstance(o, dict):
        if "post_id" in o or "postId" in o or ("title" in o and "content" in o):
            print("POST", path, {k: o.get(k) for k in ("post_id", "postId", "title", "content", "digg_count", "comment_count", "user_name", "author_name", "create_time", "like_count") if k in o})
        for k, v in o.items():
            walk(v, path + "/" + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o[:30]):
            walk(v, path + f"[{i}]")
walk(d)
