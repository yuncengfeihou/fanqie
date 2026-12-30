#!/usr/bin/env python3
import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
for glt, label in ((2, "male"), (0, "female")):
    j = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", {
        "change_type": 1, "offset": 0, "limit": 30, "cell_id": "7012498777642631182",
        "algo_type": 111, "category_id": 0, "list_type": "daily",
        "gender_list_type": glt, "genre_type": 0,
    })
    d = j.get("data") or {}
    cv = d.get("cell_view") or {}
    print("\n=====", label, "cv keys", sorted(cv.keys()))
    for k in cv:
        if "categor" in k.lower() or "rank" in k.lower() or "sub" in k.lower():
            v = cv[k]
            print(" CV", k, type(v).__name__, json.dumps(v, ensure_ascii=False)[:1800])
    rcd = cv.get("rank_with_category_data")
    if isinstance(rcd, dict):
        print(" RCD keys", sorted(rcd.keys()))
        for k, v in rcd.items():
            print("  RCD", k, json.dumps(v, ensure_ascii=False)[:1800])
    url = urllib.parse.unquote(cv.get("cell_url") or "")
    print(" URL", url[:2500])
