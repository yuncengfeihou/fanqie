#!/usr/bin/env python3
"""提取 DEX 字符串池中的 Retrofit/TTNet 服务定义字面量（$GET/$POST ...）。"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import iter_dex  # noqa: E402

APK = Path(r"<downloads>\novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk")
OUT = HERE / "audit"
OUT.mkdir(exist_ok=True)

METHOD_RE = re.compile(r"^\$(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)\s+(\S+)\s*$")
ROUTE_SUB_RE = re.compile(
    r"(?<![A-Za-z0-9_])(/(?:reading|app|api|novel|bookapi|usercenter|passport|service|aweme|webcast|share_strategy|reading_offline|ugc|comment|user)/[A-Za-z0-9_./{}:$\-]{2,200})"
)
URL_SUB_RE = re.compile(r"https?://[^\s\"'<>\\)\]}]+")

# 服务定义（含方法）与出现位置
services = {}
sources = {}
for dex_name, dex in iter_dex(str(APK)):
    for idx, s in enumerate(dex.all_strings()):
        if not s:
            continue
        if s[0] == "$":
            m = METHOD_RE.match(s)
            if m:
                http_method, path = m.group(1), m.group(2)
                key = (http_method, path)
                services.setdefault(key, set()).add(dex_name)
    # 不在此处保存大字符串池

# 第二遍：找到完整路径（包括不带 $ 方法的路径）并追踪来源 class/method
path_to_refs = {}
target_paths = {p for _, p in services}
for dex_name, dex in iter_dex(str(APK)):
    for i in range(dex.string_ids_size):
        s = dex.string(i)
        if not s:
            continue
        if s in target_paths or s[0] == "/" and any(s.startswith(pref) for pref in (
            "/reading/", "/app/", "/api/", "/novel/", "/bookapi/", "/service/", "/usercenter/",
            "/passport/", "/reading_offline/", "/ugc/", "/share_strategy/", "/aweme/",
        )):
            path_to_refs.setdefault(s, set()).add(dex_name)
        for m in ROUTE_SUB_RE.finditer(s):
            path_to_refs.setdefault(m.group(1), set()).add(dex_name)

# 建立 字符串索引 -> 路径集合，再扫描方法 bytecode 引用（只针对已命中的路径索引）
# 为避免内存保存 1.4M 字符串，第二遍按 dex 重建 subset。
refs = {}  # path -> set(("dex", "class", "method"))
for dex_name, dex in iter_dex(str(APK)):
    idx_to_paths = {}
    for i in range(dex.string_ids_size):
        s = dex.string(i)
        if not s:
            continue
        if s in path_to_refs:
            idx_to_paths.setdefault(i, set()).add(s)
        for m in ROUTE_SUB_RE.finditer(s):
            idx_to_paths.setdefault(i, set()).add(m.group(1))
    if not idx_to_paths:
        continue
    for ci in range(dex.class_defs_size):
        c = dex.class_data(ci)
        for mc, mn, mr, mp, ac, code_off in c["methods"]:
            if not code_off:
                continue
            try:
                import struct
                insns_size = struct.unpack_from("<I", dex.data, code_off + 12)[0]
                start = code_off + 16
                words = struct.unpack_from("<%dH" % insns_size, dex.data, start)
            except Exception:
                continue
            i = 0
            while i < len(words):
                op = words[i] & 0xFF
                if op == 0x1A and i + 1 < len(words):
                    si = words[i + 1]
                    i += 2
                elif op == 0x1B and i + 2 < len(words):
                    si = words[i + 1] | (words[i + 2] << 16)
                    i += 3
                else:
                    i += 1
                    continue
                paths = idx_to_paths.get(si)
                if paths:
                    for p in paths:
                        refs.setdefault(p, set()).add((dex_name, c["descriptor"], mn))

rows = []
for (method, path), dexes in sorted(services.items()):
    rows.append((method, path, ",".join(sorted(dexes))))
(OUT / "service_routes.tsv").write_text(
    "method\tpath\tdex\n" + "\n".join("%s\t%s\t%s" % r for r in rows) + "\n",
    encoding="utf-8")

all_paths = sorted(path_to_refs)
(OUT / "all_routes_full.txt").write_text("\n".join(all_paths) + "\n", encoding="utf-8")

with (OUT / "route_method_refs.tsv").open("w", encoding="utf-8") as f:
    f.write("path\trefs\n")
    for p in all_paths:
        f.write("%s\t%s\n" % (
            p, " | ".join("%s:%s.%s" % (d, c, m.replace(";", ""))
                          for d, c, m in sorted(refs.get(p, ())))))

print("service definitions:", len(services))
print("all paths:", len(all_paths))
print("paths with method refs:", sum(1 for p in all_paths if refs.get(p)))
for method, path, dexes in rows[:240]:
    print(method, path)
