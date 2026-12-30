#!/usr/bin/env python3
"""Search new APK DEX (research/audit/dex_new) for classes/strings.

Usage:
  python research/find_new_classes.py classes <regex> [--details]
  python research/find_new_classes.py strings <regex> [--max N]
  python research/find_new_classes.py fields <regex>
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

DEX_DIR = HERE / "audit" / "dex_new"


def iter_dex():
    for p in sorted(DEX_DIR.glob("classes*.dex"), key=lambda x: (len(x.name), x.name)):
        yield p, Dex(p.read_bytes())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["classes", "strings", "fields"])
    ap.add_argument("pattern")
    ap.add_argument("--details", action="store_true")
    ap.add_argument("--max", type=int, default=100000)
    ap.add_argument("--out")
    args = ap.parse_args()
    rx = re.compile(args.pattern, re.I)
    lines = []
    seen = set()
    for path, dex in iter_dex():
        if args.mode == "strings":
            for s in dex.all_strings():
                if s and rx.search(s) and s not in seen:
                    seen.add(s)
                    lines.append(f"{s}\t{path.name}")
                    if len(lines) >= args.max:
                        break
        elif args.mode == "classes":
            for idx in range(dex.class_defs_size):
                desc = dex.type(struct.unpack_from("<I", dex.data, dex.class_defs_off + 32 * idx)[0])
                if not rx.search(desc):
                    continue
                key = (path.name, desc)
                if key in seen:
                    continue
                seen.add(key)
                if not args.details:
                    lines.append(f"{desc}\t{path.name}")
                    if len(lines) >= args.max:
                        break
                    continue
                c = dex.class_data(idx)
                block = [f"### {path.name} {c['descriptor']} extends {c['super']} src={c['source']}"]
                for fc, ft, fn, static, access in c["fields"]:
                    if fc == c["descriptor"]:
                        block.append(f"  FIELD {'static' if static else 'inst'} {ft} {fn}")
                for mc, mn, mr, mp, access, code_off in c["methods"]:
                    if mc != c["descriptor"]:
                        continue
                    block.append(f"  METHOD {mn}({', '.join(mp)}) -> {mr} code={code_off}")
                    for s in dex.method_strings(code_off):
                        if len(s) < 300:
                            block.append(f"    STR {s!r}")
                lines.append("\n".join(block))
                if len(lines) >= args.max:
                    break
        elif args.mode == "fields":
            for idx in range(dex.field_ids_size):
                fc, ft, fn = dex.field(idx)
                if rx.search(fn):
                    k = (fc, ft, fn, path.name)
                    if k not in seen:
                        seen.add(k)
                        lines.append(f"{fc}\t{ft}\t{fn}\t{path.name}")
    text = "\n".join(lines) + ("\n" if lines else "")
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print("wrote", args.out, len(lines), "lines")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
