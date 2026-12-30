#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=3)
ok = 0
fail = 0
for row in F.FanqieClient.app_rank_catalog():
    try:
        r = c.app_rank_books(row["key"], group=row.get("group"), limit=2)
        got = r["rank"].get("cell_name")
        cats = len(r.get("categories") or [])
        print("OK  %-26s %-11s %-8s n=%d cats=%d" % (
            row["key"], row.get("group"), got, len(r["books"]), cats))
        ok += 1
    except Exception as exc:
        print("ERR %-26s %-11s %r" % (row["key"], row.get("group"), exc))
        fail += 1
print("TOTAL", ok, "FAIL", fail)
