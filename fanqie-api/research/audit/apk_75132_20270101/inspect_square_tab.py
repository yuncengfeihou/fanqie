import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
recs = []
for line in LOG.read_text(encoding="utf-8").splitlines():
    try:
        r = json.loads(line)
    except Exception:
        continue
    if "/reading/bookapi/bookmall/tab/v" in r["path"]:
        recs.append(r)
print("tab records:", len(recs))
for r in recs:
    print("---", r["ts"], "query:", {k: r["query"].get(k) for k in ("tab_type", "tab_name", "cell_id", "gender", "source", "bookmall_tab_type", "tab_type_new") if k in r["query"]})
    try:
        d = json.loads(r["resp_body"]).get("data") or {}
    except Exception:
        continue
    print("data keys:", list(d.keys())[:20])
    s = json.dumps(d, ensure_ascii=False)
    for label in ("综合", "书荒", "讨论", "创作", "community_common", "community_topic", "community_talk", "community_creation"):
        if label in s:
            print("  contains", label, s.count(label))
    # print cell names / tab names
    def walk(o, depth=0):
        if isinstance(o, dict):
            for k in ("cell_name", "cellName", "tab_name", "tabName", "name"):
                v = o.get(k)
                if isinstance(v, str) and v and ("cell_name" in k or "tab_name" in k or k == "name"):
                    if any(x in v for x in ("综合", "书荒", "讨论", "创作", "广场", "社区")):
                        print("  ", k, v, "keys=", [x for x in o.keys() if x in ("cell_id","cellId","tab_type","tabType","cell_type","cellType")])
            for v in o.values():
                walk(v, depth + 1)
        elif isinstance(o, list):
            for v in o[:100]:
                walk(v, depth + 1)
    walk(d)
