#!/usr/bin/env python3
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)


def fetch(extra):
    j = c._app_get("/reading/bookapi/new_category/front/v/", extra or None)
    d = j.get("data") or {}
    def names(rows, n=3):
        return [str((r or {}).get("name") or (r or {}).get("tabName") or (r or {}).get("categoryName") or (r or {}).get("title") or "") for r in (rows or [])[:n]]
    down = d.get("down_category") or []
    hot = d.get("hot_category") or []
    sig = {
        "code": j.get("code"),
        "keys": sorted(d.keys()) if isinstance(d, dict) else None,
        "down": len(down), "hot": len(hot),
        "down_names": names(down), "hot_names": names(hot),
        "tab_data": len((d.get("category_tab_data") or {}).get("cell_data") or []),
        "tab_name": (d.get("category_tab_data") or {}).get("tab_name"),
        "config": json.dumps(d.get("category_tab_config") or {}, ensure_ascii=False)[:300],
    }
    sig["hash"] = hashlib.md5(json.dumps([down, hot], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    return sig

base = fetch({})
print("BASE", json.dumps(base, ensure_ascii=False))
for key, maxv in [
    ("category_tab", 8), ("category_tab_v2", 8),
    ("new_category_tab", 11), ("sub_category_tab", 11),
    ("new_category_type", 9), ("last_chose_tab", 8), ("last_choose_tab_v2", 8),
    ("category_new_page_715", 2), ("need_hot", 2),
]:
    for v in range(0, maxv):
        try:
            sig = fetch({key: v})
            changed = sig["hash"] != base["hash"]
            if changed or v == 0:
                print(key, v, "CHANGED" if changed else "same", "hash", sig["hash"],
                      "down", sig["down"], "hot", sig["hot"], "tab", sig["tab_name"],
                      "names", sig["down_names"], sig["hot_names"], "config", sig["config"][:200])
        except Exception as exc:
            print(key, v, "ERR", repr(exc))
