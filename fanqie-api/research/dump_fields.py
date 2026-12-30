#!/usr/bin/env python3
"""列出匹配类描述符的字段（用于请求/响应模型逆向）。"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import Dex  # noqa: E402


def main():
    dex_path = Path(sys.argv[1])
    filters = [x.strip() for x in sys.argv[2].split(",") if x.strip()]
    only_fields = "--fields" in sys.argv
    no_inner = "--no-inner" in sys.argv
    clean = "--clean" in sys.argv
    dex = Dex(dex_path.read_bytes())
    for ci in range(dex.class_defs_size):
        c = struct.unpack_from("<8I", dex.data, dex.class_defs_off + 32 * ci)
        desc = dex.type(c[0])
        if no_inner and "$" in desc:
            continue
        matched = False
        for f in filters:
            if f.startswith("L") and f.endswith(";"):
                if desc == f:
                    matched = True
            elif f in desc:
                matched = True
        if not matched:
            continue
        cd = dex.class_data(ci)
        print("\nCLASS", desc, "super", dex.type(c[2]) if c[2] != 0xFFFFFFFF else None)
        for fc, ft, fn, static, access in cd["fields"]:
            if clean and (fn in ("$childSerializers", "Companion", "serialVersionUID", "$VALUES", "$cachedSerializer$delegate")):
                continue
            print("  F %s %s%s" % (ft, fn, " [static]" if static else ""))
        if not only_fields:
            for mc, mn, mr, mp, access, code_off in cd["methods"]:
                print("  M %s -> %s %s" % (mn, mr, mp))


if __name__ == "__main__":
    main()
