#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=3)

def call(extra):
    p = {"query": "斗破", "offset": 0, "tab_type": 3}
    p.update(extra)
    j = c._app_get("/reading/bookapi/search/tab/v/", p)
    tab = next((t for t in j.get("search_tabs") or [] if t.get("tab_type") == 3), {})
    books = []
    for item in tab.get("data") or []:
        bd = item.get("book_data")
        if isinstance(bd, list):
            books.extend(x.get("book_id") for x in bd if isinstance(x, dict))
        elif isinstance(bd, dict):
            books.append(bd.get("book_id"))
    return j, tab, books

j0, tab0, books0 = call({"offset": 0})
print("top keys", sorted(j0.keys()))
print("selected tab idx", j0.get("selected_tab_idx"))
print("tab0 keys", sorted(tab0.keys()))
for k in ("search_id", "passback", "plan_id", "query", "next_offset", "has_more", "search_scene", "search_target_channel"):
    print(" tab0", k, repr(tab0.get(k))[:200])
print("books0", books0[:2], len(books0))
sid = tab0.get("search_id") or j0.get("search_id")
passback = tab0.get("passback") or j0.get("passback")
for label, extra in [
    ("offset_only", {"offset": 10}),
    ("snake_ids", {"offset": 10, "search_id": sid, "passback": passback}),
    ("camel_ids", {"offset": 10, "searchId": sid, "passback": passback}),
    ("snake_count", {"offset": 10, "search_id": sid, "passback": passback, "count": 10}),
    ("snake_source0", {"offset": 10, "search_id": sid, "passback": passback, "search_source": 0}),
    ("snake_source1", {"offset": 10, "search_id": sid, "passback": passback, "search_source": 1}),
]:
    try:
        j, tab, books = call(extra)
        print(label, "next", tab.get("next_offset"), "more", tab.get("has_more"),
              "n", len(books), "overlap", len(set(books0) & set(books)), "first", books[:2])
    except Exception as exc:
        print(label, "ERR", repr(exc))
