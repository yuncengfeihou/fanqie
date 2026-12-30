#!/usr/bin/env python3
import re
from pathlib import Path

import requests

OUT = Path(r"<project>\research\audit\h5")
runtime = (OUT / "script_04.js").read_text(encoding="utf-8", errors="replace")
chunks = dict(re.findall(r"(\d+):\"([0-9a-f]{20})\"", runtime))
print("chunks", chunks)
base = "https://lf-fe.fqnovelstatic.com/obj/novel-fanqie-fe/novel-dragon/feoffline/drweb/js/"
s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0"})
for cid, h in chunks.items():
    url = "%s%s.%s.js" % (base, cid, h)
    try:
        r = s.get(url, timeout=45)
        print(cid, r.status_code, len(r.content))
        if r.ok:
            (OUT / ("chunk_%s.js" % cid)).write_bytes(r.content)
    except Exception as exc:
        print(cid, "ERR", exc)
