#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=3)

def call(algo, cat, sub_type=None, sub_id=None, glt=2):
    p = {
        "change_type": 1, "offset": 0, "limit": 30, "cell_id": "7012498777642631182",
        "algo_type": algo, "category_id": cat, "list_type": "daily",
        "gender_list_type": glt, "genre_type": 0,
    }
    if sub_type is not None:
        p["rank_sub_info_type"] = sub_type
    if sub_id is not None:
        p["rank_sub_info_id"] = sub_id
    j = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", p)
    d = j.get("data") or {}
    cv = d.get("cell_view") or {}
    books = cv.get("book_data") or []
    cats = {}
    for b in books:
        cats[b.get("category")] = cats.get(b.get("category"), 0) + 1
    return cv.get("cell_name"), len(books), d.get("has_more"), d.get("next_offset"), list(cats.items())[:6], [b.get("book_name") for b in books[:2]]

for algo in (108, 111, 104, 115, 116, 135):
    print("\nALGO", algo)
    for cat in (0, 37, 511):
        try:
            print(" cat", cat, "plain", call(algo, cat))
        except Exception as exc:
            print(" cat", cat, "plain ERR", repr(exc))
    for st in (0, 1, 2, 3):
        try:
            print(" cat37 sub_type", st, call(algo, 37, sub_type=st, sub_id=37))
        except Exception as exc:
            print(" cat37 sub_type", st, "ERR", repr(exc))
