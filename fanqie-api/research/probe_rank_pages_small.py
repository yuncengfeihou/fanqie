#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)


def raw_rank(gender_list_type, algo, offset, limit, session=None, client_req_type=1):
    p = {
        "change_type": 1, "offset": offset, "limit": limit,
        "cell_id": "7012498777642631182", "algo_type": algo,
        "category_id": 0, "list_type": "daily",
        "gender_list_type": gender_list_type, "genre_type": 0,
        "client_req_type": client_req_type,
    }
    if session:
        p["session_id"] = session
    j = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", p)
    d = j.get("data") or {}
    cv = d.get("cell_view") or {}
    return j, d, cv


for label, glt, algo in [("male_reading", 2, 111), ("female_reading", 0, 111),
                         ("male_peak", 2, 200), ("male_popular", 2, 146),
                         ("male_recommend", 2, 101), ("male_completed", 2, 100),
                         ("female_recommend", 0, 101)]:
    print("\n==", label, "==")
    j, d, cv = raw_rank(glt, algo, 0, 12)
    sess = d.get("session_id")
    print("init n", len(cv.get("book_data") or []), "has_more", d.get("has_more"),
          "next", d.get("next_offset"), "rv", d.get("rank_version"), "session", sess,
          "client", j.get("code"), cv.get("cell_name"))
    first = {b.get("book_id") for b in (cv.get("book_data") or [])}
    for off, crt in [(12, 2), (24, 2), (36, 2), (30, 2)]:
        j, d, cv = raw_rank(glt, algo, off, 12, sess, crt)
        ids = {b.get("book_id") for b in (cv.get("book_data") or [])}
        print(" off", off, "crt", crt, "n", len(ids), "new", len(ids - first),
              "has_more", d.get("has_more"), "next", d.get("next_offset"),
              "top", [b.get("book_name") for b in (cv.get("book_data") or [])[:2]])
