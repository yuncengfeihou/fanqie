#!/usr/bin/env python3
"""Preserve the 1.2.0 release artifacts and extract an isolated copy for the
maintenance-provided independent probes (run before any source change)."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]  # fanqie-api/
REWORK = ROOT / "research" / "audit" / "agent_p1_p2" / "rework_1.2.1"
SRC = ROOT / "research" / "audit" / "independent_1.2.0_R01"
EXPECTED = {
    "fanqie-agent.zip": "9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445",
    "fanqie-cli-skill.zip": "508a3403d049e1fb00631ccf22300c6d856bd0c930842dd1df544d9ebe5e5398",
    "fanqie-agent.manifest.json": "0f7d08f74d073d106e559b83ec126c46b191f04866b9827eea38e91e407fab3f",
    "fanqie-cli-skill.manifest.json": "ae1e91623401d65195a144b0c62e70c587ccc82828ded692814331accc3e3565",
    "SHA256SUMS.txt": "2f2a3766925657f61a6845139d0b644da7aec2143d6ca60d78876c1a92fe9006",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    dist = ROOT / "dist"
    backup = REWORK / "original_1.2.0_dist"
    backup.mkdir(parents=True, exist_ok=True)
    record = {"checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
              "files": {}}
    for name, expected in EXPECTED.items():
        src = dist / name
        actual = sha(src)
        if actual != expected:
            print("1.2.0 原件摘要不符：%s %s != %s" % (name, actual, expected))
            return 1
        shutil.copy2(src, backup / name)
        record["files"][name] = {"bytes": src.stat().st_size, "sha256": actual}
    (backup / "original_hashes.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    before = REWORK / "before"
    if before.exists():
        print("before 目录已存在，拒绝覆盖：%s" % before)
        return 1
    (before / "fanqie-agent").mkdir(parents=True)
    with zipfile.ZipFile(backup / "fanqie-agent.zip") as zf:
        zf.extractall(before)
    for name in ("probe.py", "sources.py"):
        shutil.copy2(SRC / name, before / name)
    extracted = sorted(p.relative_to(before / "fanqie-agent").as_posix()
                       for p in (before / "fanqie-agent").rglob("*") if p.is_file())
    record["extracted_files"] = extracted
    record["probe_sha256"] = {n: sha(before / n) for n in ("probe.py", "sources.py")}
    (REWORK / "before" / "prepare_record.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
