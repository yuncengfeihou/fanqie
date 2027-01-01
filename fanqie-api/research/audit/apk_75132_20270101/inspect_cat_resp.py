import json
from pathlib import Path

LOG = Path(__file__).resolve().parents[3] / ".cache" / "app_capture_75132" / "requests.jsonl"
for line in LOG.read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    if "new_category/front" in r["path"]:
        d = json.loads(r["resp_body"])["data"]
        for k, v in d.items():
            print(k, type(v).__name__, (len(v) if hasattr(v, "__len__") else ""))
        print("--- category_tab_config ---")
        print(json.dumps(d.get("category_tab_config"), ensure_ascii=False)[:4000])
        print("--- category_tab_data ---")
        print(json.dumps(d.get("category_tab_data"), ensure_ascii=False)[:4000])
        print("--- rule ---")
        print(json.dumps(d.get("rule"), ensure_ascii=False)[:2000])
        break
