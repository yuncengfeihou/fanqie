import json
import sys
from pathlib import Path

p = Path(r"<project>\research\audit\extra_algo_probe.json")
rows = json.loads(p.read_text(encoding="utf-8"))
for r in rows:
    if r.get("error"):
        continue
    if r.get("count") and str(r.get("requested_algo")) == str(r.get("response_algo")):
        print("%-7s algo=%-3s cell=%-6s n=%-2s more=%-5s top=%s" % (
            r["group"], r["requested_algo"], r["cell_name"], r["count"], r["has_more"], r["top"]))
