#!/usr/bin/env python3
"""把所有 DEX 的类描述符索引到文件，便于按类名定位所在 dex。"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import iter_dex  # noqa: E402

APK = Path(r"<downloads>\novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk")
OUT = HERE / "audit" / "class_index.tsv"
rows = []
for dex_name, dex in iter_dex(str(APK)):
    for ci in range(dex.class_defs_size):
        desc = dex.type(struct.unpack_from("<I", dex.data, dex.class_defs_off + 32 * ci)[0])
        rows.append((dex_name, desc))
with OUT.open("w", encoding="utf-8") as f:
    for dex_name, desc in rows:
        f.write("%s\t%s\n" % (dex_name, desc))
print("classes", len(rows), "->", OUT)
