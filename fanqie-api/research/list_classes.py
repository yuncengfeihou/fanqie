#!/usr/bin/env python3
"""按关键词列出 DEX 类描述符。"""
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import Dex  # noqa: E402


def main():
    dex = Dex(Path(sys.argv[1]).read_bytes())
    pattern = re.compile(sys.argv[2])
    out = []
    for ci in range(dex.class_defs_size):
        desc = dex.type(struct.unpack_from("<I", dex.data, dex.class_defs_off + 32 * ci)[0])
        if pattern.search(desc):
            out.append(desc)
    print("\n".join(sorted(out)))
    print("COUNT", len(out), file=sys.stderr)


if __name__ == "__main__":
    main()
