#!/usr/bin/env python3
"""最小 DEX 注解解析：把方法注解里的路由字面量与接口方法对应起来。"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import Dex  # noqa: E402


def uleb(data, pos):
    result = 0
    shift = 0
    for _ in range(5):
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
    raise ValueError("bad uleb")


def decode_value(dex, pos):
    """Returns (python_value, new_pos). 递归解析 encoded_value。"""
    header = dex.data[pos]
    pos += 1
    vtype = header & 0x1F
    varg = (header >> 5) & 0x07
    if vtype == 0x1C:  # array
        n, pos = uleb(dex.data, pos)
        arr = []
        for _ in range(n):
            v, pos = decode_value(dex, pos)
            arr.append(v)
        return arr, pos
    if vtype == 0x1D:  # annotation
        v, pos = decode_annotation(dex, pos)
        return v, pos
    if vtype == 0x17:  # string
        si, pos = uleb(dex.data, pos)
        return dex.string(si), pos
    if vtype == 0x18:  # type
        ti, pos = uleb(dex.data, pos)
        return dex.type(ti), pos
    if vtype == 0x19:  # field
        fi, pos = uleb(dex.data, pos)
        return ("field", dex.field(fi)), pos
    if vtype == 0x1A:  # method
        mi, pos = uleb(dex.data, pos)
        return ("method", dex.method(mi)), pos
    if vtype == 0x1B:  # enum
        fi, pos = uleb(dex.data, pos)
        return ("enum", dex.field(fi)), pos
    if vtype == 0x1E:  # null
        return None, pos
    # 定长整数/浮点
    size_map = {0x00: 1, 0x02: 2, 0x03: 2, 0x04: 4, 0x06: 8, 0x10: 4, 0x11: 8, 0x15: 1, 0x16: 1, 0x1F: 1}
    size = size_map.get(vtype, varg + 1)
    raw = dex.data[pos:pos + size]
    pos += size
    if vtype == 0x1F:
        return bool(header >> 5), pos
    val = int.from_bytes(raw, "little", signed=vtype in (0x00, 0x02, 0x04, 0x06))
    if vtype in (0x10,):
        val = struct.unpack("<f", raw)[0]
    elif vtype == 0x11:
        val = struct.unpack("<d", raw)[0]
    return val, pos


def decode_annotation(dex, pos):
    type_idx, pos = uleb(dex.data, pos)
    ann_type = dex.type(type_idx)
    size, pos = uleb(dex.data, pos)
    elements = {}
    for _ in range(size):
        name_idx, pos = uleb(dex.data, pos)
        name = dex.string(name_idx)
        value, pos = decode_value(dex, pos)
        elements[name] = value
    return {"type": ann_type, "elements": elements}, pos


def annotation_set(dex, off):
    if not off:
        return []
    size = struct.unpack_from("<I", dex.data, off)[0]
    result = []
    for j in range(size):
        item_off = struct.unpack_from("<I", dex.data, off + 4 + 4 * j)[0]
        pos = item_off + 1  # skip visibility
        ann, _ = decode_annotation(dex, pos)
        result.append(ann)
    return result


def class_annotation_info(dex, class_idx):
    c = struct.unpack_from("<8I", dex.data, dex.class_defs_off + 32 * class_idx)
    annotations_off = c[5]
    info = {"descriptor": dex.type(c[0]), "methods": [], "classes": []}
    if not annotations_off:
        return info
    class_ann_off, fields_size, methods_size, params_size = struct.unpack_from("<4I", dex.data, annotations_off)
    info["classes"] = annotation_set(dex, class_ann_off)
    pos = annotations_off + 16
    pos += fields_size * 8
    for _ in range(methods_size):
        method_idx, ann_off = struct.unpack_from("<2I", dex.data, pos)
        pos += 8
        info["methods"].append((method_idx, dex.method(method_idx), annotation_set(dex, ann_off)))
    return info


def route_values(anns):
    out = []
    def walk(v):
        if isinstance(v, str):
            if v.startswith("$") or "/reading/" in v or "/app/book" in v or v.startswith("/"):
                out.append(v)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
    walk(anns)
    return out


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: dex_annotations.py <dex-or-apk> [class-filter]")
    target = sys.argv[1]
    filt = sys.argv[2] if len(sys.argv) > 2 else ""
    if target.lower().endswith(".dex"):
        dexes = [("dex", Dex(Path(target).read_bytes()))]
    else:
        from dex_inspect import iter_dex
        dexes = iter_dex(target)
    count = 0
    for dex_name, dex in dexes:
        for ci in range(dex.class_defs_size):
            desc = dex.type(struct.unpack_from("<I", dex.data, dex.class_defs_off + 32 * ci)[0])
            if filt and filt not in desc:
                continue
            info = class_annotation_info(dex, ci)
            if not info["methods"] and not info["classes"]:
                continue
            if filt:
                print("CLASS", desc)
                for ann in info["classes"]:
                    print("  C-ANN", ann)
            for midx, method, anns in info["methods"]:
                routes = route_values(anns)
                if routes or (filt and anns):
                    print("%s %s%s %s %s" % (
                        dex_name, desc, method[1], method[2], routes or anns))
                    count += 1
    print("matches", count)


if __name__ == "__main__":
    main()
