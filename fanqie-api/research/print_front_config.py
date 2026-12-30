import json
from pathlib import Path
p = Path(r"<project>\research\audit\front_new_page_715.json")
d = json.loads(p.read_text(encoding="utf-8"))
cfg = d.get("category_tab_config") or {}
for t in cfg.get("tab_list") or []:
    print(t.get("category_tab"), t.get("tab_name"), "new_type", t.get("new_category_type"),
          "hide", t.get("hide_side_bar"), "subs", len(t.get("sub_tabs") or []))
print("tab_type_list", cfg.get("tab_type_list"))
print("tab_name_list", cfg.get("tab_name_list"))
print("default_tab", cfg.get("default_tab"))
td = d.get("category_tab_data") or {}
print("data", td.get("category_tab"), td.get("tab_name"))
for cell in td.get("cell_data") or []:
    atoms = cell.get("atom_data") or []
    print(cell.get("cell_name"), "atoms", len(atoms))
    for a in atoms[:4]:
        cd = a.get("category_data") or {}
        print("  ", cd.get("name"), cd.get("category_id"), cd.get("category_landpage_url", "")[:260])
