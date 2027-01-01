import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
KEEP = ("forum_id", "forumId", "relative_id", "relativeId", "relative_type", "relativeType",
        "source_type", "sourceType", "tab_type", "tabType", "offset", "count", "limit",
        "session_id", "sessionId", "query_gender", "queryGender", "series_id", "seriesId",
        "last_enter_time", "lastEnterTime", "sort_type", "sortType", "from")


def show(rec, label):
    print("==", label, rec["ts"], rec["method"], rec["path"])
    q = rec.get("query") or {}
    print("query:", {k: q[k] for k in KEEP if k in q})
    b = json.loads(rec.get("resp_body") or "{}")
    print("top keys:", list(b.keys()))
    d = b.get("data") or {}
    print("data keys:", list(d.keys())[:30])
    return d


def first_dict_with(d, keys):
    out = []
    def walk(o):
        if isinstance(o, dict):
            if any(k in o for k in keys):
                out.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o[:50]:
                walk(v)
    walk(d)
    return out


for line in LOG.read_text(encoding="utf-8").splitlines():
    try:
        r = json.loads(line)
    except Exception:
        continue
    if "/reading/ugc/forum/desc" in r["path"]:
        d = show(r, "forum/desc")
        print(json.dumps(d, ensure_ascii=False)[:3500])
        break

for line in LOG.read_text(encoding="utf-8").splitlines():
    try:
        r = json.loads(line)
    except Exception:
        continue
    if "/reading/ugc/forum/detail" in r["path"]:
        d = show(r, "forum/detail")
        print(json.dumps(d, ensure_ascii=False)[:3500])
        break
