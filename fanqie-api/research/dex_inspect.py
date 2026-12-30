#!/usr/bin/env python3
"""Minimal read-only DEX metadata inspector for the target APK.

Usage:
  python dex_inspect.py <apk> --find BookMallCellChange
  python dex_inspect.py <apk> --strings "algo_type" --strings "cell_id"
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
import zipfile


def uleb(data: bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    for _ in range(5):
        b = data[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7
    raise ValueError("bad uleb128")


class Dex:
    def __init__(self, data: bytes):
        self.data = data
        if data[:4] != b"dex\n":
            raise ValueError("not a standard dex")
        (self.string_ids_size, self.string_ids_off,
         self.type_ids_size, self.type_ids_off,
         self.proto_ids_size, self.proto_ids_off,
         self.field_ids_size, self.field_ids_off,
         self.method_ids_size, self.method_ids_off,
         self.class_defs_size, self.class_defs_off) = struct.unpack_from(
            "<12I", data, 0x38)
        self._strings: list[str | None] = [None] * self.string_ids_size
        self._types: list[str | None] = [None] * self.type_ids_size

    def string(self, idx: int) -> str:
        cached = self._strings[idx]
        if cached is not None:
            return cached
        off = struct.unpack_from("<I", self.data, self.string_ids_off + 4 * idx)[0]
        _, pos = uleb(self.data, off)
        end = self.data.find(b"\x00", pos)
        raw = self.data[pos:end if end != -1 else pos + 4096]
        text = raw.decode("utf-8", "replace")
        self._strings[idx] = text
        return text

    def type(self, idx: int) -> str:
        if 0 <= idx < len(self._types) and self._types[idx] is not None:
            return self._types[idx]  # type: ignore[return-value]
        try:
            name = self.string(struct.unpack_from(
                "<I", self.data, self.type_ids_off + 4 * idx)[0])
        except Exception:
            return f"<type#{idx}>"
        if 0 <= idx < len(self._types):
            self._types[idx] = name
        return name

    def all_strings(self):
        for i in range(self.string_ids_size):
            yield self.string(i)

    def field(self, idx: int):
        class_idx, type_idx, name_idx = struct.unpack_from(
            "<HHI", self.data, self.field_ids_off + 8 * idx)
        return self.type(class_idx), self.type(type_idx), self.string(name_idx)

    def method(self, idx: int):
        class_idx, proto_idx, name_idx = struct.unpack_from(
            "<HHI", self.data, self.method_ids_off + 8 * idx)
        shorty, return_type, params_off = struct.unpack_from(
            "<III", self.data, self.proto_ids_off + 12 * proto_idx)
        params = []
        if params_off:
            count = struct.unpack_from("<I", self.data, params_off)[0]
            params = [self.type(struct.unpack_from(
                "<H", self.data, params_off + 4 + 2 * j)[0]) for j in range(count)]
        return (self.type(class_idx), self.string(name_idx),
                self.type(return_type), params)

    def method_strings(self, code_off: int) -> list[str]:
        """Heuristically collect string constants referenced by a code item."""
        if not code_off:
            return []
        try:
            insns_size = struct.unpack_from("<I", self.data, code_off + 12)[0]
            start = code_off + 16
            words = struct.unpack_from(f"<{insns_size}H", self.data, start)
        except (struct.error, ValueError):
            return []
        out: list[str] = []
        i = 0
        while i < len(words):
            op = words[i] & 0xFF
            if op == 0x1A and i + 1 < len(words):
                idx = words[i + 1]
                if 0 <= idx < self.string_ids_size:
                    out.append(self.string(idx))
                i += 2
            elif op == 0x1B and i + 2 < len(words):
                idx = words[i + 1] | (words[i + 2] << 16)
                if 0 <= idx < self.string_ids_size:
                    out.append(self.string(idx))
                i += 3
            else:
                i += 1
        return out

    def class_data(self, idx: int):
        c = struct.unpack_from("<8I", self.data, self.class_defs_off + 32 * idx)
        class_idx, access_flags, super_idx, interfaces_off, source_file_idx, annotations_off, data_off, static_values_off = c
        result = {
            "descriptor": self.type(class_idx),
            "access": access_flags,
            "super": self.type(super_idx) if super_idx != 0xFFFFFFFF else None,
            "source": self.string(source_file_idx) if source_file_idx != 0xFFFFFFFF else None,
            "fields": [], "methods": [],
        }
        if not data_off:
            return result
        pos = data_off
        sf, pos = uleb(self.data, pos)
        inf, pos = uleb(self.data, pos)
        dm, pos = uleb(self.data, pos)
        vm, pos = uleb(self.data, pos)
        for count, static in ((sf, True), (inf, False)):
            field_idx = 0
            for _ in range(count):
                diff, pos = uleb(self.data, pos)
                access, pos = uleb(self.data, pos)
                field_idx += diff
                fc, ft, fn = self.field(field_idx)
                result["fields"].append((fc, ft, fn, static, access))
        for count in (dm, vm):
            method_idx = 0
            for _ in range(count):
                diff, pos = uleb(self.data, pos)
                access, pos = uleb(self.data, pos)
                code_off, pos = uleb(self.data, pos)
                method_idx += diff
                mc, mn, mr, mp = self.method(method_idx)
                result["methods"].append((mc, mn, mr, mp, access, code_off))
        return result


def iter_dex(apk: str):
    with zipfile.ZipFile(apk) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"classes\d*\.dex", n)),
                       key=lambda n: (len(n), n))
        for name in names:
            yield name, Dex(z.read(name))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("--find", action="append", default=[])
    ap.add_argument("--strings", action="append", default=[])
    ap.add_argument("--max-classes", type=int, default=80)
    ap.add_argument("--refs", action="store_true", help="show string literals per method")
    ap.add_argument("--list-classes", action="store_true")
    args = ap.parse_args()
    found = 0
    for name, dex in iter_dex(args.apk):
        if args.strings:
            for s in dex.all_strings():
                if s and any(k in s for k in args.strings):
                    print(f"{name}\t{s}")
        for idx in range(dex.class_defs_size):
            c = dex.class_data(idx)
            if args.list_classes:
                if any(k in c["descriptor"] for k in args.find):
                    print(c["descriptor"])
                continue
            if any(k in c["descriptor"] for k in args.find):
                found += 1
                if found > args.max_classes:
                    continue
                print(f"\n### {name} {c['descriptor']} extends {c['super']} src={c['source']}")
                for fc, ft, fn, static, access in c["fields"]:
                    if fc == c["descriptor"]:
                        print(f"  FIELD {'static' if static else 'inst'} {ft} {fn}")
                for mc, mn, mr, mp, access, code_off in c["methods"]:
                    if mc == c["descriptor"]:
                        print(f"  METHOD {mn}({', '.join(mp)}) -> {mr} code={code_off}")
                        if args.refs:
                            for s in dex.method_strings(code_off):
                                print(f"    STR {s!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
