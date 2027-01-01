#!/usr/bin/env python3
"""7.5.1.32 focused DEX/asset string inventory (read-only)."""
from __future__ import annotations

import collections
import json
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1]
sys.path.insert(0, str(RESEARCH))
from dex_inspect import iter_dex  # noqa: E402

APK = Path(sys.argv[1])
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE
OUT.mkdir(parents=True, exist_ok=True)

ROUTE_RE = re.compile(
    r"^/(?:reading|reading_offline|api|aweme|passport|webcast|service|ies|ugc|user|im|"
    r"comment|video|share|article|novel|book|search|rank|author|activity|dragon|"
    r"community|forum|square|topic|bookmall|reader)[A-Za-z0-9_./{}%:$\-]*$"
)
URL_RE = re.compile(r"https?://[^\s\"'<>\\)\]}]+")
KEYWORDS = (
    "bookmall", "cell/change", "cell_id", "cell_name", "cell_selector", "cell_data",
    "new_category", "category_new_page", "new_category_tab", "category_id",
    "category_type", "selected_items", "selected_item_from_front_page",
    "rank_list", "rank_list_type", "rank_version", "rankMold", "algo_type",
    "main_algo_type", "sub_algo_type", "genre_tab", "gender_list_type",
    "client_req_type", "rank_sub_info_id",
    "forum", "square", "community", "ugc", "topic", "forum/square", "mixed",
    "广场", "综合", "书荒", "话题", "社区", "讨论", "创作",
    "tab_type", "search_source_id", "clicked_content",
)
KW_RE = re.compile("|".join(re.escape(k) for k in KEYWORDS), re.I)
NUM_RE = re.compile(r"^[0-9]{17,20}$")

routes = set()
urls = set()
hits = set()
ids = set()
route_src = collections.defaultdict(set)
hit_src = collections.defaultdict(set)
dex_counts = {}

for dex_name, dex in iter_dex(str(APK)):
    count = 0
    for s in dex.all_strings():
        if not s:
            continue
        count += 1
        if ROUTE_RE.match(s) and len(s) <= 300:
            routes.add(s)
            route_src[s].add(dex_name)
        if "http://" in s or "https://" in s:
            for m in URL_RE.findall(s):
                if len(m) < 600:
                    urls.add(m.rstrip(".,;"))
        if NUM_RE.match(s):
            ids.add(s)
        if len(s) <= 160 and KW_RE.search(s):
            hits.add(s)
            hit_src[s].add(dex_name)
    dex_counts[dex_name] = count

routes = sorted(routes)
urls = sorted(urls)
hits = sorted(hits)
(OUT / "routes.txt").write_text("\n".join(routes) + "\n", encoding="utf-8")
(OUT / "urls.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")
(OUT / "keyword_hits.txt").write_text("\n".join(hits) + "\n", encoding="utf-8")
(OUT / "numeric_ids.txt").write_text("\n".join(sorted(ids)) + "\n", encoding="utf-8")

# group hits by topic for quick reading
topics = {
    "rank": re.compile(r"rank|cell|algo|genre_tab|client_req_type", re.I),
    "category": re.compile(r"categor|selected_items|new_category|category_type", re.I),
    "forum": re.compile(r"forum|square|community|ugc|topic|广场|综合|书荒|话题|社区|讨论|创作", re.I),
}
for name, rx in topics.items():
    rows = sorted(s for s in hits if rx.search(s))
    (OUT / f"hits_{name}.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")

hosts = collections.Counter()
for u in urls:
    try:
        h = urlsplit(u).hostname or ""
    except ValueError:
        h = ""
    if h:
        hosts[h] += 1
(OUT / "hosts.txt").write_text(
    "\n".join("%d\t%s" % (n, h) for h, n in hosts.most_common()) + "\n", encoding="utf-8")

summary = {
    "apk": str(APK),
    "dex_counts": dex_counts,
    "dex_string_total": sum(dex_counts.values()),
    "routes": len(routes),
    "urls": len(urls),
    "keyword_hits": len(hits),
    "numeric_ids": len(ids),
    "route_src": {r: sorted(v) for r, v in route_src.items()},
    "hit_src": {h: sorted(v) for h, v in hit_src.items()},
}
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in summary.items() if k not in ("dex_counts", "route_src", "hit_src")},
                 ensure_ascii=False, indent=2))
print("OUT", OUT)
