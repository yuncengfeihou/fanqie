# -*- coding: utf-8 -*-
"""番茄小说官方 App API 的纯标准库客户端（X-Argus / X-Ladon 自签名）。

无第三方依赖、无 Cookie、无登录、不依赖 exe。导入本模块不会发起任何网络请求。

算法来源
--------
全部从 `TomatoNovelDownloader-Win64-v2.4.16.exe` 逆向得到，并与 12 组
gdb 实捕获的 (protobuf -> X-Argus) 逐字节比对通过：

    X-Argus:
        protobuf
          -> PKCS#7 pad 到 16
          -> Simon-128/256（72 轮，z4，key = SM3(SIGN_KEY + f281616f + SIGN_KEY)，
                            输入端/输出端各做一次 8 字节半块交换）
          -> PREFIX1(8B) + ct
          -> buf[i] ^= buf[i % 8]  (i 从 8 开始)
          -> 整段 reverse
          -> PREFIX2(9B) + that + b"ao"
          -> PKCS#7 pad 到 16
          -> AES-128-CBC(key = MD5(SIGN_KEY[:16]), iv = MD5(SIGN_KEY[16:]))
          -> b"\\xf2\\x81" + ct
          -> 标准 Base64（+ /，带 = 填充）

    X-Ladon:
        plaintext = f"{khronos}-1611921764-3019"
        keygen    = rb(4 随机字节) + b"1967"
        key       = MD5(keygen).hexdigest() 的 32 个 ASCII 字节 -> 4 个 u64 小端
        34 轮 Feistel，输出 base64(rb || ct)

关键坑（曾导致 registerkey 恒返回 200 + 0 字节）
------------------------------------------------
registerkey 的 X-Argus 必须签 **URL query**，且 body hash 用 **空 body** 的哈希
（SM3(16 x 0x00)[:6]）。官方 App 从不给那个 JSON body 签名；改成签 body 就
100% 拿到空的 200 响应。

公开接口
--------
    OfficialError
    Chapter, Book
    OfficialClient(timeout=25.0, retries=3, delay=0.4, verbose=False, log=None)
        .device
        .get_meta(book_id) -> dict
        .list_chapters(book_id) -> list[Chapter]
        .get_chapter_key(did=None, iid=None) -> bytes(16)
        .fetch_chapters(book_id, item_ids, chkey) -> dict[item_id -> (title, [paras])]
        .fetch_book(book_id, range_start=None, range_end=None, on_progress=None) -> Book
    write_txt(book, path, indent=True)

命令行
------
    python official_api.py --selftest
    python official_api.py <book_id> <out.txt> [--start N] [--end M]
                           [--delay S] [--quiet] [--no-indent]
"""

import base64
from contextlib import nullcontext
import hashlib
import json
import os
import random
import re
import socket
import ssl
import struct
import sys
import tempfile
import time
import uuid
import zlib

__all__ = [
    "OfficialError", "Chapter", "Book", "OfficialClient", "write_txt",
    "sm3", "simon_encrypt", "simon_decrypt",
    "aes_cbc_encrypt", "aes_cbc_decrypt",
    "x_argus", "build_argus_body", "x_khronos", "x_ladon", "sign_headers",
    "chapter_key", "decrypt_chapter", "register_content",
    "USER_AGENT", "REGISTER_KEY_HARD", "SIGN_KEY",
]

# ---------------------------------------------------------------------------
# 常量（全部读自 exe 的 .rdata / 立即数）
# ---------------------------------------------------------------------------
SIGN_KEY = bytes.fromhex("ac1adaae95a7af94a5114ab3b3a97dd8"
                         "0050aa0a39314c40528caec95256c28c")
INNER_SALT = bytes.fromhex("f281616f")             # 以立即数传入，不在 rodata 中
PREFIX1 = bytes.fromhex("f2f7fcfff2f7fcff")        # 0x1408bafc0
PREFIX2 = bytes.fromhex("a66ead9f7701d00c18")      # 0x1408bafc8
SUFFIX = b"ao"                                     # 0x1408bafd1
TAG_HEAD = b"\xf2\x81"

MAGIC = 0x20200929
LICENSE_ID = "1611921764"
AID = "1967"
SDK_VERSION = 134744640                            # 0x08080a40
SDK_VERSION_STR = "v04.04.05-ov-android"
VERSION_NAME = "7.4.3.32"
CHANNEL = "googleplay"
DEVICE_TYPE = "P30"
DEVICE_OS_VERSION = "10"
PLATFORM = 0
CALL_TYPE = 738

HOST = "api5-normal-sinfonlinec.fqnovel.com"
LOG_HOST = "log.snssdk.com"
REGISTER_KEY_HARD = bytes.fromhex("ac25c67ddd8f38c1b37a2348828e222e")

USER_AGENT = ("com.dragon.read.oversea.gp/74332 (Linux; U; Android 10; "
              "zh_CN; P30; Build/HSNA.535069.47499261;tt-ok/3.12.13.4-tiktok)")

STATUS_TEXT = {"0": "连载中", "1": "已完结", "2": "已下架"}
# exe 的 txt 头部用的是短形式（"完结" 而不是 "已完结"）
STATUS_TEXT_HEADER = {"0": "连载中", "1": "完结", "2": "已下架"}
TAG_LIMIT = 4                       # exe 头部最多列 4 个标签

_CHAPTER_PREFIX = re.compile(r"^\s*第\s*[0-9一二三四五六七八九十百千零两]+\s*[章节回]\s*[：:、.]?\s*")


class OfficialError(RuntimeError):
    """官方 API 通路上的致命错误（签名/网络/响应格式）。"""


# ---------------------------------------------------------------------------
# SM3 (GB/T 32905-2016) —— exe 自带实现，非 crate
# ---------------------------------------------------------------------------
_IV = (0x7380166F, 0x4914B2B9, 0x172442D7, 0xDA8A0600,
       0xA96F30BC, 0x163138AA, 0xE38DEE4D, 0xB0FB0E4E)
_MASK = 0xFFFFFFFF


def _rotl(x, n):
    n &= 31
    return ((x << n) | (x >> (32 - n))) & _MASK


def _p0(x):
    return x ^ _rotl(x, 9) ^ _rotl(x, 17)


def _p1(x):
    return x ^ _rotl(x, 15) ^ _rotl(x, 23)


def _sm3_cf(v, block):
    w = list(struct.unpack(">16I", block)) + [0] * 52
    for j in range(16, 68):
        w[j] = (_p1(w[j - 16] ^ w[j - 9] ^ _rotl(w[j - 3], 15))
                ^ _rotl(w[j - 13], 7) ^ w[j - 6]) & _MASK
    w1 = [w[j] ^ w[j + 4] for j in range(64)]
    a, b, c, d, e, f, g, h = v
    for j in range(64):
        if j < 16:
            ff = a ^ b ^ c
            gg = e ^ f ^ g
        else:
            ff = (a & b) | (a & c) | (b & c)
            gg = (e & f) | (~e & g)
            gg &= _MASK
        t = 0x79CC4519 if j < 16 else 0x7A879D8A
        ss1 = _rotl((_rotl(a, 12) + e + _rotl(t, j)) & _MASK, 7)
        ss2 = ss1 ^ _rotl(a, 12)
        tt1 = (ff + d + ss2 + w1[j]) & _MASK
        tt2 = (gg + h + ss1 + w[j]) & _MASK
        d = c
        c = _rotl(b, 9)
        b = a
        a = tt1
        h = g
        g = _rotl(f, 19)
        f = e
        e = _p0(tt2)
    return tuple(x ^ y for x, y in zip(v, (a, b, c, d, e, f, g, h)))


