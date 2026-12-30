#!/usr/bin/env python3
"""满量盘点 APK：DEX 字符串池 + assets 文本里的路径、URL、数字 ID 与关键词。"""
from __future__ import annotations

import collections
import json
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import iter_dex  # noqa: E402

APK = Path(r"<downloads>\novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk")
OUT = HERE / "audit"
OUT.mkdir(exist_ok=True)

ROUTE_RE = re.compile(r"^/(?:reading|reading_offline|api|aweme|passport|webcast|service|ies|ugc|user|im|comment|video|share|article|novel|book|search|rank|author|activity|dragon)[A-Za-z0-9_./{}%:$\-]*$")
URL_RE = re.compile(r"https?://[^\s\"'<>\\)\]}]+")
URL_IN_TEXT_RE = re.compile(rb"https?://[A-Za-z0-9_.:\-/?=&%#~+@,;!$*'()\[\]]{6,300}")
PATH_IN_TEXT_RE = re.compile(rb"/(?:reading|api|service|aweme|passport|ugc|bookmall|reader|novel)[A-Za-z0-9_./{}\-]{2,200}")
NUM_RE = re.compile(r"^[0-9]{17,20}$")
NUM_IN_TEXT_RE = re.compile(rb"(?<![0-9])([0-9]{18,20})(?![0-9])")
KEYWORDS = (
    "cell_id", "cellid", "cell_name", "cell_sub", "rank_version", "rankversion",
    "algo_type", "algotype", "gender_list", "genderlist", "cell_gender", "cellgender",
    "bookmall", "new_category", "category_id", "categoryid", "rank_list", "ranklist",
    "search_book", "searchbook", "recommend", "related", "similar", "author",
    "topic", "chapter", "book_info", "bookinfo", "tab_type", "tabtype",
    "page_index", "pageindex", "next_offset", "nextoffset", "has_more", "hasmore",
    "cursor", "offset", "limit", "need_cache", "needcache",
)
KEYWORD_RE = re.compile("|".join(KEYWORDS), re.I)

routes = set()
urls = set()
ids = set()
interesting = set()
asset_hits = []
asset_routes = set()
asset_urls = set()
asset_ids = set()
asset_hosts = collections.Counter()
dex_route_sources = {}   # route -> dex name (first)
dex_id_sources = collections.defaultdict(set)
dex_counts = {}

for dex_name, dex in iter_dex(str(APK)):
    count = 0
    for s in dex.all_strings():
        if not s:
            continue
        count += 1
        if ROUTE_RE.match(s) and len(s) <= 300:
            routes.add(s)
            dex_route_sources.setdefault(s, set()).add(dex_name)
        if "http://" in s or "https://" in s:
            for m in URL_RE.findall(s):
                if len(m) < 600:
                    urls.add(m.rstrip(".,;"))
        if NUM_RE.match(s):
            ids.add(s)
            dex_id_sources[s].add(dex_name)
        if len(s) <= 120 and KEYWORD_RE.search(s):
            interesting.add(s)
    dex_counts[dex_name] = count

with zipfile.ZipFile(APK) as z:
    for info in z.infolist():
        name = info.filename
        if not name.startswith("assets/") or name.endswith("/"):
            continue
        low = name.lower()
        if low.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".ttf", ".otf", ".woff", ".woff2", ".mp3", ".mp4", ".ogg", ".aac", ".so")):
            continue
        if info.file_size > 6_000_000:
            continue
        try:
            data = z.read(name)
        except Exception:
            continue
        # 跳过明显二进制（控制字符比例过高）
        sample = data[:4096]
        if sample and sum(1 for b in sample if b < 9 or (13 < b < 32)) > len(sample) * 0.10:
            continue
        for m in URL_IN_TEXT_RE.finditer(data):
            try:
                u = m.group(1).decode("ascii", "ignore")
            except Exception:
                continue
            asset_urls.add(u)
            # 记录来源
            if len(asset_hits) < 8000:
                asset_hits.append((name, "url", u[:240]))
        for m in PATH_IN_TEXT_RE.finditer(data):
            p = m.group(0).decode("ascii", "ignore")
            asset_routes.add(p)
            if len(asset_hits) < 8000:
                asset_hits.append((name, "path", p[:240]))
        for m in NUM_IN_TEXT_RE.finditer(data):
            asset_ids.add(m.group(1).decode("ascii", "ignore"))

routes = sorted(routes)
urls = sorted(urls)
ids = sorted(ids)
interesting = sorted(interesting)
asset_routes = sorted(asset_routes)
asset_urls = sorted(asset_urls)
asset_ids = sorted(asset_ids)

(OUT / "route_inventory.txt").write_text("\n".join(routes) + "\n", encoding="utf-8")
(OUT / "url_inventory.txt").write_text("\n".join(urls) + "\n", encoding="utf-8")
(OUT / "numeric_ids.txt").write_text("\n".join(ids) + "\n", encoding="utf-8")
(OUT / "keyword_strings.txt").write_text("\n".join(interesting) + "\n", encoding="utf-8")
(OUT / "asset_routes.txt").write_text("\n".join(asset_routes) + "\n", encoding="utf-8")
(OUT / "asset_urls.txt").write_text("\n".join(asset_urls) + "\n", encoding="utf-8")
(OUT / "asset_ids.txt").write_text("\n".join(asset_ids) + "\n", encoding="utf-8")
(OUT / "asset_hits.txt").write_text(
    "\n".join("%s\t%s\t%s" % row for row in asset_hits) + "\n", encoding="utf-8")

hosts = collections.Counter()
for u in urls + asset_urls:
    try:
        host = urlsplit(u).hostname or ""
    except ValueError:
        host = ""
    if host:
        hosts[host] += 1

(OUT / "hosts.txt").write_text(
    "\n".join("%d\t%s" % (n, h) for h, n in hosts.most_common()) + "\n", encoding="utf-8")

route_prefix = collections.Counter("/".join(r.split("/")[:3]) for r in routes)
summary = {
    "dex_counts": dex_counts,
    "dex_string_total": sum(dex_counts.values()),
    "routes": len(routes),
    "urls": len(urls),
    "numeric_ids": len(ids),
    "interesting_strings": len(interesting),
    "asset_routes": len(asset_routes),
    "asset_urls": len(asset_urls),
    "asset_ids": len(asset_ids),
    "route_prefix_top": route_prefix.most_common(40),
    "hosts_top": hosts.most_common(50),
}
(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in summary.items()
                  if k not in ("dex_counts",)}, ensure_ascii=False, indent=2))
print("OUT", OUT)
