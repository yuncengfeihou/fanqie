#!/usr/bin/env python3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=3)
for key in ("category_tab_v2", "category_tab"):
    for v in range(0, 8):
        d = c._app_get("/reading/bookapi/new_category/front/v/", {key: v}).get("data") or {}
        rows = d.get("down_category") or []
        print(key, v, "down", len(rows), "names", [x.get("name") for x in rows[:4]],
              "hot", len(d.get("hot_category") or []))
