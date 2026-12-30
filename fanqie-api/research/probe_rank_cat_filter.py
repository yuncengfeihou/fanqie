#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=3)
keys = ["app_recommend", "app_completed", "app_chasing", "app_darkhorse", "app_peak",
        "app_reading", "app_reputation", "app_highscore", "app_popular", "app_comments",
        "app_hotsearch"]
for key in keys:
    try:
        a = c.app_rank_books(key, limit=2)
        b = c.app_rank_books(key, limit=2, category_id=37)
        ta = [x["book_id"] for x in a["books"]]
        tb = [x["book_id"] for x in b["books"]]
        print("%-16s same=%sA  %s  |  %s" % (
            key, ta == tb, [x["title"] for x in a["books"]],
            [x["title"] for x in b["books"]]))
    except Exception as exc:
        print(key, "ERR", repr(exc))
