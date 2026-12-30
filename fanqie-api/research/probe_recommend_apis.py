#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=3)
BOOK = "7297316760233970688"
cases = [
    ("related_book", "/reading/bookapi/detail/related_book/v1/", {"book_id": BOOK}),
    ("plan_new", "/reading/bookapi/plan/v1/", {"scene": 10, "from": "pk_new_book"}),
    ("lastpage", "/reading/reader/book/lastpage/recommend/v1/", {
        "book_id": BOOK, "offset": 0, "limit": 10}),
    ("reader_recommend", "/reading/reader/recommend/book/", {
        "book_id": BOOK, "book_num": 10, "offset": 0, "enable_page": 1}),
    ("recommend_data_plan", "/reading/reader/book/recommend_data_plan/v1/", {"book_id": BOOK}),
    ("bookshelf_recommend", "/reading/bookapi/bookshelf/recommend/v1/", {
        "offset": 0, "limit": 10}),
    ("ranklist_sequence", "/reading/bookapi/ranklist/sequence/v1/", {
        "offset": 0, "limit": 10}),
    ("ranklist_random", "/reading/bookapi/ranklist/random/v1/", {
        "offset": 0, "limit": 10}),
    ("recommend_info", "/app/book/recommend_info/v1/", {"book_id": BOOK}),
    ("category_booklist", "/reading/bookapi/category/booklist/v1/", {
        "category_id": 1140, "gender": 1, "offset": 0, "limit": 10}),
    ("category_newbooklist", "/reading/bookapi/category/newbooklist/v1/", {
        "category_id": 1140, "gender": 1, "offset": 0, "limit": 10}),
    ("surl_recommend", "/reading/bookapi/surl/recommend/v1/", {"book_id": BOOK}),
]

def brief(value, depth=0):
    if depth > 2:
        return type(value).__name__
    if isinstance(value, dict):
        keys = list(value.keys())
        return {k: brief(value[k], depth + 1) for k in keys[:12]}
    if isinstance(value, list):
        return ["list", len(value), brief(value[0], depth + 1) if value else None]
    if isinstance(value, str):
        return value[:80]
    return value

for label, path, params in cases:
    try:
        j = c._app_get(path, params)
        item = {"label": label, "code": j.get("code"), "message": j.get("message"),
                "top_keys": sorted(j.keys())}
        d = j.get("data")
        item["data"] = brief(d)
        if isinstance(d, dict):
            item["data_keys"] = sorted(d.keys())
        print(json.dumps(item, ensure_ascii=False)[:2200])
    except Exception as exc:
        print(label, "ERR", repr(exc))
