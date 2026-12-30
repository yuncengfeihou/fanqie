#!/usr/bin/env python3
"""Run a maintenance probe from an extracted package root with clean env.

Usage: python run_probe.py <extracted-package-root> <probe.py|sources.py> <out.json>
Writes combined stdout to <out.json>, stderr to <out.json>.stderr and a receipt
next to the output; never modifies the probe files.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


def main() -> int:
    root = Path(sys.argv[1]).resolve()
    probe = Path(sys.argv[2]).resolve()
    out = Path(sys.argv[3]).resolve()
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("FANQIE_") and k.upper() != "PYTHONPATH"}
    env["PYTHONIOENCODING"] = "utf-8"
    started = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(probe)],
        cwd=str(root), env=env, capture_output=True, timeout=180,
    )
    elapsed = round(time.perf_counter() - started, 3)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(proc.stdout)
    out.with_suffix(out.suffix + ".stderr").write_bytes(proc.stderr)
    receipt = {
        "executed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "cwd": str(root),
        "probe": probe.name,
        "exit_code": proc.returncode,
        "elapsed_seconds": elapsed,
        "stdout_bytes": len(proc.stdout),
        "stderr_bytes": len(proc.stderr),
        "stdout_sha256": __import__("hashlib").sha256(proc.stdout).hexdigest(),
    }
    out.with_suffix(out.suffix + ".receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0 if proc.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
