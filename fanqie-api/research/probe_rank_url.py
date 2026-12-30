#!/usr/bin/env python3
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
raw = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", {
    "change_type": 1, "offset": 0, "limit": 30, "cell_id": "7012498777642631182",
    "algo_type": 111, "category_id": 0, "list_type": "daily",
    "gender_list_type": 2, "genre_type": 0,
})
cell_url = ((raw.get("data") or {}).get("cell_view") or {}).get("cell_url") or ""
print("RAW LEN", len(cell_url))
print(cell_url)
print("\nDECODE ONCE")
print(urllib.parse.unquote(cell_url))
