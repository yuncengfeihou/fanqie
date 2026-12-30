#!/usr/bin/env python3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)


def raw(key, offset, session, crt):
    spec = F.FanqieClient.resolve_app_rank(key)
    gs = F.APP_RANK_GROUPS[spec["group"]]
    params = {
        "change_type": 1, "offset": offset, "limit": 30,
        "cell_id": gs["cell_id"], "algo_type": spec["algo"],
        "category_id": 0, "list_type": gs["list_type"],
        "gender_list_type": gs["gender_list_type"], "genre_type": gs["genre_type"],
        "client_req_type": crt,
    }
    if session:
        params["session_id"] = session
    j = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", params)
    d = j.get("data") or {}
    return d, (d.get("cell_view") or {}).get("book_data") or []


for key in sys.argv[1:] or ["app_recommend"]:
    print("====", key)
    d, page = raw(key, 0, None, 1)
    session = d.get("session_id")
    seen = set()
    next_offset = 0
    stalls = 0
    for page_no in range(1, 81):
        if page_no > 1:
            d, page = raw(key, next_offset, session, 2)
        ids = [str(b.get("book_id")) for b in page]
        new = sum(1 for x in ids if x not in seen)
        seen.update(ids)
        if page_no <= 2 or page_no % 10 == 0 or new == 0:
            print("page", page_no, "offset", next_offset, "n", len(ids), "new", new,
                  "total", len(seen), "more", d.get("has_more"), "next", d.get("next_offset"))
        if not ids or new == 0:
            stalls += 1
            if stalls >= 2:
                print("STOP at", next_offset, "total", len(seen))
                break
        else:
            stalls = 0
        new_next = d.get("next_offset")
        if new_next is None or new_next == next_offset:
            print("NO NEXT at", next_offset, "total", len(seen))
            break
        next_offset = new_next
        time.sleep(0.08)
    else:
        print("CAP reached, total", len(seen), "next", next_offset)
