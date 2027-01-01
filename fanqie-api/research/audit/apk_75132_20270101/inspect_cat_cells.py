import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
for line in LOG.read_text(encoding="utf-8").splitlines():
    try:
        r = json.loads(line)
    except Exception:
        continue
    if "new_category/front" in r["path"]:
        d = json.loads(r["resp_body"])["data"]
        td = d.get("category_tab_data") or {}
        print("category_tab_data keys:", list(td.keys()))
        print("category_tab:", td.get("category_tab"), "tab_name:", td.get("tab_name"))
        for cell in (td.get("cell_data") or []):
            print("CELL", cell.get("cell_name"), "show_type", cell.get("show_type"),
                  "atoms", len(cell.get("atom_data") or []))
            atoms = cell.get("atom_data") or []
            for a in atoms[:6]:
                c = a.get("category_data") or {}
                print("   ", c.get("name"), "id", c.get("category_id"), "url", c.get("category_landpage_url"))
        # print all top-level cell names
        print("all cell names:", [c.get("cell_name") for c in (td.get("cell_data") or [])])
        break
