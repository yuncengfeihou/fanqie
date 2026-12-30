#!/usr/bin/env python3
"""正确遍历 Dalvik 指令流，只提取真实 const-string（避免把其它指令误判成字符串）。"""
from __future__ import annotations

import struct

# 每个 opcode 的标准 Dalvik 指令长度（16-bit code units）
WIDTH = [1] * 256
for op, w in {
    0x02: 2, 0x03: 3, 0x05: 2, 0x06: 3, 0x08: 2, 0x09: 3,
    0x13: 2, 0x14: 3, 0x15: 2, 0x16: 2, 0x17: 3, 0x18: 5, 0x19: 2,
    0x1A: 2, 0x1B: 3, 0x1C: 2, 0x1F: 2, 0x20: 2, 0x22: 2, 0x23: 2,
    0x24: 3, 0x25: 3, 0x26: 3, 0x29: 2, 0x2A: 3, 0x2B: 3, 0x2C: 3,
    0x2D: 2, 0x2E: 2, 0x2F: 2, 0x30: 2, 0x31: 2,
    0x32: 2, 0x33: 2, 0x34: 2, 0x35: 2, 0x36: 2, 0x37: 2,
    0x38: 2, 0x39: 2, 0x3A: 2, 0x3B: 2, 0x3C: 2, 0x3D: 2,
    0x44: 2, 0x45: 2, 0x46: 2, 0x47: 2, 0x48: 2, 0x49: 2, 0x4A: 2, 0x4B: 2,
    0x4C: 2, 0x4D: 2, 0x4E: 2, 0x4F: 2, 0x50: 2, 0x51: 2,
    0x52: 2, 0x53: 2, 0x54: 2, 0x55: 2, 0x56: 2, 0x57: 2, 0x58: 2, 0x59: 2,
    0x5A: 2, 0x5B: 2, 0x5C: 2, 0x5D: 2, 0x5E: 2, 0x5F: 2,
    0x60: 2, 0x61: 2, 0x62: 2, 0x63: 2, 0x64: 2, 0x65: 2, 0x66: 2, 0x67: 2,
    0x68: 2, 0x69: 2, 0x6A: 2, 0x6B: 2, 0x6C: 2, 0x6D: 2,
    0x6E: 3, 0x6F: 3, 0x70: 3, 0x71: 3, 0x72: 3,
    0x74: 3, 0x75: 3, 0x76: 3, 0x77: 3, 0x78: 3,
    0x90: 2, 0x91: 2, 0x92: 2, 0x93: 2, 0x94: 2, 0x95: 2, 0x96: 2, 0x97: 2,
    0x98: 2, 0x99: 2, 0x9A: 2, 0x9B: 2, 0x9C: 2, 0x9D: 2, 0x9E: 2, 0x9F: 2,
    0xA0: 2, 0xA1: 2, 0xA2: 2, 0xA3: 2, 0xA4: 2, 0xA5: 2, 0xA6: 2, 0xA7: 2,
    0xA8: 2, 0xA9: 2, 0xAA: 2, 0xAB: 2, 0xAC: 2, 0xAD: 2, 0xAE: 2, 0xAF: 2,
    0xD0: 2, 0xD1: 2, 0xD2: 2, 0xD3: 2, 0xD4: 2, 0xD5: 2, 0xD6: 2, 0xD7: 2,
    0xD8: 2, 0xD9: 2, 0xDA: 2, 0xDB: 2, 0xDC: 2, 0xDD: 2, 0xDE: 2, 0xDF: 2,
    0xE0: 2, 0xE1: 2, 0xE2: 2,
    0xFA: 4, 0xFB: 4, 0xFC: 3, 0xFD: 3, 0xFE: 2, 0xFF: 2,
}.items():
    WIDTH[op] = w


def code_words(dex, code_off):
    insns_size = struct.unpack_from("<I", dex.data, code_off + 12)[0]
    start = code_off + 16
    return struct.unpack_from("<%dH" % insns_size, dex.data, start)


def iter_instructions(words):
    """Yield (pc, opcode, width). 识别并正确跳过 payload。"""
    pc = 0
    n = len(words)
    while pc < n:
        w = words[pc]
        op = w & 0xFF
        if op == 0x00 and (w >> 8) in (1, 2, 3):
            ident = w
            if ident == 0x0100:  # packed-switch
                if pc + 3 >= n:
                    return
                size = words[pc + 1]
                width = 4 + 2 * size
            elif ident == 0x0200:  # sparse-switch
                if pc + 3 >= n:
                    return
                size = words[pc + 1]
                width = 2 + 4 * size
            else:  # fill-array-data
                if pc + 3 >= n:
                    return
                elem_width = words[pc + 1]
                size = words[pc + 2] | (words[pc + 3] << 16)
                width = 4 + (elem_width * size + 1) // 2
            yield pc, -1, width
            pc += max(1, width)
            continue
        width = WIDTH[op]
        yield pc, op, width
        pc += width


def code_strings(dex, code_off):
    words = code_words(dex, code_off)
    out = []
    for pc, op, width in iter_instructions(words):
        if op == 0x1A and pc + 1 < len(words):
            idx = words[pc + 1]
            if idx < dex.string_ids_size:
                out.append(dex.string(idx))
        elif op == 0x1B and pc + 2 < len(words):
            idx = words[pc + 1] | (words[pc + 2] << 16)
            if idx < dex.string_ids_size:
                out.append(dex.string(idx))
    return out
