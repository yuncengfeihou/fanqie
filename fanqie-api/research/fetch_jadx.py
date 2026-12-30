#!/usr/bin/env python3
"""下载并解压 JADX CLI 到 research/tools/jadx/（仅分析用，不随工具运行）。"""
import json
import sys
import zipfile
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
TOOLS = HERE / "tools"
TOOLS.mkdir(exist_ok=True)
ZIP = TOOLS / "jadx.zip"
OUT = TOOLS / "jadx"
URL = "https://github.com/skylot/jadx/releases/latest"


def fetch(url, **kw):
    last = None
    for i in range(4):
        try:
            r = requests.get(url, timeout=60, headers=kw.pop("headers", {}), stream=kw.pop("stream", False))
            if r.status_code in (403, 429):
                raise RuntimeError("rate limit/forbidden: %s" % r.text[:300])
            r.raise_for_status()
            return r
        except Exception as exc:
            last = exc
            print("retry", i + 1, exc, file=sys.stderr, flush=True)
    raise last


if OUT.exists() and (OUT / "bin" / "jadx").exists():
    print("already", OUT)
    raise SystemExit(0)

meta = fetch(URL, headers={"User-Agent": "Mozilla/5.0"})
final_url = meta.url
tag = final_url.rstrip("/").split("/")[-1]
version = tag.lstrip("v")
print("release", tag, final_url)
candidate = "https://github.com/skylot/jadx/releases/download/%s/jadx-%s.zip" % (tag, version)
print("asset", candidate)
if not ZIP.exists():
    r = fetch(candidate, stream=True, headers={"User-Agent": "Mozilla/5.0"})
    tmp = ZIP.with_suffix(".part")
    with tmp.open("wb") as f:
        total = 0
        for chunk in r.iter_content(1024 * 256):
            if chunk:
                f.write(chunk)
                total += len(chunk)
    tmp.replace(ZIP)
    print("downloaded", total)
with zipfile.ZipFile(ZIP) as z:
    root = OUT
    root.mkdir(exist_ok=True)
    z.extractall(root)
    print("files", len(z.namelist()))
print("ready", OUT)
