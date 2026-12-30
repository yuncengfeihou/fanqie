#!/usr/bin/env python3
"""极简 Dalvik 反汇编（针对常量、字符串、字段/方法引用），用于枚举与配置还原。"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import Dex  # noqa: E402
from dex_code import iter_instructions, code_words  # noqa: E402


def s16(x):
    return x - 0x10000 if x & 0x8000 else x


def s32(x):
    return x - 0x100000000 if x & 0x80000000 else x


def main():
    dex = Dex(Path(sys.argv[1]).read_bytes())
    filt = sys.argv[2]
    wanted = sys.argv[3] if len(sys.argv) > 3 else None
    for ci in range(dex.class_defs_size):
        c = struct.unpack_from("<8I", dex.data, dex.class_defs_off + 32 * ci)
        desc = dex.type(c[0])
        if filt not in desc:
            continue
        cd = dex.class_data(ci)
        for mc, mn, mr, mp, access, code_off in cd["methods"]:
            if wanted and mn != wanted:
                continue
            if not code_off:
                continue
            print("METHOD", desc, mn, "units", struct.unpack_from("<I", dex.data, code_off + 12)[0])
            words = code_words(dex, code_off)
            for pc, op, width in iter_instructions(words):
                w = words[pc]
                text = None
                if op == 0x12:
                    reg = (w >> 8) & 0x0F
                    raw = (w >> 12) & 0x0F
                    val = raw - 16 if raw >= 8 else raw
                    text = "const/4 v%d, %d" % (reg, val)
                elif op == 0x13:
                    text = "const/16 v%d, %d" % (w >> 8, s16(words[pc + 1]))
                elif op == 0x14:
                    val = words[pc + 1] | (words[pc + 2] << 16)
                    text = "const v%d, %d" % (w >> 8, s32(val))
                elif op == 0x15:
                    text = "const/high16 v%d, 0x%x" % (w >> 8, words[pc + 1])
                elif op == 0x1A:
                    text = "const-string %r" % (dex.string(words[pc + 1]),)
                elif op == 0x1B:
                    text = "const-string/jumbo %r" % (dex.string(words[pc + 1] | (words[pc + 2] << 16)),)
                elif op in (0x60, 0x61, 0x62, 0x63, 0x67, 0x68):
                    fi = words[pc + 1]
                    text = "fieldref#%d %s" % (fi, dex.field(fi))
                elif op == 0x22:
                    text = "new-instance %s" % dex.type(words[pc + 1])
                elif op in (0x6E, 0x6F, 0x70, 0x71, 0x72):
                    mi = words[pc + 1]
                    text = "invoke#%d %s" % (mi, dex.method(mi))
                elif op == 0x2F or op == 0x30:
                    text = "cmp"
                elif op in (0x28, 0x29, 0x2A):
                    pass
                elif op in (0x0E, 0x0F, 0x10, 0x11):
                    text = "return"
                if text is not None:
                    print("  %5d %s" % (pc, text))
            if wanted:
                return


if __name__ == "__main__":
    main()
