#!/usr/bin/env python3
"""Run the final FQ-AGENT-002 suites sequentially and retain sanitized evidence.

Usage from the project root:
    python -X utf8 research/audit/agent_p1_p2/final/run_final_suites.py

The runner never imports project modules.  It clears FANQIE_* and PYTHONPATH,
uses temporary directories inside the tests themselves, and replaces local
root/home/temp prefixes in captured logs before writing evidence.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
SUITES = (
    ("offline", "tests/test_offline.py", "unittest"),
    ("live", "tests/live_smoke.py", "pass_lines"),
    ("web", "tests/web_smoke.py", "pass_lines"),
    ("mcp", "tests/test_mcp.py", "unittest"),
    ("agent_delivery", "tests/test_agent_delivery.py", "unittest"),
    ("agent_p1", "tests/test_agent_p1.py", "unittest"),
    ("agent_p2", "tests/test_agent_p2.py", "unittest"),
    ("exports_unit", "tests/test_agent_exports_unit.py", "unittest"),
    ("jobs_unit", "tests/test_download_jobs_unit.py", "unittest"),
    ("projection_unit", "tests/test_detail_projection_unit.py", "unittest"),
)
ARTIFACTS = (
    "fanqie-agent.zip",
    "fanqie-cli-skill.zip",
    "fanqie-agent.manifest.json",
    "fanqie-cli-skill.manifest.json",
    "SHA256SUMS.txt",
)


def clean_env() -> dict[str, str]:
    env = dict(os.environ)
    removed = []
    for key in list(env):
        if key.startswith("FANQIE_") or key in ("PYTHONPATH", "PYTHONSTARTUP"):
            removed.append(key)
            env.pop(key, None)
    env["PYTHONIOENCODING"] = "utf-8"
    return env, removed


def sanitize(text: str, prefixes: list[str]) -> str:
    variants = set()
    for prefix in prefixes:
        if not prefix:
            continue
        variants.add(prefix)
        variants.add(prefix.replace("\\", "\\\\"))
        variants.add(prefix.replace("\\", "/"))
    for prefix in sorted(variants, key=len, reverse=True):
        text = text.replace(prefix, "<local-path>")
    text = text.replace(str(ROOT), "<project-root>")
    return text


def private_path_leak(text: str, prefixes: list[str]) -> bool:
    for prefix in prefixes:
        if not prefix:
            continue
        for variant in (prefix, prefix.replace("\\", "\\\\"), prefix.replace("\\", "/")):
            if variant and variant in text:
                return True
    return str(ROOT) in text


def count_result(text: str, kind: str) -> int | None:
    if kind == "unittest":
        match = re.search(r"Ran (\d+) tests?", text)
    else:
        matches = re.findall(r"(?m)^\[PASS\]", text)
        if matches:
            return len(matches)
        match = re.search(r"(\d+)\s+(?:tests?|checks?)\s+passed", text, re.I)
    return int(match.group(1)) if match else None


def artifact_hashes() -> list[dict[str, object]]:
    rows = []
    for name in ARTIFACTS:
        path = ROOT / "dist" / name
        data = path.read_bytes()
        rows.append({"file": name, "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()})
    return rows


def main() -> int:
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    env, removed = clean_env()
    prefixes = [str(ROOT), str(Path.home()), str(Path(tempfile.gettempdir()))]
    results = []
    for key, script, kind in SUITES:
        suite_started = datetime.now().astimezone().isoformat(timespec="seconds")
        clock = time.monotonic()
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / script)],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", timeout=900,
        )
        duration = round(time.monotonic() - clock, 3)
        text = sanitize(proc.stdout, prefixes)
        if key == "live":
            text = re.sub(r"(?m)^(\[PASS\].*\bfirst=)[^\s]+", r"\1<present>", text)
        privacy_ok = not private_path_leak(text, prefixes)
        (OUT / (key + ".txt")).write_text(text, encoding="utf-8")
        count = count_result(text, kind)
        row = {
            "suite": key,
            "script": script,
            "started_at": suite_started,
            "duration_seconds": duration,
            "exit_code": proc.returncode,
            "test_count": count,
            "status": "passed" if proc.returncode == 0 else "failed",
            "private_path_scan_pass": privacy_ok,
            "evidence": (Path(__file__).resolve().parent / (key + ".txt"))
                .relative_to(ROOT).as_posix(),
        }
        results.append(row)
        print("%s: exit=%d count=%s duration=%.3fs" %
              (key, proc.returncode, count, duration), flush=True)

    forced = [row for row in results if not row["suite"].endswith("_unit")]
    units = [row for row in results if row["suite"].endswith("_unit")]
    payload = {
        "schema": "fanqie-agent-p1-p2-final-suites-v1",
        "started_at": started,
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "timezone": str(datetime.now().astimezone().tzinfo),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "environment": {
            "fanqie_and_pythonpath_variables_removed": sorted(removed),
            "remaining_fanqie_variable_count": sum(
                1 for key in env if key.startswith("FANQIE_")),
            "pythonpath_present": "PYTHONPATH" in env,
        },
        "suites": results,
        "forced_suite_count": sum(row["test_count"] or 0 for row in forced),
        "unit_suite_count": sum(row["test_count"] or 0 for row in units),
        "all_passed": all(row["exit_code"] == 0 and row["private_path_scan_pass"]
                          for row in results),
        "artifacts": artifact_hashes(),
        "notes": [
            "Dynamic live data is asserted by identity, shape and pagination relationships, not fixed ranks or counts.",
            "Logs replace local root/home/temp prefixes before retention; no credentials or response bodies are added by this runner.",
        ],
    }
    payload["total_test_count"] = (payload["forced_suite_count"]
                                   + payload["unit_suite_count"])
    (OUT / "suite_results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("TOTAL: forced=%d unit=%d all=%s" %
          (payload["forced_suite_count"], payload["unit_suite_count"],
           payload["all_passed"]))
    return 0 if payload["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
