#!/usr/bin/env python3
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)

def raw(key, cat=0, algo=None, offset=0, session=None, crt=None):
    spec = F.FanqieClient.resolve_app_rank(key)
    gs = F.APP_RANK_GROUPS[spec["group"]]
    p = {
        "change_type": 1, "offset": offset, "limit": 30,
        "cell_id": gs["cell_id"], "algo_type": algo or spec["algo"],
        "category_id": cat, "list_type": gs["list_type"],
        "gender_list_type": gs["gender_list_type"], "genre_type": gs["genre_type"],
    }
    if session:
        p["session_id"] = session
    if crt:
        p["client_req_type"] = crt
    j = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", p)
    d = j.get("data") or {}
    return d, d.get("cell_view") or {}

for key in ("app_reading", "female_reading", "pub_reading", "app_peak", "female_recommend"):
    d, cv = raw(key)
    url = urllib.parse.unquote(cv.get("cell_url") or "")
    print("\n", key, "cell", cv.get("cell_name"), "cell_url_len", len(url))
    # 内层 url= 之后的查询参数
    idx = url.find("rank-list.html?")
    if idx >= 0:
        q = urllib.parse.parse_qs(url[idx + len("rank-list.html?"):])
        for k in ("main_algo_type", "main_algo_name", "sub_algo_type", "sub_algo_name",
                  "category_id_list", "category_name_list", "gender", "cell_gender"):
            if k in q:
                print("  ", k, "=", q[k][0])
    else:
        print("  ", url[:500])

for algo, cat in ((135, 37), (116, 37), (135, 511), (108, 37)):
    d0, cv0 = raw("app_reading", cat, algo, 0, crt=1)
    sess = d0.get("session_id")
    ids0 = {b.get("book_id") for b in cv0.get("book_data") or []}
    d1, cv1 = raw("app_reading", cat, algo, d0.get("next_offset") or 0, sess, 2)
    ids1 = {b.get("book_id") for b in cv1.get("book_data") or []}
    print("\nPAGE", algo, cat, "cell", cv0.get("cell_name"), "n0", len(ids0),
          "more0", d0.get("has_more"), "next0", d0.get("next_offset"),
          "n1", len(ids1), "new1", len(ids1 - ids0), "more1", d1.get("has_more"),
          "next1", d1.get("next_offset"), "top1", [b.get("book_name") for b in (cv1.get("book_data") or [])[:2]])
