#!/usr/bin/env python3
"""Scan the extracted new APK DEX files for comment/review/rating/time clues.

Usage: python research/audit_new_strings.py
Reads research/audit/dex_new/classes*.dex (temporary extraction, not committed).
Outputs TSV files under research/audit/new_apk/.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import Dex  # noqa: E402

DEX_DIR = HERE / "audit" / "dex_new"
OUT_DIR = HERE / "audit" / "new_apk"
OUT_DIR.mkdir(parents=True, exist_ok=True)

GROUPS = {
    "comment_routes": re.compile(r"^/(?:reading|novel|api|ugc|app|comment|service|share|book|rank|search|user|passport|aweme|article|video)[^\s]*", re.I),
    "fields": re.compile(r"^(?:[a-z][a-z0-9_]{2,}|[A-Z][A-Za-z0-9]{2,})$"),
    "chinese": re.compile(r"[\u4e00-\u9fff]"),
}

FIELD_KEYS = re.compile(
    r"(comment|review|rating|score|evaluat|praise|critic|reply|digg|like_count|create_time|created_time|"
    r"update_time|updated_time|publish_time|published_time|online_time|first_online|first_publish|"
    r"last_update|last_chapter|latest_chapter|serial_count|word_count|book_status|creation_status|"
    r"audit_time|release_time|issue_time|chapter_update|modify_time|modified_time|gmt_create|gmt_modified)",
    re.I,
)
CN_KEYS = re.compile(r"(点评|书评|评论|评分|打分|人点评|万人点评|创建时间|更新时间|最后更新|最近更新|首发|上线时间|完结时间|章节更新|条评论|个评论)")

ROUTE_KEYS = re.compile(r"(comment|review|rating|evaluate|score|praise|reply|detail|book_info|bookinfo|ugc|feedback)", re.I)


def main() -> int:
    routes = {}
    fields = {}
    chinese = {}
    for dex_path in sorted(DEX_DIR.glob("classes*.dex")):
        dex = Dex(dex_path.read_bytes())
        for s in dex.all_strings():
            if not s:
                continue
            if s.startswith("/") and len(s) < 240 and GROUPS["comment_routes"].match(s):
                if ROUTE_KEYS.search(s):
                    routes.setdefault(s, dex_path.name)
                continue
            if FIELD_KEYS.search(s) and len(s) <= 80 and GROUPS["fields"].match(s):
                fields.setdefault(s, dex_path.name)
                continue
            if len(s) <= 80 and CN_KEYS.search(s) and GROUPS["chinese"].search(s):
                chinese.setdefault(s, dex_path.name)
    for name, mapping in (("comment_related_routes.tsv", routes), ("comment_time_fields.tsv", fields),
                          ("comment_time_chinese.tsv", chinese)):
        target = OUT_DIR / name
        with target.open("w", encoding="utf-8", newline="\n") as fh:
            for value in sorted(mapping, key=lambda x: (x.lower(), x)):
                fh.write(f"{value}\t{mapping[value]}\n")
        print(name, len(mapping))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
