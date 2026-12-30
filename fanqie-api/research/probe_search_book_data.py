#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
j = c._app_get("/reading/bookapi/search/tab/v/", {"query": "斗破", "offset": 0, "tab_type": 3})
for tab in j.get("search_tabs") or []:
    if tab.get("tab_type") == 3:
        for ix, item in enumerate((tab.get("data") or [])[:2]):
            bd = item.get("book_data")
            print("ITEM", ix, "keys", sorted(item.keys()))
            print("book_data type", type(bd).__name__)
            if isinstance(bd, list):
                print("book_data len", len(bd))
                for i, x in enumerate(bd[:2]):
                    print("  ", i, type(x).__name__, sorted(x.keys()) if isinstance(x, dict) else x)
                    if isinstance(x, dict):
                        print("   preview", json.dumps({k: x.get(k) for k in (
                            "book_id", "book_name", "author", "category", "abstract", "score",
                            "read_count", "word_number", "thumb_url", "creation_status")},
                            ensure_ascii=False)[:1000])
            elif isinstance(bd, dict):
                print("book_data keys", sorted(bd.keys()))
            print("cell_name", item.get("cell_name"), "book_id", item.get("book_id"))
