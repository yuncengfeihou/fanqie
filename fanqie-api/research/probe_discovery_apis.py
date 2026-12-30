#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
BOOK = "7297316760233970688"


def show(label, path, params):
    try:
        j = c._app_get(path, params)
        print("\n==", label, "code", j.get("code"), "message", j.get("message"), "keys", sorted(j.keys()))
        d = j.get("data")
        if isinstance(d, dict):
            print("data keys", sorted(d.keys()))
            print(json.dumps(d, ensure_ascii=False)[:1800])
        elif isinstance(d, list):
            print("data list", len(d), json.dumps(d[:2], ensure_ascii=False)[:1200])
        else:
            print("data", str(d)[:600])
        return j
    except Exception as exc:
        print("\n==", label, "ERR", repr(exc))
        return None


show("detail", "/reading/bookapi/detail/v1/", {"book_id": BOOK})
show("plan new books", "/reading/bookapi/plan/v1/", {"scene": 10, "from": "pk_new_book"})
for params in ({"q": "斗破"}, {"q": "斗破", "search_source": 0}, {"q": "斗破", "search_source": 1}):
    show("suggest " + str(params), "/reading/bookapi/search/suggest/v/", params)
for params in (
    {"query": "斗破", "offset": 0, "tab_type": 3},
    {"query": "斗破", "offset": 0, "tab_type": 3, "search_source": 0},
    {"query": "斗破", "offset": 0, "tab_type": 3, "search_source": 1},
):
    show("search tab " + str(params), "/reading/bookapi/search/tab/v/", params)
