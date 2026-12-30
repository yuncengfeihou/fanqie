#!/usr/bin/env python3
"""实测 App 榜单 cell/change 的分页字段与下一轮参数。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402


def summarize(node, depth=0, maxdepth=2):
    if isinstance(node, dict):
        if depth >= maxdepth:
            return {"<dict>": list(node.keys())[:20]}
        return {k: summarize(v, depth + 1, maxdepth) for k, v in node.items()
                if k not in ("book_data", "cell_view_list", "cell_data", "submodules", "tab_list")}
    if isinstance(node, list):
        return {"<list>": len(node), "first_keys": list(node[0].keys())[:20] if node and isinstance(node[0], dict) else None}
    if isinstance(node, str) and len(node) > 160:
        return node[:160] + "..."
    return node


client = F.FanqieClient(timeout=30, retries=4)
base = {
    "change_type": 1, "cell_id": "7012498777642631182", "algo_type": 111,
    "category_id": 0, "list_type": "daily", "gender_list_type": 2,
    "genre_type": 0, "offset": 0, "limit": 30,
}
r1 = client._app_get("/reading/bookapi/bookmall/cell/change/v1/", dict(base))
data = r1.get("data") or {}
print("TOP KEYS", sorted(r1.keys()))
print("DATA KEYS", sorted(data.keys()))
print("DATA SUMMARY", json.dumps(summarize(data), ensure_ascii=False, indent=2)[:4000])
cv = data.get("cell_view") or {}
print("CV KEYS", sorted(cv.keys()))
print("CV SUMMARY", json.dumps(summarize(cv, 0, 1), ensure_ascii=False, indent=2)[:3000])
ids1 = [b.get("book_id") for b in (cv.get("book_data") or [])]
print("CV books", len(ids1), ids1[:5])
name1 = cv.get("cell_name")

rank_version = data.get("rank_version") or cv.get("rank_version")
session_id = data.get("session_id") or cv.get("session_id")
next_offset = data.get("next_offset", cv.get("next_offset"))
override = data.get("override_params")
print("TOKENS", {"rank_version": rank_version, "session_id": session_id,
                 "next_offset": next_offset, "override_params": override,
                 "cv_next_offset": cv.get("next_offset"), "cv_has_more": cv.get("has_more")})

variants = [
    ("offset30", {"offset": 30}),
    ("page1_offset0", {"page": 1, "offset": 0}),
    ("page1_offset30", {"page": 1, "offset": 30}),
    ("offset30_rank", {"offset": 30, "rank_version": rank_version} if rank_version is not None else None),
    ("offset30_session", {"offset": 30, "session_id": session_id} if session_id is not None else None),
    ("page1_rank", {"page": 1, "rank_version": rank_version} if rank_version is not None else None),
    ("page1_session", {"page": 1, "session_id": session_id} if session_id is not None else None),
    ("offset30_both", {"offset": 30, "rank_version": rank_version, "session_id": session_id}
     if rank_version is not None and session_id is not None else None),
    ("limit100", {"offset": 0, "limit": 100}),
    ("page2", {"page": 2, "offset": 0}),
    ("offset60", {"offset": 60}),
]
for label, extra in variants:
    if extra is None:
        continue
    p = dict(base)
    p.update(extra)
    try:
        j = client._app_get("/reading/bookapi/bookmall/cell/change/v1/", p)
        d = j.get("data") or {}
        c = d.get("cell_view") or {}
        ids = [b.get("book_id") for b in (c.get("book_data") or [])]
        same_prefix = ids1[:3] == ids[:3]
        overlap = len(set(ids1) & set(ids))
        print(label, "code", j.get("code"), "cell", c.get("cell_name"),
              "n", len(ids), "samePrefix", same_prefix, "overlap", overlap,
              "data_next", d.get("next_offset"), "page", d.get("page"), "has", d.get("has_more"),
              "cv_next", c.get("next_offset"), "ids", ids[:4],
              "data_keys", sorted(d.keys()))
    except Exception as exc:
        print(label, "ERR", repr(exc))
