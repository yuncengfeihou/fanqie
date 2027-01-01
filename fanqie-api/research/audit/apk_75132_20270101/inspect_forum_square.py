import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
for line in LOG.read_text(encoding="utf-8").splitlines():
    try:
        r = json.loads(line)
    except Exception:
        continue
    if "/reading/ugc/forum/square/v" in r["path"]:
        print("ts", r["ts"], "method", r["method"], "query", r.get("query"))
        b = json.loads(r.get("resp_body") or "{}")
        print("top", list(b.keys()))
        d = b.get("data") or {}
        print("data keys", list(d.keys()))
        for k, v in d.items():
            if isinstance(v, list):
                print(k, "list len", len(v), "first", json.dumps(v[0], ensure_ascii=False)[:600] if v else "")
            elif isinstance(v, dict):
                print(k, "dict keys", list(v.keys())[:30])
            else:
                print(k, "=", str(v)[:200])
        break
