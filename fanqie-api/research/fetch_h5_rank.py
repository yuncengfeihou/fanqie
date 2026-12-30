#!/usr/bin/env python3
"""抓取 App 榜单 WebView 的 rank-list.html 及脚本，寻找完整榜单/分页接口。"""
import re
import sys
import urllib.parse
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

OUT = Path(__file__).resolve().parent / "audit" / "h5"
OUT.mkdir(parents=True, exist_ok=True)

client = F.FanqieClient(timeout=30, retries=4)
raw = client._app_get("/reading/bookapi/bookmall/cell/change/v1/", {
    "change_type": 1, "offset": 0, "limit": 30, "cell_id": "7012498777642631182",
    "algo_type": 111, "category_id": 0, "list_type": "daily",
    "gender_list_type": 2, "genre_type": 0,
})
cell_url = ((raw.get("data") or {}).get("cell_view") or {}).get("cell_url") or ""
print("CELL URL", urllib.parse.unquote(cell_url))
url = None
for part in cell_url.split("url="):
    pass
# dragon1967://webview?...&url=<encoded>
query = cell_url.split("?", 1)[1] if "?" in cell_url else ""
decoded_outer = urllib.parse.unquote(query)
for pair in decoded_outer.split("&"):
    if pair.startswith("url=http"):
        url = pair.split("=", 1)[1]
print("PAGE", url)

s = requests.Session()
s.headers.update({"User-Agent": F.WEB_UA, "Referer": "https://fanqienovel.com/"})
r = s.get(url, timeout=45)
print("STATUS", r.status_code, "len", len(r.content), "headers", dict(r.headers))
html_path = OUT / "rank-list.html"
html_path.write_bytes(r.content)
print("SNIPPET", r.text[:1200])
scripts = re.findall(r'<script[^>]+src=["\']([^"\']+)', r.text)
styles = re.findall(r'<link[^>]+href=["\']([^"\']+)', r.text)
print("SCRIPTS", scripts)
print("STYLES", styles)
for i, src in enumerate(scripts):
    full = urllib.parse.urljoin(url, src)
    try:
        rr = s.get(full, timeout=45)
        name = "script_%02d.js" % i
        (OUT / name).write_bytes(rr.content)
        print("saved", name, len(rr.content), full)
    except Exception as exc:
        print("script fail", full, exc)
