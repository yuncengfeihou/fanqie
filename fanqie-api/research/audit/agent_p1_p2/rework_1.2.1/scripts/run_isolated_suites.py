#!/usr/bin/env python3
"""Build and run the required FQ-AGENT-002 regression suites in a clean
isolated source copy; retain sanitized per-suite logs and timings.

Run from anywhere:
    python -B -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_isolated_suites.py

The authoritative tree is only read.  The isolated copy excludes this
rework_1.2.1 evidence tree, runtime data, caches and the previous dist so every
artifact is rebuilt from the same source that is under test.  Read-only
baseline/acceptance fixtures under research/ are copied because historical
delivery tests read them.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[5]
REWORK = Path(__file__).resolve().parents[1]
FINAL = REWORK / "final"
ISO_PARENT = REWORK / "isolated"
ISO = ISO_PARENT / "fanqie-api"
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
COPY_DIRS = ("tools", "packaging", "skill", "dsh-bundle", "licenses", "web",
             "tests", "docs")
ROOT_SUFFIXES = {".py", ".md", ".json", ".txt", ".yml", ".yaml", ".toml",
                 ".ini", ".cfg"}
PRIVATE_NAMES = {".cache", "__pycache__", ".git", "bookshelf", "downloads",
                 "snapshots", "backups", "exports", "jobs", "node_modules",
                 ".venv", "venv", "device.json", "shelf.json"}


def clean_env():
    allowed = ("SystemRoot", "WINDIR", "PATH", "PATHEXT", "TEMP", "TMP",
               "COMSPEC", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
               "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA",
               "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
               "SYSTEMDRIVE", "HOMEDRIVE", "HOMEPATH", "USERNAME",
               "PYTHONIOENCODING")
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def copy_source() -> None:
    if ISO.exists():
        resolved = ISO.resolve()
        expected = (ISO_PARENT / "fanqie-api").resolve()
        if resolved != expected or not resolved.is_relative_to(REWORK.resolve()):
            raise SystemExit("拒绝删除非隔离路径：%s" % resolved)
        shutil.rmtree(ISO)
    ISO.mkdir(parents=True, exist_ok=True)
    for path in sorted(ROOT.iterdir()):
        if not path.is_file():
            continue
        if path.name in PRIVATE_NAMES or path.suffix.lower() not in ROOT_SUFFIXES:
            continue
        shutil.copy2(path, ISO / path.name)

    def ignore(_directory, names):
        return {name for name in names
                if name.lower() in PRIVATE_NAMES
                or name.endswith((".pyc", ".pyo"))}

    for dirname in COPY_DIRS:
        src = ROOT / dirname
        if src.exists():
            shutil.copytree(src, ISO / dirname, ignore=ignore,
                            dirs_exist_ok=True)
    # Old A01-A16 regression tests read historical baseline/appendices under
    # research/audit and create temporary verification dirs there.  Keep that
    # historical tree in the isolated copy, excluding this rework evidence
    # tree itself (which contains the isolated copy) so writes stay isolated.
    rework_parent = (ROOT / "research" / "audit" / "agent_p1_p2").resolve()

    def ignore_research(directory, names):
        result = {name for name in names
                  if name.lower() in PRIVATE_NAMES
                  or name.endswith((".pyc", ".pyo"))}
        if Path(directory).resolve() == rework_parent:
            result.add("rework_1.2.1")
        return result

    shutil.copytree(ROOT / "research", ISO / "research",
                    ignore=ignore_research, dirs_exist_ok=True)


def tree_hashes(root: Path) -> dict[str, str]:
    out = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part.lower() in PRIVATE_NAMES for part in PurePosixPath(rel).parts):
            continue
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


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


def count_result(text: str, kind: str) -> tuple[int | None, int]:
    if kind == "unittest":
        match = re.search(r"Ran (\d+) tests?", text)
        skipped_match = re.search(r"skipped=(\d+)", text)
        return (int(match.group(1)) if match else None,
                int(skipped_match.group(1)) if skipped_match else 0)
    matches = re.findall(r"(?m)^\[PASS\]", text)
    return (len(matches) if matches else None, 0)


def artifact_hashes(dist: Path) -> dict:
    return {name: {"bytes": (dist / name).stat().st_size,
                   "sha256": hashlib.sha256((dist / name).read_bytes()).hexdigest()}
            for name in ARTIFACTS}


def run(argv, *, cwd: Path, env: dict, timeout: int = 900):
    started = time.monotonic()
    proc = subprocess.run([str(x) for x in argv], cwd=str(cwd), env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace",
                          timeout=timeout)
    return proc, round(time.monotonic() - started, 3)


def main() -> int:
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    FINAL.mkdir(parents=True, exist_ok=True)
    ISO_PARENT.mkdir(parents=True, exist_ok=True)
    env = clean_env()
    prefixes = [str(ROOT), str(Path.home()), str(Path(tempfile.gettempdir())),
                str(ISO_PARENT)]
    print("copying isolated source ...", flush=True)
    copy_source()
    source_tree = tree_hashes(ISO)
    unrelated = ISO_PARENT / "unrelated cwd"
    unrelated.mkdir(exist_ok=True)

    commands = {}
    build_proc, build_secs = run(
        [sys.executable, "-B", "-X", "utf8", "tools/build_agent_packages.py"],
        cwd=ISO, env=env)
    build_text = sanitize(build_proc.stdout, prefixes)
    (FINAL / "build_isolated.txt").write_text(
        "$ python -B -X utf8 tools/build_agent_packages.py\n"
        "cwd=<isolated fanqie-api>\n" + build_text + "\n[exit %d in %.3fs]\n"
        % (build_proc.returncode, build_secs), encoding="utf-8")
    check_proc, check_secs = run(
        [sys.executable, "-B", "-X", "utf8", "tools/build_agent_packages.py",
         "--check"], cwd=ISO, env=env)
    check_text = sanitize(check_proc.stdout, prefixes)
    (FINAL / "build_check_isolated.txt").write_text(
        "$ python -B -X utf8 tools/build_agent_packages.py --check\n"
        "cwd=<isolated fanqie-api>\n" + check_text
        + "\n[exit %d in %.3fs]\n" % (check_proc.returncode, check_secs),
        encoding="utf-8")
    isolated_hashes = artifact_hashes(ISO / "dist") if (ISO / "dist").exists() else {}
    root_hashes = artifact_hashes(ROOT / "dist")
    commands["build"] = {
        "command": "python -B -X utf8 tools/build_agent_packages.py",
        "cwd": "<isolated fanqie-api>",
        "exit_code": build_proc.returncode,
        "duration_seconds": build_secs,
    }
    commands["build_check"] = {
        "command": "python -B -X utf8 tools/build_agent_packages.py --check",
        "cwd": "<isolated fanqie-api>",
        "exit_code": check_proc.returncode,
        "duration_seconds": check_secs,
    }
    if build_proc.returncode != 0 or check_proc.returncode != 0:
        (FINAL / "suite_results.json").write_text(json.dumps({
            "schema": "fanqie-agent-rework-1.2.1-isolated-suites-v1",
            "error": "isolated build/check failed",
            "commands": commands,
            "artifact_hashes": {"isolated": isolated_hashes, "root": root_hashes},
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("isolated build/check failed; see final logs", flush=True)
        return 1

    results = []
    for key, script, kind in SUITES:
        suite_started = datetime.now().astimezone().isoformat(timespec="seconds")
        proc, secs = run(
            [sys.executable, "-B", "-X", "utf8", script], cwd=ISO, env=env,
            timeout=1200)
        text = sanitize(proc.stdout, prefixes)
        (FINAL / (key + ".txt")).write_text(
            "$ python -B -X utf8 %s\ncwd=<isolated fanqie-api>\n%s"
            "\n[exit %d in %.3fs]\n" % (script, text, proc.returncode, secs),
            encoding="utf-8")
        count, skipped = count_result(text, kind)
        row = {
            "suite": key,
            "script": script,
            "command": "python -B -X utf8 " + script,
            "cwd": "<isolated fanqie-api>",
            "started_at": suite_started,
            "duration_seconds": secs,
            "exit_code": proc.returncode,
            "test_count": count,
            "skipped_count": skipped,
            "status": "passed" if proc.returncode == 0 else "failed",
            "evidence": "final/" + key + ".txt",
        }
        results.append(row)
        print("%s: exit=%d count=%s skipped=%s duration=%.3fs" %
              (key, proc.returncode, count, skipped, secs), flush=True)

    total = sum(row["test_count"] or 0 for row in results)
    payload = {
        "schema": "fanqie-agent-rework-1.2.1-isolated-suites-v1",
        "started_at": started,
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "timezone": str(datetime.now().astimezone().tzinfo),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "isolated_source": "<rework_1.2.1>/isolated/fanqie-api",
        "isolated_source_file_count": len(source_tree),
        "isolated_source_tree_sha256": hashlib.sha256("".join(
            "%s\0%s\n" % (rel, source_tree[rel]) for rel in sorted(source_tree)
        ).encode("utf-8")).hexdigest(),
        "environment": {
            "fanqie_and_pythonpath_variables_removed": True,
            "remaining_fanqie_variable_count": 0,
            "pythonpath_present": False,
        },
        "commands": commands,
        "suites": results,
        "total_test_count": total,
        "skipped_count": sum(row["skipped_count"] for row in results),
        "all_passed": (all(row["exit_code"] == 0 for row in results)
                       and build_proc.returncode == 0
                       and check_proc.returncode == 0),
        "artifact_hashes": {"isolated": isolated_hashes, "root": root_hashes,
                            "byte_identical": isolated_hashes == root_hashes},
        "notes": [
            "All listed commands ran sequentially in a fresh isolated copy without rework_1.2.1 evidence, runtime data, caches or previous dist; read-only baseline/acceptance fixtures under research/ were copied because historical delivery tests read them.",
            "Logs replace local root/home/temp/isolated prefixes; dynamic live data is asserted by shape/relations, not fixed ranks.",
            "Skipped counts are parsed from unittest skipped=; zero means none reported.",
        ],
    }
    (FINAL / "suite_results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    print("TOTAL: %d tests, skipped=%d, all_passed=%s, build_hashes_match=%s" %
          (total, payload["skipped_count"], payload["all_passed"],
           isolated_hashes == root_hashes), flush=True)
    return 0 if payload["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
