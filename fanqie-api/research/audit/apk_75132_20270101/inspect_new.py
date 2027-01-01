#!/usr/bin/env python3
"""7.5.1.32 helper: dump fields/enums and scan 64-bit constants from DEX code."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1]
sys.path.insert(0, str(RESEARCH))
from dex_inspect import iter_dex  # noqa: E402
from dex_code import iter_instructions, code_words  # noqa: E402

APK = sys.argv[1]
MODE = sys.argv[2]
FILTER = sys.argv[3] if len(sys.argv) > 3 else ""
CLEAN = {"$childSerializers", "Companion", "serialVersionUID", "$VALUES",
         "$cachedSerializer$delegate", "$stable"}


def classes():
    for dex_name, dex in iter_dex(APK):
        for idx in range(dex.class_defs_size):
            cd = dex.class_data(idx)
            yield dex_name, dex, cd


def dump_fields():
    filters = [x for x in FILTER.split(",") if x]
    for _, _, cd in classes():
        d = cd["descriptor"]
        if not any(f in d for f in filters):
            continue
        print("\nCLASS", d, "extends", cd["super"])
        for fc, ft, fn, static, access in cd["fields"]:
            if fn in CLEAN:
                continue
            print("  F", ft, fn, "[static]" if static else "")


def dump_enum():
    filters = [x for x in FILTER.split(",") if x]
    for _, dex, cd in classes():
        d = cd["descriptor"]
        if not any(f in d for f in filters) or "$" in d:
            continue
        for mc, mn, mr, mp, access, code_off in cd["methods"]:
            if mn != "<clinit>" or not code_off:
                continue
            words = code_words(dex, code_off)
            regs = {}
            pending = None
            rows = []
            for pc, op, width in iter_instructions(words):
                w = words[pc]
                if op == 0x12:
                    regs[(w >> 8) & 0x0F] = (w >> 12) - 16 if (w >> 12) >= 8 else (w >> 12)
                elif op == 0x13:
                    regs[w >> 8] = words[pc + 1] - 0x10000 if words[pc + 1] & 0x8000 else words[pc + 1]
                elif op == 0x14:
                    val = words[pc + 1] | (words[pc + 2] << 16)
                    regs[w >> 8] = val - 0x100000000 if val & 0x80000000 else val
                elif op == 0x1A:
                    pending = dex.string(words[pc + 1])
                elif op == 0x1B:
                    pending = dex.string(words[pc + 1] | (words[pc + 2] << 16))
                elif op == 0x70:
                    m = dex.method(words[pc + 1])
                    if m[0] == d and m[1] == "<init>" and pending is not None:
                        # 35c: word0 = A|G|op, word1 = BBBB (method), word2 = F|E|D|C
                        w0 = words[pc]
                        w2 = words[pc + 2]
                        regs_list = [w2 & 0xF, (w2 >> 4) & 0xF, (w2 >> 8) & 0xF,
                                     (w2 >> 12) & 0xF, (w0 >> 8) & 0xF]
                        count = (w0 >> 12) & 0xF
                        regs_list = regs_list[:count]
                        if len(regs_list) >= 3:
                            rows.append((pending, regs.get(regs_list[2], 0)))
                        pending = None
            if rows:
                print("ENUM", d)
                for name, val in rows:
                    print("  %4d\t%s" % (val, name))


def scan_consts():
    targets = {int(x) for x in FILTER.split(",") if x}
    hits = {}
    for dex_name, dex, cd in classes():
        d = cd["descriptor"]
        for mc, mn, mr, mp, access, code_off in cd["methods"]:
            if not code_off:
                continue
            try:
                words = code_words(dex, code_off)
            except Exception:
                continue
            for pc, op, width in iter_instructions(words):
                if op == 0x18 and pc + 4 < len(words):
                    v = (words[pc + 1] | (words[pc + 2] << 16) |
                         (words[pc + 3] << 32) | (words[pc + 4] << 48))
                    if v & (1 << 63):
                        v -= 1 << 64
                    if targets and v in targets:
                        hits.setdefault(v, []).append(f"{d}.{mn}")
                    elif not targets and 10 ** 17 <= v < 10 ** 19:
                        hits.setdefault(v, []).append(f"{d}.{mn}")
    for v in sorted(hits):
        methods = hits[v]
        print(f"{v}\t{len(methods)}\t{methods[0]}")
        for m in methods[1:6]:
            print("    ", m)


if MODE == "fields":
    dump_fields()
elif MODE == "enum":
    dump_enum()
elif MODE == "const":
    scan_consts()
else:
    raise SystemExit("mode: fields|enum|const")
