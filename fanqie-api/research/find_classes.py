#!/usr/bin/env python3
import re
import sys
from pathlib import Path

idx = Path(r"<project>\research\audit\class_index.tsv")
pat = re.compile(sys.argv[1])
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 200
n = 0
for line in idx.read_text(encoding="utf-8").splitlines():
    dex, desc = line.split("\t")
    if "$" in desc:
        continue
    if pat.search(desc):
        print(dex, desc)
        n += 1
        if n >= limit:
            print("...truncated")
            break
print("COUNT_SHOWN", n)