def sm3(data):
    """SM3 摘要 -> 32 字节。"""
    if not isinstance(data, (bytes, bytearray)):
        data = bytes(data)
    v = _IV
    n = len(data)
    msg = bytes(data) + b"\x80"
    msg += b"\x00" * ((56 - len(msg)) % 64)
    msg += struct.pack(">Q", n * 8)
    for i in range(0, len(msg), 64):
        v = _sm3_cf(v, msg[i:i + 64])
    return struct.pack(">8I", *v)


# ---------------------------------------------------------------------------
# Simon-128/256（exe 在核心前后各交换一次 8 字节半块）
# ---------------------------------------------------------------------------
_U64 = 0xFFFFFFFFFFFFFFFF
_Z4 = 0x3DC94C3A046D678B                  # 0x1405fb4c3
_C = 0xFFFFFFFFFFFFFFFC                   # "or r11, -4"


def _rol64(x, n):
    n &= 63
    return ((x << n) | (x >> (64 - n))) & _U64


def _ror64(x, n):
    n &= 63
    return ((x >> n) | (x << (64 - n))) & _U64


def _simon_f(x):
    return ((_rol64(x, 1) & _rol64(x, 8)) ^ _rol64(x, 2)) & _U64


def _simon_key_schedule(key, rounds=72):
    k = [int.from_bytes(key[i * 8:(i + 1) * 8], "little") for i in range(4)]
    for i in range(4, rounds):
        t = _ror64(k[i - 1], 3) ^ k[i - 3]
        t ^= _ror64(t, 1)
        k.append((t ^ k[i - 4] ^ _C
                  ^ ((_Z4 >> ((i - 4) % 62)) & 1)) & _U64)
    return k


def _simon_encrypt_block(block, rk):
    swapped = block[8:16] + block[0:8]
    x = int.from_bytes(swapped[0:8], "little")
    y = int.from_bytes(swapped[8:16], "little")
    for i in range(72):
        x, y = (y ^ _simon_f(x) ^ rk[i]) & _U64, x
    out = x.to_bytes(8, "little") + y.to_bytes(8, "little")
    return out[8:16] + out[0:8]


def _simon_decrypt_block(block, rk):
    swapped = block[8:16] + block[0:8]
    x = int.from_bytes(swapped[0:8], "little")
    y = int.from_bytes(swapped[8:16], "little")
    for i in range(71, -1, -1):
        x, y = y, (x ^ _simon_f(y) ^ rk[i]) & _U64
    out = x.to_bytes(8, "little") + y.to_bytes(8, "little")
    return out[8:16] + out[0:8]


def simon_encrypt(key, data):
    assert len(data) % 16 == 0, "Simon-128 needs 16-byte blocks"
    rk = _simon_key_schedule(key)
    return b"".join(_simon_encrypt_block(data[i:i + 16], rk)
                    for i in range(0, len(data), 16))


def simon_decrypt(key, data):
    assert len(data) % 16 == 0
    rk = _simon_key_schedule(key)
    return b"".join(_simon_decrypt_block(data[i:i + 16], rk)
                    for i in range(0, len(data), 16))


# ---------------------------------------------------------------------------
# AES-128（S-box 由有限域运算现算；exe 走 ring 的 AES-NI 路径故二进制里无表）
# ---------------------------------------------------------------------------
def _build_sbox():
    p = q = 1
    sbox = [0] * 256
    while True:
        p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = (q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6))
             ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4)))
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    return sbox


_SBOX = _build_sbox()
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(a):
    a <<= 1
    if a & 0x100:
        a ^= 0x11B
    return a & 0xFF


