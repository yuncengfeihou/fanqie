import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
for line in LOG.read_text(encoding="utf-8").splitlines():
    try:
        r = json.loads(line)
    except Exception:
        continue
    if "/reading/ugc/forum/square/v" in r["path"]:
        d = json.loads(r["resp_body"])["data"]
        print("tab_info:", json.dumps(d["tab_info"], ensure_ascii=False))
        cd = d["cell_data"]
        for k in cd:
            print("=== tab", k, "type", type(cd[k]).__name__)
            v = cd[k]
            if isinstance(v, dict):
                print("keys", list(v.keys()))
                for kk, vv in v.items():
                    print("  ", kk, type(vv).__name__, (len(vv) if hasattr(vv, "__len__") else vv))
                    if isinstance(vv, list) and vv:
                        print("     first", json.dumps(vv[0], ensure_ascii=False)[:700])
            elif isinstance(v, list):
                print("len", len(v))
                for c in v[:6]:
                    print("  cell", {kk: c.get(kk) for kk in ("cell_name", "cell_type", "cell_id", "name", "title", "show_type") if isinstance(c, dict) and kk in c})
                    print("    ", json.dumps(c, ensure_ascii=False)[:500])
        break
