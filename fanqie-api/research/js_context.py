#!/usr/bin/env python3
import re
import sys
from pathlib import Path

pattern = sys.argv[1]
before = int(sys.argv[2]) if len(sys.argv) > 2 else 500
after = int(sys.argv[3]) if len(sys.argv) > 3 else 900
files = sys.argv[4:]
if not files:
    files = [str(p) for p in Path(r"<project>\research\audit\h5").glob("*.js")]
for f in files:
    text = Path(f).read_text(encoding="utf-8", errors="replace")
    for m in list(re.finditer(pattern, text))[:6]:
        a = max(0, m.start() - before)
        b = min(len(text), m.end() + after)
        print("\n===", Path(f).name, m.start(), "===")
        print(text[a:b])