def _aes_expand_key(key):
    w = [list(key[i * 4:(i + 1) * 4]) for i in range(4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= _RCON[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return w


def _aes_encrypt_block(block, w):
    s = [[block[4 * c + r] for c in range(4)] for r in range(4)]

    def ark(rnd):
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[rnd * 4 + c][r]

    ark(0)
    for rnd in range(1, 11):
        for r in range(4):
            for c in range(4):
                s[r][c] = _SBOX[s[r][c]]
        for r in range(1, 4):
            s[r] = s[r][r:] + s[r][:r]
        if rnd != 10:
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = _xtime(a[0]) ^ _xtime(a[1]) ^ a[1] ^ a[2] ^ a[3]
                s[1][c] = a[0] ^ _xtime(a[1]) ^ _xtime(a[2]) ^ a[2] ^ a[3]
                s[2][c] = a[0] ^ a[1] ^ _xtime(a[2]) ^ _xtime(a[3]) ^ a[3]
                s[3][c] = _xtime(a[0]) ^ a[0] ^ a[1] ^ a[2] ^ _xtime(a[3])
        ark(rnd)
    return bytes(s[r][c] for c in range(4) for r in range(4))


def aes_cbc_encrypt(key, iv, data):
    assert len(data) % 16 == 0
    w = _aes_expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        blk = _aes_encrypt_block(blk, w)
        out += blk
        prev = blk
    return bytes(out)


_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i


def _mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        hi = a & 0x80
        a = (a << 1) & 0xFF
        if hi:
            a ^= 0x1B
        b >>= 1
    return r


def _aes_decrypt_block(block, w):
    s = [[block[4 * c + r] for c in range(4)] for r in range(4)]

    def ark(rnd):
        for c in range(4):
            for r in range(4):
                s[r][c] ^= w[rnd * 4 + c][r]

    ark(10)
    for rnd in range(9, -1, -1):
        for r in range(1, 4):
            s[r] = s[r][-r:] + s[r][:-r]
        for r in range(4):
            for c in range(4):
                s[r][c] = _INV_SBOX[s[r][c]]
        ark(rnd)
        if rnd:
            for c in range(4):
                a = [s[r][c] for r in range(4)]
                s[0][c] = (_mul(a[0], 14) ^ _mul(a[1], 11)
                           ^ _mul(a[2], 13) ^ _mul(a[3], 9))
                s[1][c] = (_mul(a[0], 9) ^ _mul(a[1], 14)
                           ^ _mul(a[2], 11) ^ _mul(a[3], 13))
                s[2][c] = (_mul(a[0], 13) ^ _mul(a[1], 9)
                           ^ _mul(a[2], 14) ^ _mul(a[3], 11))
                s[3][c] = (_mul(a[0], 11) ^ _mul(a[1], 13)
                           ^ _mul(a[2], 9) ^ _mul(a[3], 14))
    return bytes(s[r][c] for c in range(4) for r in range(4))


def aes_cbc_decrypt(key, iv, data):
    """AES-128-CBC 解密（不剥 PKCS#7）。"""
    assert len(data) % 16 == 0
    w = _aes_expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = _aes_decrypt_block(blk, w)
        out += bytes(a ^ b for a, b in zip(dec, prev))
        prev = blk
    return bytes(out)


# ---------------------------------------------------------------------------
# 派生密钥（模块导入时算一次，纯 CPU，无副作用）
# ---------------------------------------------------------------------------
INNER_KEY = sm3(SIGN_KEY + INNER_SALT + SIGN_KEY)
AES_KEY = hashlib.md5(SIGN_KEY[:16]).digest()
AES_IV = hashlib.md5(SIGN_KEY[16:]).digest()
_EMPTY_HASH = sm3(b"\x00" * 16)[:6]


# ---------------------------------------------------------------------------
# protobuf 编码
# ---------------------------------------------------------------------------
def _varint(n):
    n &= 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _tag(field, wire):
    return _varint((field << 3) | wire)


def _pb_varint(field, value):
    return _tag(field, 0) + _varint(value)


def _pb_bytes(field, value):
    if isinstance(value, str):
        value = value.encode()
    return _tag(field, 2) + _varint(len(value)) + value


def _pkcs7(data, bs=16):
    n = bs - (len(data) % bs)
    return data + bytes([n]) * n


def _unpad(b):
    n = b[-1] if b else 0
    return b[:-n] if 1 <= n <= 16 and b.endswith(bytes([n]) * n) else b


def _query_hash(query):
    if not query:
        return _EMPTY_HASH
    if isinstance(query, str):
        query = query.encode()
    return sm3(query)[:6]


def _body_hash(body):
    if not body:
        return _EMPTY_HASH
    if isinstance(body, str):
        body = body.encode()
    return sm3(body)[:6]


def build_argus_body(query, body=b"", device_id="", ts=None,
                     version_name=VERSION_NAME,
                     sdk_version_str=SDK_VERSION_STR,
                     sdk_version=SDK_VERSION,
                     license_id=LICENSE_ID, aid=AID,
                     platform=PLATFORM,
                     device_type=DEVICE_TYPE,
                     device_os_version=DEVICE_OS_VERSION,
                     channel=CHANNEL,
                     sec_device_token="",
                     call_type=CALL_TYPE,
                     rand=None):
    """构造 X-Argus 内部的那段 protobuf（字段表取自 gdb 实捕）。"""
    if ts is None:
        ts = int(time.time())
    if rand is None:
        rand = random.randrange(0, 0x7FFFFFFF)
    if isinstance(device_id, int):
        device_id = str(device_id)
    qh = _query_hash(query)
    bh = _body_hash(body)

    out = bytearray()
    out += _pb_varint(1, MAGIC << 1)          # 0x40401252
    out += _pb_varint(2, 2)
    out += _pb_varint(3, rand)
    out += _pb_bytes(4, aid)                  # "1967"
    if device_id:
        out += _pb_bytes(5, device_id)
    out += _pb_bytes(6, str(license_id))      # "1611921764"
    if version_name:
        out += _pb_bytes(7, version_name)
    out += _pb_bytes(8, sdk_version_str)
    out += _pb_varint(9, sdk_version)
    out += _pb_bytes(10, b"\x00" * 8)
    out += _pb_varint(11, platform)
    out += _pb_varint(12, (ts << 1) & 0xFFFFFFFFFFFFFFFF)
    out += _pb_bytes(13, bh)
    out += _pb_bytes(14, qh)
    if sec_device_token:
        out += _pb_bytes(16, sec_device_token)
    out += _pb_varint(20, call_type)          # 738
    nested = bytearray()
    nested += _pb_bytes(1, device_type or "")
    nested += _pb_bytes(2, device_os_version or "")
    nested += _pb_bytes(3, channel or "")
    nested += _pb_varint(4, 1073741824)
    out += _pb_bytes(23, bytes(nested))
    return bytes(out)


def _xor_obf(data):
    buf = bytearray(data)
    head = bytes(buf[:8])
    for i in range(8, len(buf)):
        buf[i] ^= head[i & 7]
    return bytes(buf)


def x_argus(query="", body=b"", device_id="", ts=None, **kw):
    """返回一个请求的 X-Argus 头值。"""
    pb = build_argus_body(query, body, device_id, ts, **kw)
    ct = simon_encrypt(INNER_KEY, _pkcs7(pb))
    buf = _xor_obf(PREFIX1 + ct)[::-1]
    plain = _pkcs7(PREFIX2 + buf + SUFFIX)
    enc = aes_cbc_encrypt(AES_KEY, AES_IV, plain)
    return base64.b64encode(TAG_HEAD + enc).decode()


def x_khronos(ts=None):
    return str(int(time.time()) if ts is None else ts)


# ---------------------------------------------------------------------------
# X-Ladon：明文第三段 3019、keygen 后缀 AID 1967（两个常量是交叉的，勿搞反）
# ---------------------------------------------------------------------------
LADON_LC_ID = 1611921764
LADON_CONST = 3019
LADON_ROUNDS = 0x22


def _ladon_schedule(keygen, rounds=LADON_ROUNDS):
    md5hex = hashlib.md5(keygen).hexdigest().encode()
    seed = [struct.unpack("<Q", md5hex[k * 8:(k + 1) * 8])[0] for k in range(4)]
    ht = [0] * (rounds + 1)
    ht[0:4] = seed
    temp = list(seed)
    b0, b8 = temp[0], temp[1]
    del temp[0]
    del temp[0]
    for i in range(rounds):
        x9 = b0
        x8 = _ror64(b8, 8)
        x8 = (x8 + x9) & _U64
        x8 ^= i
        temp.append(x8)
        x8 ^= _ror64(x9, 61)
        ht[i + 1] = x8 & _U64
        b0 = x8
        b8 = temp[0]
        del temp[0]
    return ht


def x_ladon(khronos=None, rb=None):
    """构造一个 X-Ladon 头值（48 字符）。"""
    if khronos is None:
        khronos = int(time.time())
    if rb is None:
        rb = os.urandom(4)
    pt = ("%d-%d-%d" % (khronos, LADON_LC_ID, LADON_CONST)).encode()
    pad = 16 - (len(pt) % 16)
    pt += bytes([pad]) * pad
    ht = _ladon_schedule(rb + str(int(AID)).encode())
    out = b""
    for i in range(0, len(pt), 16):
        d0, d1 = struct.unpack("<QQ", pt[i:i + 16])
        for j in range(LADON_ROUNDS):
            d1 = (ht[j] ^ ((d0 + _ror64(d1, 8)) & _U64)) & _U64
            d0 = (d1 ^ _ror64(d0, 0x3D)) & _U64
        out += struct.pack("<QQ", d0, d1)
    return base64.b64encode(rb + out).decode()


def sign_headers(query, body=b"", device_id="", install_id="", ts=None,
                 full=True):
    """返回该请求应带的签名头列表 ``[(name, value), ...]``。

    官方 App 对 POST 请求也只签 query + 空 body，调用时请传 ``body=b""``。
    ``full=False`` 给出 /reading/crypt/registerkey 用的 5 头集合。
    """
    if ts is None:
        ts = int(time.time())
    if full:
        h = [("Cookie", "store-region=cn-zj; store-region-src=did; "
                        "install_id=%s" % install_id)]
        h.append(("X-Ladon", x_ladon(ts)))
        h.append(("X-Helios", "A" * 48))
        h.append(("X-Khronos", str(ts)))
        h.append(("X-Argus", x_argus(query, body, device_id, ts)))
        h += [("Accept",
               "application/json; charset=utf-8,application/x-protobuf"),
              ("Accept-Encoding", "identity"),
              ("x-xs-from-web", "0"),
              ("x-ss-req-ticket", str(ts * 1000)),
              ("x-reading-request", "%d-%09d" % (ts * 1000, 123456789)),
              ("x-vc-bdturing-sdk-version", "3.7.2.cn"),
              ("lc", "101"),
              ("sdk-version", "2"),
              ("passport-sdk-version", "50564"),
              ("x-tt-store-region", "cn-zj"),
              ("x-tt-store-region-src", "did"),
              ("User-Agent", USER_AGENT)]
    else:
        h = [("Cookie", "install_id=%s" % install_id)]
        h.append(("X-Argus", x_argus(query, body, device_id, ts)))
        h.append(("X-Ladon", x_ladon(ts)))
        h.append(("X-Khronos", str(ts)))
        h.append(("X-Helios", "A" * 48))
        h.append(("Content-Type", "application/json"))
    return h


# ---------------------------------------------------------------------------
# 章节密钥 / 正文解密
# ---------------------------------------------------------------------------
def chapter_key(key48):
    """48 字节 registerkey blob -> 16 字节本书章节 key。"""
    return aes_cbc_decrypt(REGISTER_KEY_HARD, b"\x00" * 16, key48)[16:32]


def decrypt_chapter(content_b64, chkey):
    """返回一章的 gzip 压缩 XHTML 明文。"""
    raw = base64.b64decode(content_b64)
    plain = aes_cbc_decrypt(chkey, raw[:16], raw[16:])
    return _unpad(plain)


def register_content(device_id, iv=None):
    """registerkey body 里的 ``content`` 字段（与 App 逐字节一致，64 字符）。"""
    iv = iv or os.urandom(16)
    payload = struct.pack("<q", int(device_id)) + struct.pack("<q", 0)
    payload += bytes([16]) * 16          # PKCS7：16 字节块补满 16
    return base64.b64encode(
        iv + aes_cbc_encrypt(REGISTER_KEY_HARD, iv, payload)).decode()


# ---------------------------------------------------------------------------
# 极简 HTTP/1.1 客户端（精确读 Content-Length，不用 urllib 以免被 UA/重定向影响）
# ---------------------------------------------------------------------------
_SSL_CTX = None


def _ssl_context():
    global _SSL_CTX
    if _SSL_CTX is None:
        _SSL_CTX = ssl.create_default_context()
    return _SSL_CTX


def _http(method, path, body=b"", headers=(), host=HOST, timeout=25.0):
    if isinstance(body, str):
        body = body.encode()
    ctx = _ssl_context()
    sock = socket.create_connection((host, 443), timeout=timeout)
    s = ctx.wrap_socket(sock, server_hostname=host)
    try:
        s.settimeout(timeout)
        lines = ["%s %s HTTP/1.1" % (method, path), "Host: " + host]
        if method in ("POST", "PUT", "PATCH"):
            lines.append("Content-Length: %d" % len(body))
        lines += ["%s: %s" % (k, v) for k, v in headers]
        lines.append("Connection: close")
        s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin1") + body)

        buf = b""
        while b"\r\n\r\n" not in buf:
            d = s.recv(65536)
            if not d:
                break
            buf += d
        head, _, payload = buf.partition(b"\r\n\r\n")
        hd = {}
        for ln in head.split(b"\r\n")[1:]:
            k, _, v = ln.partition(b":")
            hd.setdefault(k.decode("latin1").lower(), []).append(
                v.decode("latin1").strip())
        status = head.split(b"\r\n")[0].decode("latin1") if head else ""
        cl = hd.get("content-length", [None])[0]
        if cl:
            n = int(cl)
            while len(payload) < n:
                d = s.recv(65536)
                if not d:
                    break
                payload += d
            payload = payload[:n]
        else:
            while True:
                d = s.recv(65536)
                if not d:
                    break
                payload += d
    finally:
        try:
            s.close()
        except OSError:
            pass
    if hd.get("content-encoding", [""])[0].lower() == "gzip":
        try:
            payload = zlib.decompressobj(31).decompress(payload)
        except zlib.error:
            pass
    return status, hd, payload


# ---------------------------------------------------------------------------
# 数据模型
# ---------------------------------------------------------------------------
class Chapter(object):
    """目录里的一章。

    ``title`` 是接口原样返回的标题（通常已带 ``第N章：`` 前缀）；
    ``title_clean`` 是剥掉前缀后的纯标题。
    ``locked`` 取书籍级 VIP 标记（目录接口没有逐章锁定字段）。
    """

    __slots__ = ("index", "item_id", "title", "locked", "word_number")

    def __init__(self, index, item_id, title, locked=False, word_number=0):
        self.index = index
        self.item_id = item_id
        self.title = title
        self.locked = locked
        self.word_number = word_number

    @property
    def title_clean(self):
        return strip_chapter_prefix(self.title)

    def __repr__(self):
        return "<Chapter %d %s %r>" % (self.index, self.item_id, self.title)


class Book(object):
    """一本（可能被 range 裁剪的）书。

    ``chapters`` 是 ``list[(index, title, paragraphs)]``，index 从 1 连续编号。
    ``missing`` 是 ``list[int]``（1-based 章节序号）。
    """

    def __init__(self, book_id="", book_name="", author="",
                 status_text="", word_count=0, status_header=""):
        self.book_id = book_id
        self.book_name = book_name
        self.author = author
        self.status_text = status_text
        self.status_header = status_header or status_text
        self.word_count = word_count
        self.chapters = []
        self.missing = []

    @property
    def chapter_count(self):
        return len(self.chapters) + len(self.missing)

    @property
    def char_count(self):
        return sum(len("".join(p)) for _, _, p in self.chapters)

    def text(self, indent=True):
        return _render(self, indent)

    def __repr__(self):
        return "<Book %r %d/%d chapters>" % (
            self.book_name, len(self.chapters), self.chapter_count)


def _is_paid(book_info):
    """书籍是否付费（VIP/收费）。

    实测（2026-11，99 本抽样 + 6 本付费书核对）目录接口的
    ``book_info.vip_book`` **恒为 "0"**，即使 ``total_price`` 是 7595/33465
    这类明确收费的书也一样 —— 所以不能只看 vip_book。

    真正能区分的是 ``total_price``（单位：番茄币/分，字符串）：
    免费书恒为 ``"0"``，付费书 > 0。``vip_book`` 非 0 时也算付费（保险）。
    """
    if not book_info:
        return False
    if _to_int(book_info.get("total_price")) > 0:
        return True
    for key in ("vip_book", "custom_total_price", "base_price"):
        if _to_int(book_info.get(key)) > 0:
            return True
    return False


def strip_chapter_prefix(title):
    """``第1章：无能的女友`` -> ``无能的女友``（无前缀时原样返回）。"""
    if not title:
        return ""
    return _CHAPTER_PREFIX.sub("", title).strip() or title.strip()


# ---------------------------------------------------------------------------
# 官方 API 客户端
# ---------------------------------------------------------------------------
class OfficialClient(object):
    """番茄官方 App API 客户端（匿名 IID，自签名）。

    Parameters
    ----------
    timeout : float
        单次 HTTP 超时秒数。
    retries : int
        失败重试次数。
    delay : float
        **每批（15 章）之间**的 sleep 秒数。
    verbose : bool
        打印请求细节。
    log : callable(msg) or None
        自定义日志回调；为 None 时 verbose 走 stderr。
    """

    BATCH = 15

    def __init__(self, timeout=25.0, retries=3, delay=0.4,
                 verbose=False, log=None):
        self.timeout = timeout
        self.retries = retries
        self.delay = delay
        self.verbose = verbose
        self._log_cb = log
        self._did = None
        self._iid = None
        self._dir_cache = {}
        self._meta_cache = {}

    # ---- 日志 ---------------------------------------------------------
    def log(self, msg):
        if self._log_cb is not None:
            try:
                self._log_cb(msg)
            except Exception:
                pass
        elif self.verbose:
            sys.stderr.write("[official_api] %s\n" % msg)

    # ---- 底层请求（带重试） -------------------------------------------
    def _request(self, method, path, body=b"", headers=(), host=HOST,
                 what="request"):
        last = None
        for attempt in range(max(1, self.retries)):
            try:
                st, hd, rb = _http(method, path, body, headers,
                                   host=host, timeout=self.timeout)
                if st.startswith("HTTP/"):
                    code = st.split()[1] if len(st.split()) > 1 else "?"
                    if code == "200" or attempt == self.retries - 1:
                        if self.verbose:
                            self.log("%s -> %s %d bytes"
                                     % (what, st, len(rb)))
                        return st, hd, rb
                    last = OfficialError("%s -> %s" % (what, st))
            except (OSError, ssl.SSLError) as exc:
                last = exc
            time.sleep(0.6 * (2 ** attempt))
        raise OfficialError("%s failed after %d attempts: %s"
                            % (what, self.retries, last))

    # ---- [1] 匿名设备注册 ---------------------------------------------
    def device_register(self):
        body = json.dumps({
            "magic_tag": "ss_app_log",
            "header": {
                "display_name": "novelapp", "update_version_code": "74332",
                "manifest_version_code": "74332", "aid": 1967,
                "channel": CHANNEL, "package": "com.dragon.read",
                "app_name": "novelapp", "version_code": "74332",
                "version_name": VERSION_NAME, "device_model": DEVICE_TYPE,
                "device_brand": "realme", "device_manufacturer": "realme",
                "os_version": DEVICE_OS_VERSION, "os_api": 29,
                "device_platform": "android", "language": "zh", "region": "CN",
                "resolution": "1280*720", "dpi": 240,
                "rom_version": "HSNA.535069.47499261+release-keys",
                "cdid": str(uuid.uuid4()),
                "openudid": "%016x" % random.getrandbits(64),
            },
            "_gen_time": int(time.time()),
        }, separators=(",", ":"))
        st, hd, rb = self._request(
            "POST", "/service/2/device_register/", body,
            [("Content-Type", "application/json"),
             ("User-Agent", USER_AGENT)], host=LOG_HOST, what="device_register")
        try:
            d = json.loads(rb)
            return str(d["device_id_str"]), str(d["install_id_str"])
        except (ValueError, KeyError):
            raise OfficialError("device_register 响应无法解析: %r" % rb[:200])

    @property
    def device(self):
        """``(device_id, install_id)``；首次访问时自动注册并缓存。"""
        if self._did is None:
            self._did, self._iid = self.device_register()
        return self._did, self._iid

    # ---- 查询串 -------------------------------------------------------
    @staticmethod
    def directory_query(did, iid, book_id):
        return ("book_id=%s&book_type=0&aid=1967&device_platform=android"
                "&version_code=74332&update_version_code=74332&iid=%s"
                "&item_data_list_md5=&book_info_md5=&catalog_data_md5="
                "&need_version=true&device_id=%s" % (book_id, iid, did))

    @staticmethod
    def common_query(did, iid, ts_ms):
        return ("iid=%s&device_id=%s&ac=wifi&channel=43536163a&aid=1967"
                "&app_name=novelapp&version_code=74332&version_name=7.4.3.32"
                "&device_platform=android&os=android&ssmix=a&device_type=P30"
                "&device_brand=OPPO&language=zh&os_api=28&os_version=10"
                "&manifest_version_code=74332&resolution=1280*720&dpi=240"
                "&update_version_code=74332&_rticket=%d&host_abi=x86_64"
                "&dragon_device_type=pad&pv_player=74332&compliance_status=0"
                "&need_personal_recommend=1&player_so_load=1"
                "&is_android_pad_screen=1"
                "&rom_version=HSNA.535069.47499261+release-keys"
                "&cdid=c47a6fad-f164-4afd-9ebe-638b09285263"
                % (iid, did, ts_ms))

    # ---- [2] 目录 -----------------------------------------------------
    def _directory(self, book_id):
        book_id = str(book_id)
        if book_id in self._dir_cache:
            return self._dir_cache[book_id]
        did, iid = self.device
        q = self.directory_query(did, iid, book_id)
        st, hd, rb = self._request(
            "GET", "/reading/bookapi/directory/all_items/v?" + q, b"",
            sign_headers(q, b"", did, iid), what="directory")
        try:
            data = json.loads(rb)["data"]
        except (ValueError, KeyError, TypeError):
            raise OfficialError("目录响应无法解析（%d 字节）: %r"
                                % (len(rb), rb[:200]))
        self._dir_cache[book_id] = data
        return data

    def get_meta(self, book_id):
        """书籍元信息，全部来自 ``directory/all_items`` 的 ``data.book_info``。

        取不到的字段给空串 / 0，绝不抛异常（book_info 缺失时也一样）。
        """
        book_id = str(book_id)
        if book_id in self._meta_cache:
            return self._meta_cache[book_id]
        try:
            data = self._directory(book_id)
        except OfficialError:
            meta = {"book_name": "", "author": "", "chapter_count": 0,
                    "status": "", "status_text": "", "word_count": 0,
                    "abstract": "", "category": "", "tags": "",
                    "score": "", "read_cnt_text": "", "book_id": book_id,
                    "is_paid": False}
            self._meta_cache[book_id] = meta
            return meta

        bi = data.get("book_info") or {}
        items = data.get("item_data_list") or data.get("item_list") or []
        status = str(bi.get("status", "") or "")
        meta = {
            "book_id": str(bi.get("book_id") or book_id),
            "book_name": str(bi.get("book_name")
                             or bi.get("original_book_name") or ""),
            "author": str(bi.get("author")
                          or (bi.get("author_info") or {}).get("user_name")
                          or ""),
            "chapter_count": _to_int(bi.get("serial_count")
                                     or bi.get("content_chapter_number")
                                     or len(items)),
            "status": status,
            "status_text": STATUS_TEXT.get(status, ""),
            "word_count": _to_int(bi.get("word_number")),
            "abstract": str(bi.get("abstract") or ""),
            "category": str(bi.get("category") or ""),
            "tags": _tags_of(bi),
            "tags_raw": str(bi.get("tags") or ""),
            "score": str(bi.get("score") or ""),
            "read_cnt_text": str(bi.get("read_cnt_text") or ""),
            "is_paid": _is_paid(bi),
        }
        self._meta_cache[book_id] = meta
        return meta

    def list_chapters(self, book_id):
        """目录 -> ``list[Chapter]``（index 1-based）。

        ``Chapter.locked`` 用**书级**付费标记（``book_info.total_price > 0``
        或 ``vip_book`` 非 0）；目录接口没有逐章锁定字段，见 ``_is_paid``。
        """
        data = self._directory(str(book_id))
        bi = data.get("book_info") or {}
        locked_book = _is_paid(bi)
        items = data.get("item_data_list") or data.get("item_list") or []
        out = []
        for i, it in enumerate(items, 1):
            out.append(Chapter(
                index=i,
                item_id=str(it.get("item_id", "")),
                title=str(it.get("title", "") or ""),
                locked=bool(locked_book),
                word_number=_to_int(it.get("chapter_word_number")),
            ))
        return out

    # ---- [3] registerkey ----------------------------------------------
    def get_chapter_key(self, did=None, iid=None):
        """现做一次 registerkey，返回 16 字节章节 key。

        每次下载会话都必须重新调用；服务端 keyver 每次都会变，禁止硬编码。
        """
        if did is None or iid is None:
            did, iid = self.device
        query = "aid=1967&device_platform=android"
        body = json.dumps({"content": register_content(did), "keyver": 1},
                          separators=(",", ":"))
        st, hd, rb = self._request(
            "POST", "/reading/crypt/registerkey?" + query, body,
            sign_headers(query, b"", did, iid, full=False),
            what="registerkey")
        if not rb:
            raise OfficialError(
                "registerkey 返回 0 字节（HTTP %s）——签名材料或 device 状态无效"
                % st)
        try:
            rk = json.loads(rb)
            key48 = base64.b64decode(rk["data"]["key"])
        except (ValueError, KeyError, TypeError):
            raise OfficialError("registerkey 响应无法解析: %r" % rb[:300])
        if len(key48) != 48:
            raise OfficialError("registerkey key 长度异常: %d" % len(key48))
        self.log("registerkey ok: keyver=%s chkey=%s"
                 % (rk["data"].get("keyver"), chapter_key(key48).hex()))
        return chapter_key(key48)

    # ---- [4][5] 正文 --------------------------------------------------
    def fetch_chapters(self, book_id, item_ids, chkey):
        """取一批章节正文 -> ``{item_id: (title, [paragraphs])}``。

        单次请求不超过 15 章（超出会自动分片）。``crypt_status != 0`` 的章节
        不会出现在返回字典里。
        """
        did, iid = self.device
        out = {}
        ids = [str(x) for x in item_ids]
        for start in range(0, len(ids), self.BATCH):
            chunk = ids[start:start + self.BATCH]
            q = (self.common_query(did, iid, int(time.time() * 1000))
                 + "&item_ids=%s&key_register_ts=0&book_id=%s&req_type=1"
                 % (",".join(chunk), book_id))
            st, hd, rb = self._request(
                "GET", "/reading/reader/batch_full/v?" + q, b"",
                sign_headers(q, b"", did, iid), what="batch_full")
            if len(rb) < 100:
                raise OfficialError("batch_full 返回 %d 字节（HTTP %s）"
                                    % (len(rb), st))
            try:
                items = json.loads(rb)["data"]
            except (ValueError, KeyError, TypeError):
                raise OfficialError("batch_full 响应无法解析: %r" % rb[:200])
            for iid_key, v in items.items():
                if _to_int(v.get("crypt_status")) != 0:
                    self.log("skip %s crypt_status=%s"
                             % (iid_key, v.get("crypt_status")))
                    continue
                content = v.get("content")
                if not content:
                    continue
                try:
                    title, paras = parse_chapter_xhtml(
                        chapter_xhtml(content, chkey))
                except Exception as exc:          # noqa: BLE001 - 单章失败不致命
                    self.log("decrypt fail %s: %s" % (iid_key, exc))
                    continue
                out[str(iid_key)] = (title, paras)
        return out

    def fetch_book(self, book_id, range_start=None, range_end=None,
                   on_progress=None, should_cancel=None):
        """下载整本（或指定章节区间），返回 :class:`Book`。

        ``should_cancel`` 在元数据/章节读取、每批开始/结束与返回前检查，
        供后台任务在下一工作单元及时退出；异常不会被进度回调的兼容性
        ``try/except`` 吞掉。
        """
        if should_cancel is not None:
            should_cancel()
        book_id = str(book_id)
        meta = self.get_meta(book_id)
        if should_cancel is not None:
            should_cancel()
        chapters = self.list_chapters(book_id)
        if should_cancel is not None:
            should_cancel()
        lo = 1 if range_start is None else max(1, int(range_start))
        hi = len(chapters) if range_end is None else min(len(chapters),
                                                         int(range_end))
        picked = [c for c in chapters if lo <= c.index <= hi]

        book = Book(book_id=book_id,
                    book_name=meta.get("book_name", ""),
                    author=meta.get("author", ""),
                    status_text=meta.get("status_text", ""),
                    status_header=STATUS_TEXT_HEADER.get(meta.get("status", ""),
                                                         meta.get("status_text", "")),
                    word_count=int(meta.get("word_count") or 0))
        book.total_chapters = meta.get("chapter_count") or len(picked)
        book.abstract = meta.get("abstract", "")
        book.category = meta.get("category", "")
        book.tags = meta.get("tags", "")
        book.score = meta.get("score", "")
        book.read_cnt_text = meta.get("read_cnt_text", "")

        if not picked:
            if should_cancel is not None:
                should_cancel()
            return book

        chkey = self.get_chapter_key()
        if should_cancel is not None:
            should_cancel()
        got = {}
        total = len(picked)
        batches = [picked[i:i + self.BATCH]
                   for i in range(0, total, self.BATCH)]
        for n, batch in enumerate(batches):
            if should_cancel is not None:
                should_cancel()
            if n:
                time.sleep(self.delay)        # 每批之间
            if should_cancel is not None:
                should_cancel()
            try:
                got.update(self.fetch_chapters(
                    book_id, [c.item_id for c in batch], chkey))
            except OfficialError as exc:
                self.log("batch %d/%d failed: %s" % (n + 1, len(batches), exc))
            if should_cancel is not None:
                should_cancel()
            if on_progress is not None:
                try:
                    on_progress(len(got), total)
                except Exception:
                    pass
            elif self.verbose:
                self.log("progress %d/%d" % (len(got), total))

        if should_cancel is not None:
            should_cancel()
        for i, ch in enumerate(picked, 1):
            hit = got.get(ch.item_id)
            if hit is None:
                book.missing.append(i)
                continue
            title, paras = hit
            book.chapters.append((i, strip_chapter_prefix(title)
                                  or ch.title_clean, paras))
        return book


def _to_int(v):
    try:
        return int(str(v).strip() or 0)
    except (TypeError, ValueError):
        return 0


def _tags_of(book_info):
    """把目录里的分类标签拼成 exe 头部那行 ``都市|系统|穿越|奶爸``。

    ``book_info`` 同时给出几种标签：
      * ``tags`` / ``pure_category_tags``：逗号串，只有 2 项，不够用；
      * ``category_v2`` / ``category_schema``：JSON 串，含全部 tag id + name。

    实测 exe 头部 = **按 category id 升序**取前 4 个名字用 ``|`` 连接
    （本书 id 1/19/37/42 -> 都市/系统/穿越/奶爸，与 exe 完全一致），
    所以这里照此实现；解析不出来时退回 ``tags``。
    """
    if not book_info:
        return ""
    entries = []
    for key in ("category_v2", "category_schema"):
        raw = book_info.get(key)
        if not raw:
            continue
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except (ValueError, TypeError):
            continue
        if not isinstance(data, list):
            continue
        for item in data:
            if not isinstance(item, dict):
                continue
            name = item.get("Name") or item.get("name")
            cid = item.get("ObjectId", item.get("category_id"))
            if name:
                entries.append((_to_int(cid), str(name)))
        if entries:
            break
    if entries:
        entries.sort(key=lambda x: x[0])
        names = []
        for _, name in entries:
            if name not in names:
                names.append(name)
            if len(names) >= TAG_LIMIT:
                break
        if names:
            return "|".join(names)
    return str(book_info.get("tags") or "").replace(",", "|")


def chapter_xhtml(content_b64, chkey):
    """batch_full 的 content -> 解压后的 XHTML 字节。"""
    return zlib.decompressobj(31).decompress(decrypt_chapter(content_b64, chkey))


def parse_chapter_xhtml(xhtml):
    """XHTML -> ``(h1 标题, [段落文本])``。正文是 UTF-8（不是 GBK）。"""
    try:
        s = xhtml.decode("utf-8")
    except UnicodeDecodeError:
        s = xhtml.decode("gb18030", "replace")
    m = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
    title = re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""
    paras = []
    for pm in re.finditer(r"<p\b[^>]*>(.*?)</p>", s, re.S):
        t = re.sub(r"<[^>]+>", "", pm.group(1)).strip()
        if t:
            paras.append(t)
    return title, paras


# ---------------------------------------------------------------------------
# 输出：与 exe 产物逐行对齐的 UTF-8 txt
# ---------------------------------------------------------------------------
def _render(book, indent=True):
    pre = "\u3000\u3000" if indent else ""
    lines = []
    lines.append("书名：%s" % (book.book_name or "（未知）"))
    lines.append("作者：%s" % (book.author or ""))
    lines.append("book_id=%s" % book.book_id)
    lines.append("状态：%s" % (getattr(book, "status_header", "")
                              or getattr(book, "status_text", "")))
    lines.append("评分：%s" % getattr(book, "score", ""))
    lines.append("字数：%s" % (getattr(book, "word_count", 0) or ""))
    lines.append("章节：%d" % book.chapter_count)
    lines.append("分类：%s" % getattr(book, "category", ""))
    lines.append("标签：%s" % getattr(book, "tags", "").replace(",", "|"))
    lines.append("在读：%s" % getattr(book, "read_cnt_text", ""))
    abstract = (getattr(book, "abstract", "") or "").strip()
    if abstract:
        lines.append("")
        lines.append("简介：")
        for aline in abstract.splitlines():
            if not indent:
                aline = aline.lstrip("\u3000 ")
            lines.append(aline)
    lines.append("")
    lines.append("=" * 40)
    lines.append("")
    for index, title, paras in book.chapters:
        lines.append("第%d章：%s" % (index, title))
        lines.append("")
        for p in paras:
            lines.append(pre + p)
            lines.append("")
        lines.append("")
        lines.append("-" * 40)
        lines.append("")
    lines.append("")
    return "\n".join(lines)


def write_txt(book, path, indent=True, overwrite=True, should_cancel=None,
              commit_lock=None):
    """把 :class:`Book` 原子写成 UTF-8（无 BOM、``\\n`` 换行）txt。

    ``indent=False`` 时段落不加 ``\\u3000\\u3000`` 前缀。写入、刷新和关闭
    都在目标同目录的唯一临时文件中完成；全部成功后才提交正式文件。
    ``overwrite=False`` 使用同文件系统硬链接原子创建，绝不覆盖并发出现
    的同名目标。任何异常都会删除本次临时文件，原有成功文件保持不变。
    后台任务可提供 ``should_cancel`` 与 ``commit_lock``：取消只设置合作式标志，
    客户端在提交锁内做最后一次取消检查，从而保证“取消先发生则不提交，提交先发生则返回真实终态”的确定顺序。
    """
    if should_cancel is not None:
        should_cancel()
    text = _render(book, indent)
    path = os.fspath(path)
    parent = os.path.dirname(os.path.abspath(path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=parent)
    os.close(fd)
    try:
        with open(tmp_name, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        with commit_lock if commit_lock is not None else nullcontext():
            if should_cancel is not None:
                should_cancel()
            if overwrite:
                os.replace(tmp_name, path)
            else:
                try:
                    # Atomic no-clobber commit on the same filesystem.  Do not
                    # fall back to os.replace: that would race an existing file.
                    os.link(tmp_name, path)
                except FileExistsError:
                    raise OfficialError("文件已存在（加 --overwrite 覆盖）") from None
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    return path


# ---------------------------------------------------------------------------
# 自检：SM3 / AES / Simon 三个 KAT + 真实捕获的 (protobuf, X-Argus) 回归
# ---------------------------------------------------------------------------
_VECTORS = [
    # 真实 gdb 捕获：(X-Argus 内部 protobuf, 最终头值)，逐字节回归
    # 只保留 5 组以控制体积；完整 12 组见 _fanqie_re/signer.py
    ('08d2a48082041002189c8dadae062204313936372a1032393236323738323637363535373232320a3136313139323137363442147630342e30342e30352d6f762d616e64726f696448c094a04052080000000000000000580060d4d2a0af0d6a06106e34a2b8c772064702870be118a001e205ba01120a0012001a0a676f6f676c65706c61792000',
     '8oFAX7cvK14oynW1Jag4Ka0KdeNJTg00vYx+hOmHoh0v17ZpJkFpGcwU11LpUKXeVmVa0/OjF/M/86wr/t0Yd7TzCfK+RaurtpVcWQ8+sBAqsjuiTAGpiq9CYxEeiQleLw7Ddk85OlCKPAaQ/ayBV2LyqBNdxDOcD65PbTkbRy7gIZBsUsFqjgGBtWgIWMmSF5viIYWLxJl4+pZpHMTXYurYJODErBv7Xa9en9FkUgLXFw=='),
    ('08d2a4808204100218a4e88ace012204313936372a1032393236323738323637363535373232320a313631313932313736343a08372e342e332e333242147630342e30342e30352d6f762d616e64726f696448c094a04052080000000000000000580060d4d2a0af0d6a06106e34a2b8c7720653f93e1b2d48a001e205ba011b0a03503330120231301a0a676f6f676c65706c6179208080808005',
     '8oEcrtbmMr+aNMfsrF8ja9eLNwYzGl72znammJiKJ6JPfSO8DywgujwifUZDVIXxeYHpUl2CT/MB13oS0X+gAcu3UsGENvmUmu9VYXshPAxSFBoRcz948PWJhUO4GHk5k+99FeEOiA0zVxYXTXNywYDYkGvZGNDvXzSsjsYg/dSOsXpS+h3gZw8obGRMS/1bBWuYIKR059D/LemCdh4zgUymOdOdf3WtqzzxjbsSp4PLaUP8uBPX3SE0K4fVWLo5nOI='),
    ('08d2a4808204100218aac882ef072204313936372a1032393236323738323637363535373232320a313631313932313736343a08372e342e332e333242147630342e30342e30352d6f762d616e64726f696448c094a04052080000000000000000580060d4d2a0af0d6a06106e34a2b8c772066ba316caef54a001e205ba011b0a03503330120231301a0a676f6f676c65706c6179208080808005',
     '8oEcrtbmMr+aNMfsrF8ja9eLNwYzGl72znammJiKJ6JPfVU0EkIjy7XvcM/ZQgB9SoET1qg/7pnbqYyedB+s5WJlIrIutdtErajund4gYArLybrWwDpGAw2Nok5zPSosqcOzLKKdnqA55KfbNiN76UUVEHvFnkwhs4FHSx+tQe8CqkTB/VYvxp8xnE4gLpynjQ7evGZPkjC/uOd+Wk4uo0HRAsRQTg6EB7CzlxklcZbxI4AwnTAUjAroda+uZ+AEnys='),
    ('08d2a4808204100218f788a5f7012204313936372a1032393236323738323637363535373232320a313631313932313736343a08372e342e332e333242147630342e30342e30352d6f762d616e64726f696448c094a04052080000000000000000580060d6d2a0af0d6a06106e34a2b8c77206606139b8fef0a001e205ba011b0a03503330120231301a0a676f6f676c65706c6179208080808005',
     '8oEcrtbmMr+aNMfsrF8ja9eLNwYzGl72znammJiKJ6JPfe2PfLXQ6HIYpDiMncgsNdTCfxe8DhPr7aMfu29c5di41Uwk36eK6BQAB2QvIRQA4SE03ToMrcaDi5tTpoZUur4euAeDVozTE34d7PqAY2ZD89ldZORF8MrIExIcjof6yrzf1af+n0i7IfeVteapJtoi1u3sC0m80cuDsVn+eiTCc72oVoQRu7BfulXxBEHCLrYYbjx2HSkP0biQdEl6/o8='),
    ('08d2a4808204100218afa1b08f012204313936372a1032393236323738323637363535373232320a313631313932313736343a08372e342e332e333242147630342e30342e30352d6f762d616e64726f696448c094a04052080000000000000000580060e8d2a0af0d6a06106e34a2b8c77206e41978c952f5a001e205ba011b0a03503330120231301a0a676f6f676c65706c6179208080808005',
     '8oEcrtbmMr+aNMfsrF8ja9eLNwYzGl72znammJiKJ6JPfViyTM9vSJ0Q8K7AMTP8hKjIeYcmH4gu8ske78BGMlq8Z50WucRPKSH+INYJ9qCSTVkF/UO/Uc1IEuCP6RhNQlwPCs9Hena1dL7YuXdXjTjQgspGUuvrqp23mvOcsQGuTL9LPxC9SBHlQgKc5SLLlR3r0P8nTrmI3v1x+SfA4jPuXVcJBD4+Z/0TtAC/p84r2BBtUYS3Wudrt4jiRP7mk5s='),
]


def self_test(verbose=True):
    """跑全部 KAT 与捕获向量；返回失败数量（0 = 全通过）。"""
    bad = 0

    def check(name, got, want):
        nonlocal bad
        ok = got == want
        if not ok:
            bad += 1
        if verbose:
            print("[%s] %s" % ("PASS" if ok else "FAIL", name))
            if not ok:
                print("    got  %s" % (got,))
                print("    want %s" % (want,))

    # 1) SM3 KAT（GB/T 32905-2016 附录 A）
    check("SM3('abc')", sm3(b"abc").hex(),
          "66c7f0f462eeedd9d1f2d46bdc10e4e24167c4875cf2f7a2297da02b8f4ba8e0")
    check("SM3('')", sm3(b"").hex(),
          "1ab21d8355cfa17f8e61194831e81a8f22bec8c728fefb747ed035eb5082aa2b")

    # 2) AES-128 FIPS-197 C.1
    check("AES-128 FIPS-197",
          _aes_encrypt_block(bytes.fromhex("00112233445566778899aabbccddeeff"),
                             _aes_expand_key(bytes(range(16)))).hex(),
          "69c4e0d86a7b0430d8cdb78070b4c55a")

    # 3) Simon-128/256 KAT（NSA 向量，抵消 exe 的半块交换）
    def sw(b):
        return b[8:16] + b[0:8]
    kat = sw(simon_encrypt(bytes(range(32)),
                           sw(bytes.fromhex("6f6f6d20696e2074697320612073696d"))))
    check("Simon-128/256 NSA KAT", kat.hex(),
          "a0a3c8af79552b8d68b8e7ef872af73b")

    # 4) 真实捕获的 X-Argus 逐字节回归
    okv = 0
    for pb_hex, expected in _VECTORS:
        pb = bytes.fromhex(pb_hex)
        got = base64.b64encode(
            TAG_HEAD + aes_cbc_encrypt(
                AES_KEY, AES_IV,
                _pkcs7(PREFIX2 + _xor_obf(PREFIX1 + simon_encrypt(
                    INNER_KEY, _pkcs7(pb)))[::-1] + SUFFIX))).decode()
        if got == expected:
            okv += 1
    check("X-Argus captured vectors (%d)" % len(_VECTORS),
          "%d/%d" % (okv, len(_VECTORS)),
          "%d/%d" % (len(_VECTORS), len(_VECTORS)))

    # 5) 交叉自洽：解 register_content 再解回来
    iv = bytes(range(16))
    content = register_content("2926278267655722", iv)
    raw = base64.b64decode(content)
    pt = aes_cbc_decrypt(REGISTER_KEY_HARD, raw[:16], raw[16:])
    check("register_content round-trip", len(pt), 32)

    if verbose:
        print()
        print("INNER_KEY =", INNER_KEY.hex())
        print("AES_KEY   =", AES_KEY.hex())
        print("AES_IV    =", AES_IV.hex())
        print("X-Argus sample =", x_argus("aid=1967", b"", "2926278267655722",
                                         1794380970)[:48] + "...")
        print("\nself-test: %s" % ("ALL PASS" if bad == 0 else "%d FAILED" % bad))
    return bad


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------
_USAGE = """用法:
  python official_api.py --selftest
  python official_api.py <book_id> <out.txt> [--start N] [--end M]
                         [--delay S] [--quiet] [--no-indent]
"""


def _parse_argv(argv):
    opts = {"selftest": False, "start": None, "end": None, "delay": None,
            "quiet": False, "indent": True, "book": None, "out": None}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--selftest":
            opts["selftest"] = True
        elif a == "--quiet":
            opts["quiet"] = True
        elif a == "--no-indent":
            opts["indent"] = False
        elif a in ("--start", "--end", "--delay"):
            i += 1
            if i >= len(argv):
                raise OfficialError("%s 缺少取值" % a)
            val = argv[i]
            opts[a[2:]] = float(val) if a == "--delay" else int(val)
        elif a.startswith("--start=") or a.startswith("--end="):
            k, _, v = a[2:].partition("=")
            opts[k] = int(v)
        elif a.startswith("--delay="):
            opts["delay"] = float(a.split("=", 1)[1])
        elif a in ("-h", "--help"):
            sys.stdout.write(_USAGE)
            sys.exit(0)
        elif a.startswith("--"):
            raise OfficialError("未知参数: %s" % a)
        elif opts["book"] is None:
            opts["book"] = a
        elif opts["out"] is None:
            opts["out"] = a
        else:
            raise OfficialError("多余参数: %s" % a)
        i += 1
    return opts


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        opts = _parse_argv(argv)
    except OfficialError as exc:
        sys.stderr.write("%s\n\n%s" % (exc, _USAGE))
        return 2

    if opts["selftest"]:
        return 0 if self_test() == 0 else 1
    if not opts["book"] or not opts["out"]:
        sys.stderr.write(_USAGE)
        return 2

    quiet = opts["quiet"]
    say = (lambda m: None) if quiet else (lambda m: print(m, flush=True))
    say_fn = print if not quiet else (lambda *a, **k: None)

    client = OfficialClient(delay=0.6 if opts["delay"] is None else opts["delay"],
                            verbose=not quiet, log=say)
    t0 = time.time()
    try:
        did, iid = client.device
        say("device: did=%s iid=%s" % (did, iid))
        meta = client.get_meta(opts["book"])
        say("meta: %s / %s / %s / %s章 / %s字"
            % (meta["book_name"] or "（未知）", meta["author"] or "（未知）",
               meta["status_text"] or "（未知）",
               meta["chapter_count"], meta["word_count"]))
        chapters = client.list_chapters(opts["book"])
        say("chapters: %d" % len(chapters))
        if not chapters:
            raise OfficialError("目录为空")

        state = {"n": 0}

        def on_progress(done, total):
            state["n"] += 1
            say_fn("  batch %d/%d  %d/%d chapters  %.1fs"
                   % (state["n"], (total + client.BATCH - 1) // client.BATCH,
                      done, total, time.time() - t0))

        book = client.fetch_book(opts["book"], opts["start"], opts["end"],
                                 on_progress=on_progress)
        write_txt(book, opts["out"], indent=opts["indent"])
        dt = time.time() - t0
        say("")
        say("wrote %s" % os.path.abspath(opts["out"]))
        say("chapters: %d/%d, missing: %d%s"
            % (len(book.chapters), book.chapter_count, len(book.missing),
               (" [" + ", ".join(str(i) for i in book.missing) + "]")
               if book.missing else ""))
        say("chars: %d, elapsed: %.1fs" % (book.char_count, dt))
        return 0 if not book.missing else 3
    except OfficialError as exc:
        sys.stderr.write("ERROR: %s\n" % exc)
        return 2
    except KeyboardInterrupt:
        sys.stderr.write("interrupted\n")
        return 130


if __name__ == "__main__":
    sys.exit(main())
