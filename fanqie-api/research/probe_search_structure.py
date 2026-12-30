#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
for offset in (0, 10):
    j = c._app_get("/reading/bookapi/search/tab/v/", {
        "query": "斗破", "offset": offset, "tab_type": 3})
    tabs = j.get("search_tabs") or []
    print("\nOFFSET", offset, "code", j.get("code"), "tabs", len(tabs), "selected", j.get("selected_tab_idx"))
    for t in tabs:
        data = t.get("data")
        print(" tab keys", sorted(t.keys()), "tab_type", t.get("tab_type"), "tab_name", t.get("tab_name"),
              "data_type", type(data).__name__, "data_len", len(data) if isinstance(data, list) else None)
        if isinstance(data, list) and data:
            b = data[0]
            print("  first result keys", sorted(b.keys()))
            print("  first summary", json.dumps({k: b.get(k) for k in (
                "book_id", "book_name", "author", "category", "abstract", "score", "read_count",
                "read_count_text", "word_number", "thumb_url", "creation_status", "status")}, ensure_ascii=False)[:1000])
            bd = b.get("book_data")
            print("  book_data type", type(bd).__name__)
            if isinstance(bd, dict):
                print("  book_data keys", sorted(bd.keys()))
                print("  book_data preview", json.dumps({k: bd.get(k) for k in (
                    "book_id", "book_name", "author", "category", "abstract", "score",
                    "read_count", "word_number", "thumb_url", "creation_status")},
                    ensure_ascii=False)[:1200])
        print("  tab other fields", {k: v for k, v in t.items() if k not in ("data",)})
