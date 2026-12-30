#!/usr/bin/env python3
"""Find methods whose const-string literals match a regex in research/audit/dex_new.

Usage: python research/find_new_method_refs.py REGEX [--max N] [--out FILE]
Prints TSV: descriptor<TAB>method<TAB>matched strings joined by ' | '
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import struct
from dex_inspect import Dex  # noqa: E402
from dex_code import code_strings  # noqa: E402

DEX_DIR = HERE / "audit" / "dex_new"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pattern")
    ap.add_argument("--max", type=int, default=200)
    ap.add_argument("--out")
    ap.add_argument("--exclude", default=r"\$")
    args = ap.parse_args()
    rx = re.compile(args.pattern, re.I)
    ex = re.compile(args.exclude) if args.exclude else None
    rows = []
    for path in sorted(DEX_DIR.glob("classes*.dex"), key=lambda x: (len(x.name), x.name)):
        dex = Dex(path.read_bytes())
        for ci in range(dex.class_defs_size):
            desc = dex.type(struct.unpack_from("<I", dex.data, dex.class_defs_off + 32 * ci)[0])
            if ex and ex.search(desc):
                continue
            for mc, mn, mr, mp, acc, off in dex.class_data(ci)["methods"]:
                if mc != desc or not off:
                    continue
                try:
                    strings = code_strings(dex, off)
                except (struct.error, IndexError, ValueError):
                    continue
                hits = []
                for s in strings:
                    if rx.search(s) and s not in hits:
                        hits.append(s)
                if hits:
                    rows.append((desc, mn, path.name, hits))
                    if len(rows) >= args.max:
                        break
            if len(rows) >= args.max:
                break
        if len(rows) >= args.max:
            break
    lines = ["%s\t%s\t%s\t%s" % (d, m, p, " | ".join(h)) for d, m, p, h in rows]
    text = "\n".join(lines) + ("\n" if lines else "")
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print("wrote", args.out, len(rows), "methods")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
