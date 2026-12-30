#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)


def landing(extra):
    j = c._app_get("/reading/bookapi/new_category/landing/v/", extra)
    d = j.get("data") or {}
    return j, d


base = {
    "category_id": "326956014",
    "query_gender": 2,
    "genre_type": 0,
    "category_type": 7,
    "category_new_page_715": 1,
    "source": "front_category",
    "selected_items": "326956014",
    "selected_item_from_front_page": "326956014",
    "offset": 0,
    "limit": 20,
}
for label, extra in [
    ("base_qg2", {}),
    ("qg1", {"query_gender": 1}),
    ("qg0", {"query_gender": 0}),
    ("no_qg", {"query_gender": None}),
    ("no_type", {"category_type": None}),
    ("no_newflag", {"category_new_page_715": None}),
    ("status_end", {"selected_items": "326956014,creation_status_end"}),
    ("word_gte300", {"selected_items": "326956014,word_num_gte300"}),
    ("old_1140", {"category_id": "1140", "category_type": None, "selected_items": None,
                  "selected_item_from_front_page": None, "category_new_page_715": None,
                  "source": None, "query_gender": 1}),
]:
    p = dict(base)
    for k, v in extra.items():
        if v is None:
            p.pop(k, None)
        else:
            p[k] = v
    try:
        j, d = landing(p)
        category = d.get("category") or {}
        print("\n==", label, "== code", j.get("code"), "keys", sorted(d.keys()))
        print("cat", category.get("id"), category.get("name"), category.get("gender"),
              "desc", str(category.get("description") or "")[:60])
        print("books", len(d.get("book_info") or []), "has_more", d.get("has_more"),
              "offset", d.get("offset"), "session", d.get("session_id"))
        print("top", [b.get("book_name") for b in (d.get("book_info") or [])[:3]],
              "cats", [b.get("category") for b in (d.get("book_info") or [])[:3]])
        print("rule", json.dumps(d.get("rule"), ensure_ascii=False)[:500])
    except Exception as exc:
        print(label, "ERR", repr(exc))
