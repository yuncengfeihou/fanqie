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
for r in recs[-3:]:
    print("=== ts", r["ts"])
    print("query tab_type", r["query"].get("tab_type"), "tab_index", r["query"].get("tab_index"),
          "from", r["query"].get("from"), "last_tab_type", r["query"].get("last_tab_type"),
          "offset", r["query"].get("offset"))
    try:
        d = json.loads(r.get("resp_body") or "{}").get("data") or {}
    except Exception:
        d = {}
    for i, t in enumerate((d.get("tab_item") or [])[:6]):
        print("  tab", i, {k: t.get(k) for k in ("tab_type", "client_tab_type", "title", "bookstore_id", "has_more", "next_offset")})
