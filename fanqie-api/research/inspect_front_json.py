import json
from pathlib import Path

p = Path(r"<project>\research\audit\front_new_page_715.json")
d = json.loads(p.read_text(encoding="utf-8"))
print("TOP", sorted(d.keys()))
cfg = d.get("category_tab_config") or {}
print("CONFIG KEYS", sorted(cfg.keys()))
for k, v in cfg.items():
    if isinstance(v, (str, int, float, bool)) or v is None:
        print(" ", k, "=", v)
    elif isinstance(v, list):
        print(" ", k, "list", len(v), "first", json.dumps(v[:2], ensure_ascii=False)[:1200])
    elif isinstance(v, dict):
        print(" ", k, "dict", json.dumps(v, ensure_ascii=False)[:1200])
td = d.get("category_tab_data") or {}
print("\nTABDATA KEYS", sorted(td.keys()))
print("category_tab", td.get("category_tab"), "tab_name", td.get("tab_name"), "hide_side_bar", td.get("hide_side_bar"))
print("sub_tabs", json.dumps(td.get("sub_tabs"), ensure_ascii=False)[:2000])
c = td.get("cell_data") or []
print("cells", len(c))
for i, cell in enumerate(c):
    print("\nCELL", i, "keys", sorted(cell.keys())[:40])
    for k in ("name", "title", "cell_name", "cell_alias", "id", "category_id", "category_name", "cover", "cell_type", "book_count"):
        if k in cell:
            print("   ", k, json.dumps(cell[k], ensure_ascii=False)[:400])
    if "book_data" in cell:
        print("    book_data", len(cell["book_data"]), [b.get("book_name") for b in cell["book_data"][:3]])
    if "categories" in cell:
        print("    categories", len(cell["categories"]), [x.get("name") for x in cell["categories"][:5]])
    atom = cell.get("atom_data")
    print("    atom_data type", type(atom).__name__, json.dumps(atom, ensure_ascii=False)[:1500])
