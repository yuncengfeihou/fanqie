#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
keys = ["app_recommend", "app_completed", "app_popular",
        "female_recommend", "female_completed", "female_popular", "pub_recommend"]
for key in keys:
    p0 = c.app_rank_books(key, offset=0, limit=30)
    ids0 = {b["book_id"] for b in p0["books"]}
    print("\n", key, "p0", len(ids0), "more", p0["has_more"], "next", p0["next_offset"])
    for off in (30, 60):
        p = c.app_rank_books(key, offset=off, limit=30)
        ids = {b["book_id"] for b in p["books"]}
        print("  off", off, "n", len(ids), "new", len(ids - ids0), "overlap0", len(ids & ids0),
              "more", p["has_more"], "next", p["next_offset"],
              "top", [b["title"] for b in p["books"][:2]])
