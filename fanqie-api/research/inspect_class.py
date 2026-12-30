#!/usr/bin/env python3
"""查看单个 DEX 类的字段、方法、代码单元数、字符串/方法引用。"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import Dex  # noqa: E402
from dex_code import code_strings  # noqa: E402


def main():
    dex = Dex(Path(sys.argv[1]).read_bytes())
    filt = sys.argv[2]
    only_method = sys.argv[3] if len(sys.argv) > 3 else None
    for ci in range(dex.class_defs_size):
        c = struct.unpack_from("<8I", dex.data, dex.class_defs_off + 32 * ci)
        desc = dex.type(c[0])
        if filt not in desc:
            continue
        cd = dex.class_data(ci)
        print("CLASS", desc, "methods", len(cd["methods"]), "fields", len(cd["fields"]))
        for fc, ft, fn, static, access in cd["fields"]:
            print("  FIELD", ft, fn, "static" if static else "")
        for mc, mn, mr, mp, access, code_off in cd["methods"]:
            if only_method and mn != only_method:
                continue
            if code_off:
                insns = struct.unpack_from("<I", dex.data, code_off + 12)[0]
                strings = code_strings(dex, code_off)
                show = [s for s in strings if "/" in s or len(s) < 60][:25]
                print("  METHOD", mn, "->", mr, "params", mp, "code", code_off, "units", insns)
                print("    strings", show)
            else:
                print("  ABSTRACT", mn, "->", mr, "params", mp)


if __name__ == "__main__":
    main()
