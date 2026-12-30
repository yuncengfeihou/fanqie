import collections
import csv
from pathlib import Path

root = Path(r"<project>\research\audit")
rows = list(csv.DictReader((root / "service_routes.tsv").open(encoding="utf-8"), delimiter="\t"))
core = []
counter = collections.Counter()
for r in rows:
    p = r["path"]
    low = p.lower()
    selected = (
        p.startswith("/reading/")
        or p.startswith("/bookapi/")
        or ("/api/" in p and any(k in low for k in ("rank", "library", "book", "category", "search", "recommend")))
        or (p.startswith("/app/book/") and any(k in low for k in (
            "book_detail", "book_list", "category", "chapter_list", "recommend_info")))
    )
    if selected:
        core.append(r)
        counter["/".join(p.split("/")[:4])] += 1
out = root / "service_routes_core.txt"
out.write_text("\n".join("%s\t%s\t%s" % (r["method"], r["path"], r["dex"]) for r in core) + "\n",
               encoding="utf-8")
print("core", len(core))
for key, n in counter.most_common():
    print("%4d %s" % (n, key))
