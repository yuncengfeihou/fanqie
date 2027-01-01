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
r = recs[-1]
print("ts", r["ts"], "query", r["query"])
d = json.loads(r["resp_body"]).get("data") or {}
print("data keys", list(d.keys()))
ti = d.get("tab_item")
print("tab_item type", type(ti).__name__, "len", len(ti) if hasattr(ti, "__len__") else None)
if isinstance(ti, dict):
    print("tab_item keys", list(ti.keys())[:40])
    for k, v in ti.items():
        print("  ", k, type(v).__name__, (len(v) if hasattr(v, "__len__") else v))
elif isinstance(ti, list):
    for i, item in enumerate(ti[:10]):
        print("tab", i, type(item).__name__, list(item.keys())[:30] if isinstance(item, dict) else item)
        if isinstance(item, dict):
            for k in ("tab_name", "tab_type", "cell_id", "cell_name", "cell_type", "name", "id"):
                if k in item:
                    print("   ", k, item[k])
# find dicts whose cell_name/tab_name matches labels
def walk(o, path=""):
    if isinstance(o, dict):
        name = None
        for k in ("cell_name", "cellName", "tab_name", "tabName", "name", "title"):
            v = o.get(k)
            if isinstance(v, str) and v in ("综合", "书荒", "讨论", "创作"):
                name = (k, v)
                break
        if name:
            print("MATCH", path, name, {k: o.get(k) for k in o.keys() if k in ("cell_id", "cellId", "cell_type", "cellType", "tab_type", "tabType", "tab_id", "tabId", "id", "type", "url", "schema")})
        for k, v in o.items():
            walk(v, path + "/" + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o[:200]):
            walk(v, path + f"[{i}]")
walk(d)
