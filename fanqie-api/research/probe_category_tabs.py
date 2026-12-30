#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

OUT = Path(__file__).resolve().parent / "audit"
c = F.FanqieClient(timeout=30, retries=4)


def fetch(extra):
    j = c._app_get("/reading/bookapi/new_category/front/v/", extra or None)
    return j.get("data") or {}


def summarize(data):
    d = data
    tab_data = d.get("category_tab_data") or {}
    rule = d.get("rule") or {}
    down = d.get("down_category") or []
    hot = d.get("hot_category") or []
    tabs = tab_data.get("tab_list") or rule.get("tab_list") or []
    return {
        "keys": sorted(d.keys()),
        "rule_keys": sorted(rule.keys()),
        "tab_type_list": rule.get("tab_type_list"),
        "tab_name_list": rule.get("tab_name_list"),
        "default_tab": rule.get("default_tab"),
        "tab_data_keys": sorted(tab_data.keys()) if isinstance(tab_data, dict) else None,
        "tab_data_tab_name": tab_data.get("tab_name") if isinstance(tab_data, dict) else None,
        "tab_data_cell_count": len(tab_data.get("cell_data") or []) if isinstance(tab_data, dict) else None,
        "tab_list_n": len(tabs),
        "tab_list_names": [
            [t.get("category_tab"), t.get("tab_name"), len(t.get("cell_data") or [])]
            for t in tabs[:15] if isinstance(t, dict)
        ],
        "down_n": len(down), "hot_n": len(hot),
        "down_names": [x.get("name") for x in down[:4] if isinstance(x, dict)],
        "down2": d.get("down_category"),
    }


base = fetch({"category_new_page_715": 1, "need_hot": 1})
(OUT / "front_new_page_715.json").write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
summary = summarize(base)
summary.pop("down2", None)
print("BASELINE FLAG=1", json.dumps(summary, ensure_ascii=False)[:4500])
rule = base.get("rule") or {}
print("RULE FULL", json.dumps(rule, ensure_ascii=False)[:4000])

for param in ("new_category_tab", "category_tab_v2", "category_tab", "sub_category_tab", "new_category_type"):
    print("\n==", param, "==")
    prev = None
    for v in range(0, 12):
        extra = {"category_new_page_715": 1, param: v}
        try:
            d = fetch(extra)
            s = summarize(d)
            sig = (s["down_n"], s["hot_n"], s["tab_data_cell_count"], s["tab_data_tab_name"],
                   tuple(s["down_names"]), tuple(tuple(x) for x in s["tab_list_names"]))
            if sig != prev:
                print(v, "down", s["down_n"], "hot", s["hot_n"], "tabname", s["tab_data_tab_name"],
                      "cellcount", s["tab_data_cell_count"], "names", s["down_names"],
                      "tab_list", s["tab_list_names"][:10])
                prev = sig
        except Exception as exc:
            print(v, "ERR", repr(exc))
