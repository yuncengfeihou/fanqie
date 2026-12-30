#!/usr/bin/env python3
"""深挖 App 榜单分页：初屏 has_more=true 的榜能翻多深？"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)

def raw(key, offset=0, limit=30, session=None, crt=1):
    spec = F.FanqieClient.resolve_app_rank(key)
    gs = F.APP_RANK_GROUPS[spec["group"]]
    params = {
        "change_type": 1, "offset": offset, "limit": limit,
        "cell_id": gs["cell_id"], "algo_type": spec["algo"],
        "category_id": 0, "list_type": gs["list_type"],
        "gender_list_type": gs["gender_list_type"], "genre_type": gs["genre_type"],
        "client_req_type": crt,
    }
    if session:
        params["session_id"] = session
    j = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", params)
    d = j.get("data") or {}
    cv = d.get("cell_view") or {}
    return j, d, cv

print("== initial has_more scan ==")
more_keys = []
for spec in F.APP_RANKS:
    key = spec["key"]
    try:
        j, d, cv = raw(key)
        more = bool(d.get("has_more"))
        print("%-18s n=%2d more=%-5s next=%s" % (
            key, len(cv.get("book_data") or []), more, d.get("next_offset")))
        if more:
            more_keys.append(key)
    except Exception as exc:
        print(key, "ERR", repr(exc))

print("\n== deep pages ==", more_keys)
for key in more_keys:
    j, d, cv = raw(key)
    session = d.get("session_id")
    seen = set()
    books = cv.get("book_data") or []
    for b in books:
        seen.add(str(b.get("book_id")))
    next_offset = d.get("next_offset")
    print("\n", key, "start n", len(books), "next", next_offset)
    for i in range(9):
        if next_offset is None:
            break
        try:
            j, d, cv = raw(key, offset=next_offset, session=session, crt=2)
        except Exception as exc:
            print("  off", next_offset, "ERR", repr(exc))
            break
        page = cv.get("book_data") or []
        ids = [str(b.get("book_id")) for b in page]
        new = sum(1 for x in ids if x not in seen)
        seen.update(ids)
        print("  off", next_offset, "n", len(ids), "new", new, "total_unique", len(seen),
              "more", d.get("has_more"), "next", d.get("next_offset"),
              "top", [b.get("book_name") for b in page[:2]])
        new_next = d.get("next_offset")
        if not page or new == 0 or new_next == next_offset:
            break
        next_offset = new_next
