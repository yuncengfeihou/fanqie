#!/usr/bin/env python3
"""Audit final P1/P2 evidence for private paths and obvious secret material.

Run from the project root:
    python -X utf8 research/audit/agent_p1_p2/final/privacy_audit.py

The audit is deterministic and offline.  It never prints a matched secret; it
records only the file, finding category and a redacted line number.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent / "privacy_audit.json"
TARGET_DIRS = ("final", "migration", "browser", "host", "live_p1_p2", "dsh_fresh_session")
TARGET_FILES = (ROOT / "docs" / "AGENT_P1_P2_DELIVERY_REPORT.md",)
SUFFIXES = {".txt", ".json", ".md", ".log"}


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
    if lowered.startswith(("sid-", "passback-", "cursor-", "rank-session", "session-")):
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
            # Absolute paths are forbidden in delivered evidence even when the
            # current user's prefix is not part of the path.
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
        base = ROOT / "research" / "audit" / "agent_p1_p2" / dirname
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if path.is_file() and path.suffix.lower() in SUFFIXES:
                paths.add(path)
    paths.discard(OUT)
    prefixes = private_prefixes()
    rows = []
    for path in sorted(paths):
        if not path.is_file():
            continue
        data = path.read_bytes()
        text = data.decode("utf-8", errors="replace")
        rows.append({
            "file": path.relative_to(ROOT).as_posix(),
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "findings": audit_text(text, prefixes),
        })
    payload = {
        "schema": "fanqie-agent-p1-p2-privacy-audit-v1",
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "scope": [str(Path("research/audit/agent_p1_p2") / name)
                  for name in TARGET_DIRS]
                 + [path.relative_to(ROOT).as_posix() for path in TARGET_FILES],
        "file_count": len(rows),
        "finding_count": sum(len(row["findings"]) for row in rows),
        "all_clear": all(not row["findings"] for row in rows),
        "files": rows,
        "limitations": [
            "The audit detects private path prefixes, absolute paths, private-key markers and obvious secret/session assignments.",
            "It does not prove that every free-form novel/review body is absent; evidence producers must continue to omit bodies by contract.",
            "Synthetic pagination fixtures and SHA-256 digests are explicitly allowed.",
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print("privacy_audit: files=%d findings=%d all_clear=%s" %
          (len(rows), payload["finding_count"], payload["all_clear"]))
    return 0 if payload["all_clear"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
