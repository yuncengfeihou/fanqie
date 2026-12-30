#!/usr/bin/env python3
"""Audit final 1.2.1 evidence for private paths and obvious secret material.

Run from the project root:
    python -B -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/privacy_audit.py

Deterministic and offline. It records only file, category and redacted line
numbers; it never copies a matched secret value into the report.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "final" / "privacy_audit.json"
TARGET_DIRS = (
    "after", "before", "live", "final", "migration", "audit", "host",
    "dsh_fresh_session",
)
TARGET_FILES = (ROOT / "docs" / "AGENT_P1_P2_REWORK_1.2.1.md",)
SUFFIXES = {".txt", ".json", ".md", ".log", ".stdout", ".stderr"}


def variants(text: str) -> set[str]:
    return {text, text.replace("\\", "\\\\"), text.replace("\\", "/")}


def private_prefixes() -> list[str]:
    values = [str(ROOT), str(Path.home()), str(Path(tempfile.gettempdir()))]
    for key in ("USERPROFILE", "HOMEPATH", "TEMP", "TMP"):
        value = os.environ.get(key)
        if value:
            values.append(value)
    return sorted({item for value in values for item in variants(value) if item},
                  key=len, reverse=True)


SECRET_ASSIGNMENT = re.compile(
    r'''(?ix)
    (?P<key>cookie|authorization|device_id|iid|sessionid|search_id|passback|next_cursor)
    ["']?\s*[:=]\s*
    ["']?(?P<value>[^"'\s,}]{8,})'''
)
PRIVATE_KEY = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")
WINDOWS_ABSOLUTE = re.compile(r"(?i)(?<![A-Za-z0-9])[A-Z]:[\\/][^\"\s<>]+")
POSIX_HOME = re.compile(r"(?<![A-Za-z0-9])/(?:home|Users)/[^\"\s<>]+")


def allowed_synthetic(value: str) -> bool:
    lowered = value.lower()
    if value.startswith("<") or lowered in {"redacted", "unknown", "none", "null"}:
        return True
    if lowered.startswith(("sid-", "passback-", "cursor-", "rank-session",
                           "session-", "category-session")):
        return True
    if re.fullmatch(r"[0-9a-f]{64}", value):
        return True
    return False


def audit_text(text: str, prefixes: list[str]) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []
    lines = text.splitlines()
    for prefix in prefixes:
        for number, line in enumerate(lines, 1):
            if prefix in line:
                findings.append({"category": "private_path", "line": number})
                break
    for number, line in enumerate(lines, 1):
        if PRIVATE_KEY.search(line):
            findings.append({"category": "private_key", "line": number})
        if WINDOWS_ABSOLUTE.search(line) and not any(
                prefix in line for prefix in prefixes):
            findings.append({"category": "absolute_path", "line": number})
        if POSIX_HOME.search(line):
            findings.append({"category": "posix_home_path", "line": number})
        for match in SECRET_ASSIGNMENT.finditer(line):
            value = match.group("value")
            if not allowed_synthetic(value):
                findings.append({
                    "category": "secret_or_session_value",
                    "key": match.group("key").lower(),
                    "line": number,
                })
    return findings


def main() -> int:
    paths: set[Path] = set(TARGET_FILES)
    for dirname in TARGET_DIRS:
        base = HERE / dirname
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path.is_file() and path.suffix.lower() in SUFFIXES:
                # Large Codex/DSH profile caches under host/scratch are working
                # state, not evidence deliverables.  Their audit is recorded
                # separately (presence only), never copied into this report.
                if "scratch" in path.relative_to(HERE).parts:
                    continue
                paths.add(path)
    paths.discard(OUT.resolve())
    prefixes = private_prefixes()
    rows = []
    for path in sorted(paths):
        if not path.is_file():
            continue
        data = path.read_bytes()
        text = data.decode("utf-8", errors="replace")
        try:
            display_name = path.relative_to(HERE).as_posix()
        except ValueError:
            display_name = path.relative_to(ROOT).as_posix()
        rows.append({
            "file": display_name,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "findings": audit_text(text, prefixes),
        })
    payload = {
        "schema": "fanqie-agent-rework-1.2.1-privacy-audit-v1",
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "scope": list(TARGET_DIRS) + [path.relative_to(ROOT).as_posix() for path in TARGET_FILES],
        "file_count": len(rows),
        "finding_count": sum(len(row["findings"]) for row in rows),
        "all_clear": all(not row["findings"] for row in rows),
        "flagged_files": [row for row in rows if row["findings"]],
        "files": rows,
        "limitations": [
            "Detects private path prefixes, absolute paths, private-key markers and obvious secret/session assignments.",
            "Does not prove that every free-form novel/review body is absent; producers omit bodies by contract.",
            "Synthetic pagination fixtures and SHA-256 digests are explicitly allowed.",
            "host/scratch transient profile caches are excluded from content scanning; host evidence files are in scope.",
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print("privacy_audit: files=%d findings=%d all_clear=%s" %
          (len(rows), payload["finding_count"], payload["all_clear"]))
    if not payload["all_clear"]:
        for row in payload["flagged_files"][:12]:
            print(" ", row["file"], [f["category"] for f in row["findings"]])
    return 0 if payload["all_clear"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
