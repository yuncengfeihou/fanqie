#!/usr/bin/env python3
"""扫描所有 DEX 方法，用真实 const-string 找出带 $GET/$POST 路由的接口方法。"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from dex_inspect import iter_dex  # noqa: E402
from dex_code import code_strings  # noqa: E402

APK = Path(r"<downloads>\novelapp_43536163a_v1327_74732_74732_747e_1795763001.apk")
OUT = HERE / "audit"
OUT.mkdir(exist_ok=True)
ROUTE_RE = re.compile(r"^\$(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)\s+(/.+)$")

rows = []
total_methods = 0
for dex_name, dex in iter_dex(str(APK)):
    for ci in range(dex.class_defs_size):
        cd = dex.class_data(ci)
        for mc, mn, mr, mp, access, code_off in cd["methods"]:
            if not code_off:
                continue
            total_methods += 1
            strings = code_strings(dex, code_off)
            routes = []
            for s in strings:
                if s and s.startswith("$"):
                    m = ROUTE_RE.match(s)
                    if m:
                        routes.append((m.group(1), m.group(2)))
            if not routes:
                continue
            # 同一个方法可能同时出现多个路由字面量（重试/日志）；全部保留
            for method, path in routes:
                rows.append((dex_name, cd["descriptor"], mn, mr, ",".join(mp), method, path))

# 去重，保留顺序
seen = set()
uniq = []
for row in rows:
    if row not in seen:
        seen.add(row)
        uniq.append(row)

out = OUT / "service_method_map.tsv"
with out.open("w", encoding="utf-8") as f:
    f.write("dex\tclass\tmethod\treturn\tparams\thttp\tpath\n")
    for row in uniq:
        f.write("\t".join(row) + "\n")

# 路由 -> 方法（只保留有 Request/Response 模型签名或 BookApiService 的）
by_path = {}
for row in uniq:
    by_path.setdefault(row[6], []).append(row)
with (OUT / "route_to_service_methods.txt").open("w", encoding="utf-8") as f:
    for path in sorted(by_path):
        rows_for = by_path[path]
        # 优先返回 Response 类型、包含 Request 参数的同步实现
        best = [r for r in rows_for if "Response" in r[3] and "Request" in r[4]] or rows_for
        f.write("%s\t%s\n" % (path, " | ".join(
            "%s.%s->%s(%s)" % (r[1].replace("L", "").replace(";", ""), r[2], r[3], r[4]) for r in best[:4])))
print("methods scanned", total_methods)
print("route rows", len(uniq), "unique paths", len(by_path))
print("written", out)
