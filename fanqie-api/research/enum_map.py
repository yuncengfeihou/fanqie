#!/usr/bin/env python3
"""从枚举 <clinit> 的 new-instance + const-string + const/const16 + invoke <init> 还原 name -> value。"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import Dex  # noqa: E402
from dex_code import iter_instructions, code_words  # noqa: E402


def main():
    dex = Dex(Path(sys.argv[1]).read_bytes())
    filt = sys.argv[2]
    for ci in range(dex.class_defs_size):
        c = struct.unpack_from("<8I", dex.data, dex.class_defs_off + 32 * ci)
        desc = dex.type(c[0])
        if filt not in desc or "$" in desc:
            continue
        cd = dex.class_data(ci)
        for mc, mn, mr, mp, access, code_off in cd["methods"]:
            if mn != "<clinit>" or not code_off:
                continue
            words = code_words(dex, code_off)
            regs = {}
            pending = None
            mapping = []
            enum_ctor = None
            for pc, op, width in iter_instructions(words):
                w = words[pc]
                if op == 0x12:  # const/4
                    a = (w >> 8) & 0x0F
                    raw = (w >> 12) & 0x0F
                    regs[a] = raw - 16 if raw >= 8 else raw
                elif op == 0x13:  # const/16
                    regs[w >> 8] = words[pc + 1] - 0x10000 if words[pc + 1] & 0x8000 else words[pc + 1]
                elif op == 0x14:  # const
                    val = words[pc + 1] | (words[pc + 2] << 16)
                    regs[w >> 8] = val - 0x100000000 if val & 0x80000000 else val
                elif op == 0x1A:
                    pending = dex.string(words[pc + 1])
                elif op == 0x1B:
                    pending = dex.string(words[pc + 1] | (words[pc + 2] << 16))
                elif op == 0x70:  # invoke-direct
                    m = dex.method(words[pc + 1])
                    if m[0] == desc and m[1] == "<init>" and pending is not None:
                        # value 在 v2（前两个参数是 name 和 ordinal）
                        mapping.append((pending, regs.get(2, 0)))
                        pending = None
            print("CLASS", desc)
            for name, val in mapping:
                print("%4d\t%s" % (val, name))


if __name__ == "__main__":
    main()
