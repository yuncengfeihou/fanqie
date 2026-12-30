#!/usr/bin/env python3
"""探测 BookAlbumAlgoType 中其它榜单算法是否在已知 cell 上可用。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

OUT = Path(__file__).resolve().parent / "audit"
c = F.FanqieClient(timeout=30, retries=3)

NOVEL_ALGOS = [105, 116, 117, 118, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128,
               130, 132, 133, 134, 135, 137, 141, 142, 143, 146, 156, 179, 180, 181,
               182, 183, 184, 185, 186, 187, 188, 200, 201, 202, 204, 205, 207, 208,
               209, 210, 219, 220, 147, 156, 159, 160, 161, 169, 170, 171, 172, 173]
PUB_ALGOS = [112, 113, 114, 129, 130, 131, 165, 166, 174, 196, 197, 210, 211, 212, 213, 214]
rows = []


def probe(label, cell_id, glt, genre_type, algo):
    p = {
        "change_type": 1, "offset": 0, "limit": 30, "cell_id": cell_id,
        "algo_type": algo, "category_id": 0, "list_type": "daily",
        "gender_list_type": glt, "genre_type": genre_type,
    }
    try:
        j = c._app_get("/reading/bookapi/bookmall/cell/change/v1/", p)
        d = j.get("data") or {}
        cv = d.get("cell_view") or {}
        books = cv.get("book_data") or []
        row = {
            "group": label, "requested_algo": algo, "response_algo": cv.get("algo"),
            "cell_name": cv.get("cell_name"), "count": len(books),
            "has_more": d.get("has_more"), "next_offset": d.get("next_offset"),
            "top": [b.get("book_name") for b in books[:2]],
            "top_cat": [b.get("category") for b in books[:2]],
            "code": j.get("code"),
        }
    except Exception as exc:
        row = {"group": label, "requested_algo": algo, "error": repr(exc)}
    rows.append(row)
    if "error" in row:
        print(label, algo, "ERR", row["error"])
    elif row["count"]:
        print("%-6s req=%s resp=%-4s cell=%-8s n=%-2d more=%-5s top=%s" % (
            label, algo, row["response_algo"], row["cell_name"], row["count"],
            row["has_more"], row["top"]))


print("== male cell, genre_type=0 ==")
for algo in sorted(set(NOVEL_ALGOS)):
    probe("male", "7012498777642631182", 2, 0, algo)
print("== female cell, genre_type=0 ==")
for algo in [105, 116, 130, 132, 133, 134, 135, 137, 141, 142, 143, 146, 179, 180, 181,
             182, 183, 184, 185, 186, 187, 188, 200, 201, 202, 204, 205, 207, 208, 209,
             210, 219, 220, 123, 124, 125, 126, 127, 128, 132, 133, 134]:
    probe("female", "7012498777642631182", 0, 0, algo)
print("== audio, genre_type=1, male/female ==")
for glt in (2, 0):
    for algo in [105, 132, 133, 134]:
        probe("audio%s" % glt, "7012498777642631182", glt, 1, algo)
print("== publication cell ==")
for algo in PUB_ALGOS:
    probe("pub", "6943473182519066661", 1, 160, algo)

(OUT / "extra_algo_probe.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
print("saved", OUT / "extra_algo_probe.json")
