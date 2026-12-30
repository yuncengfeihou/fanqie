import csv
from pathlib import Path

root = Path(r"<project>\research\audit")
rows = []
with (root / "service_routes.tsv").open(encoding="utf-8") as f:
    rows = list(csv.DictReader(f, delimiter="\t"))
sel = []
for r in rows:
    p = r["path"]
    low = p.lower()
    if (p.startswith("/reading/") or p.startswith("/novel/") or p.startswith("/bookapi/")
            or "fqnovel.com" in p
            or (p.startswith("/api/") and any(k in low for k in (
                "rank", "book", "category", "search", "recommend", "library", "novel", "author")))
            or any(k in low for k in ("bookmall", "new_category", "ranklist"))):
        sel.append(r)
sel.sort(key=lambda x: x["path"])
(root / "service_routes_reader.txt").write_text(
    "\n".join("%s\t%s\t%s" % (r["method"], r["path"], r["dex"]) for r in sel) + "\n",
    encoding="utf-8")
print("selected", len(sel))
for i, r in enumerate(sel, 1):
    print("%3d %-4s %s" % (i, r["method"], r["path"]))
