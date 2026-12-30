#!/usr/bin/env python3
import urllib.parse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)

for tab in (0, 1, 2, 3, 8):
    j = c._app_get("/reading/bookapi/new_category/front/v/", {
        "category_new_page_715": 1, "new_category_tab": tab})
    d = j.get("data") or {}
    td = d.get("category_tab_data") or {}
    cfg = (d.get("category_tab_config") or {}).get("tab_list") or []
    print("\nTAB request", tab, "->", td.get("tab_name"), "config_tab", td.get("category_tab"))
    for t in cfg:
        if t.get("category_tab") == td.get("category_tab"):
            print("  config", {k: t.get(k) for k in ("category_tab", "tab_name", "new_category_type", "hide_side_bar")})
    cells = td.get("cell_data") or []
    if cells:
        atoms = cells[0].get("atom_data") or []
        if atoms:
            cd = (atoms[0].get("category_data") or {})
            print("  first cell", cells[0].get("cell_name"), "atom", cd.get("name"),
                  "id", cd.get("category_id"))
            print("  url", cd.get("category_landpage_url"))
            if cd.get("category_landpage_url"):
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(cd["category_landpage_url"]).query)
                print("  parsed", {k: v[0] for k, v in q.items()})

# 测试女频新分类落地页（从 tab 0 的某个分类取参数）
j = c._app_get("/reading/bookapi/new_category/front/v/", {
    "category_new_page_715": 1, "new_category_tab": 0})
d = j.get("data") or {}
td = d.get("category_tab_data") or {}
cfg = (d.get("category_tab_config") or {}).get("tab_list") or []
new_type = None
for t in cfg:
    if t.get("category_tab") == td.get("category_tab"):
        new_type = t.get("new_category_type")
cell0 = ((td.get("cell_data") or [{}])[0].get("atom_data") or [{}])[0]
cd = cell0.get("category_data") or {}
cat_id = str(cd.get("category_id"))
print("\nFEMALE TAB", td.get("tab_name"), "new_type", new_type, "cat", cd.get("name"), cat_id)
for qg in (0, 1, 2):
    p = {
        "category_id": cat_id, "query_gender": qg, "genre_type": 0,
        "category_type": new_type, "category_new_page_715": 1,
        "source": "front_category", "selected_items": cat_id,
        "selected_item_from_front_page": cat_id, "offset": 0, "limit": 10,
    }
    jj = c._app_get("/reading/bookapi/new_category/landing/v/", p)
    dd = jj.get("data") or {}
    print(" qg", qg, "n", len(dd.get("book_info") or []),
          "top", [(b.get("book_name"), b.get("category")) for b in (dd.get("book_info") or [])[:3]],
          "offset", dd.get("offset"), "more", dd.get("has_more"))
