#!/usr/bin/env python3
import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
print("== all app ranks ==")
for spec in F.APP_RANKS:
    try:
        r = c.app_rank_books(spec["key"], limit=30)
        print("%-18s %-7s n=%-2d more=%-5s next=%-3s rv=%r" % (
            spec["key"], spec["group"], len(r["books"]), r["has_more"],
            r["next_offset"], r.get("rank_version")))
    except Exception as exc:
        print(spec["key"], "ERR", repr(exc))

print("\n== rank_with_category_data for app_reading ==")
raw = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", {
    "change_type": 1, "offset": 0, "limit": 30, "cell_id": "7012498777642631182",
    "algo_type": 111, "category_id": 0, "list_type": "daily",
    "gender_list_type": 2, "genre_type": 0})
data = raw.get("data") or {}
cv = data.get("cell_view") or {}
rcd = cv.get("rank_with_category_data") or {}
for k, v in rcd.items():
    print("KEY", k, type(v).__name__)
    if isinstance(v, list):
        print("  len", len(v))
        if v:
            print("  first", json.dumps(v[0], ensure_ascii=False)[:1500])
            if len(v) > 1:
                print("  second", json.dumps(v[1], ensure_ascii=False)[:800])
    else:
        print("  value", json.dumps(v, ensure_ascii=False)[:2000])

print("\n== cell_url decoded ==")
url = cv.get("cell_url") or ""
print(urllib.parse.unquote(urllib.parse.unquote(url))[:2000])

print("\n== data keys/scalars ==")
print({k: v for k, v in data.items() if not isinstance(v, (dict, list))})
print("cv remaining keys:", [k for k in cv if k not in ("book_data", "rank_with_category_data")])
