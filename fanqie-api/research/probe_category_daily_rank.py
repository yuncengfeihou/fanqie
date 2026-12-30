#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fanqie_api as F  # noqa: E402

c = F.FanqieClient(timeout=30, retries=4)
ids = "0,37,19,1,3,7,5,36,452,511,522,259,262,8,257,1079"
names = "全部,穿越,系统,都市,现代言情,玄幻,古代言情,重生,架空,东方玄幻,打脸,奇幻仙侠,都市脑洞,科幻末世,玄幻脑洞,衍生"
base = {
    "rank_gender": 2,
    "category_id_list": ids,
    "category": "全部",
    "category_id": 0,
}
variants = [
    ("base", {}),
    ("cat37", {"category": "穿越", "category_id": 37}),
    ("cat511", {"category": "东方玄幻", "category_id": 511}),
    ("female", {"rank_gender": 0}),
    ("both_list", {"rank_gender": 0, "category_id_list": "0,748,1140"}),
]
for label, extra in variants:
    p = dict(base)
    p.update(extra)
    try:
        j = c._app_get("/reading/bookapi/category_daily_ranklist/v1/", p)
        print("\n==", label, "code", j.get("code"), "keys", sorted(j.keys()),
              "data_type", type(j.get("data")).__name__)
        d = j.get("data")
        if isinstance(d, dict):
            print("data keys", list(d.keys()))
            print(json.dumps(d, ensure_ascii=False)[:1800])
        else:
            print(json.dumps(j, ensure_ascii=False)[:1800])
    except Exception as exc:
        print(label, "ERR", repr(exc))
