#!/usr/bin/env python3
"""Extract the new 1.2.1 standard ZIP into an isolated after/ copy and place
the untouched maintenance probes one level above the package root."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
REWORK = ROOT / "research" / "audit" / "agent_p1_p2" / "rework_1.2.1"
SRC = ROOT / "research" / "audit" / "independent_1.2.0_R01"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    after = REWORK / "after"
    if after.exists():
        print("after 目录已存在，拒绝覆盖：%s" % after)
        return 1
    (after / "fanqie-agent").mkdir(parents=True)
    zip_path = ROOT / "dist" / "fanqie-agent.zip"
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(after)
    for name in ("probe.py", "sources.py"):
        shutil.copy2(SRC / name, after / name)
    record = {
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "zip": {"file": zip_path.name, "bytes": zip_path.stat().st_size,
                "sha256": sha(zip_path)},
        "probe_sha256": {n: sha(after / n) for n in ("probe.py", "sources.py")},
        "manifest": json.loads((after / "fanqie-agent" / "manifest.json")
                               .read_text(encoding="utf-8")),
    }
    (after / "prepare_record.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("checked_at", "zip",
                                             "probe_sha256")},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
