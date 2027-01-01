#!/usr/bin/env python3
"""Summarize captured 7.5.1.32 responses for rank/category/forum."""
import json
import sys
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"


def records():
    for line in LOG.read_text(encoding="utf-8").splitlines():
        try:
            yield json.loads(line)
        except Exception:
            pass


def body(rec):
    try:
        return json.loads(rec.get("resp_body") or "null")
    except Exception:
        return None


def summarize_new_category():
    for r in records():
        if "new_category/front" not in r["path"]:
            continue
        b = body(r)
        print("== new_category/front", r["ts"], "query=", r["query"])
        d = (b or {}).get("data") or {}
        print("data keys:", list(d.keys()))
        cfg = d.get("category_tab_config") or d.get("categoryTabConfig") or []
        print("category_tab_config len:", len(cfg))
        for item in cfg[:30]:
            if isinstance(item, dict):
                print("  cfg:", {k: item.get(k) for k in list(item)[:12]})
        td = d.get("category_tab_data") or d.get("categoryTabData") or []
        print("category_tab_data len:", len(td))
        for item in td[:30]:
            if isinstance(item, dict):
                print("  tab:", {k: item.get(k) for k in list(item)[:12]})
        for key in ("hot_category", "down_category", "hotCategory", "downCategory"):
            v = d.get(key)
            if v is not None:
                print(key, "type", type(v).__name__, "len", len(v) if hasattr(v, "__len__") else None)
        break


def summarize_bookmall_tab():
    for r in records():
        if "/reading/bookapi/bookmall/tab/v" not in r["path"]:
            continue
        b = body(r)
        print("== bookmall/tab", r["ts"], "status", r.get("status"))
        d = (b or {}).get("data") or {}
        print("data keys:", list(d.keys())[:30])
        # walk for cell-ish dicts
        def walk(o, path=""):
            if isinstance(o, dict):
                if "cell_id" in o or "cellId" in o or "cell_selector" in o:
                    cid = o.get("cell_id") or o.get("cellId")
                    name = o.get("cell_name") or o.get("cellName") or o.get("name")
                    sel = o.get("cell_selector")
                    if cid or name:
                        print("  cell:", path, "id=", cid, "name=", name, "selector=", (len(sel) if isinstance(sel, list) else sel))
                for k, v in o.items():
                    walk(v, path + "/" + str(k))
            elif isinstance(o, list):
                for i, v in enumerate(o[:200]):
                    walk(v, path + f"[{i}]")
        walk(d)
        break


def summarize_cell_change():
    for r in records():
        if "bookmall/cell/change" not in r["path"]:
            continue
        b = body(r)
        print("== cell/change", r["ts"], "query=", r["query"])
        d = (b or {}).get("data") or {}
        print("data keys:", list(d.keys())[:30])
        cv = d.get("cell_view") or {}
        print("cell_view:", {k: cv.get(k) for k in ("cell_id", "cell_name", "cell_operation_type_text", "cell_type") if k in cv})
        sel = cv.get("cell_selector") or []
        print("selector len:", len(sel))
        for s in sel[:40]:
            print("  sel:", {k: s.get(k) for k in list(s)[:12]} if isinstance(s, dict) else s)
        break


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("all", "category"):
        summarize_new_category()
    if what in ("all", "tab"):
        summarize_bookmall_tab()
    if what in ("all", "cell"):
        summarize_cell_change()
