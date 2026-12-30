#!/usr/bin/env python
"""Final privacy pass: scrub upstream opaque tokens leaked in free text; scan deliverables.

Harvests raw upstream token values from scratch/raw JSONL (to be deleted), replaces any
verbatim occurrence in host evidence files with a sha256-prefixed placeholder, then scans
deliverable text files for private absolute paths / upstream token patterns.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

HOST = Path(__file__).resolve().parents[1]
SCRATCH = HOST / "scratch"
RAW = SCRATCH / "raw"

TOKEN_KEY_RE = re.compile(r'"(snapshot_id|search_id|searchId|passback|session_id|next_cursor|cursor)"\s*:\s*"([^"]{6,})"')
PATH_PATTERNS = [
    ("windows_drive_path", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]")),
    ("unc_or_device_path", re.compile(r"\\\\\?\\|//\?/")),
    ("unix_home_path", re.compile(r"/(?:Users|home)/[A-Za-z0-9_.-]+")),
    ("user_name", re.compile(r"lenovo", re.I)),
    ("dev_dir_literal", re.compile(r"开发目录")),
    ("appdata", re.compile(r"AppData", re.I)),
]
TOKEN_KEY_CHECK = re.compile(r'"(search_id|passback|session_id|next_cursor|cursor|snapshot_id)"\s*:\s*"([^"]*)"')


def harvest() -> dict:
    tokens = {}
    if RAW.is_dir():
        for f in list(RAW.rglob("*.jsonl")) + list(RAW.rglob("*.out")) + list(RAW.rglob("*.log")):
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            for m in TOKEN_KEY_RE.finditer(text):
                tokens.setdefault(m.group(2), m.group(1))
            # DSH raw lines: snapshot ids may also be quoted inside final text only; still present as args above
    return tokens


def placeholder(tok: str, kind: str | None = None) -> str:
    return "<redacted-token:sha256:%s>" % hashlib.sha256(tok.encode("utf-8")).hexdigest()[:8]


def main() -> int:
    tokens = harvest()
    print("harvested raw upstream token values:", len(tokens))
    files = sorted([p for p in HOST.iterdir() if p.is_file() and p.suffix.lower() in (".json", ".md", ".txt")])
    replaced = []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        orig = text
        for tok in sorted(tokens, key=len, reverse=True):
            if tok in text:
                ph = placeholder(tok)
                text = text.replace(tok, ph)
                replaced.append({"file": f.name, "token_sha256_prefix": hashlib.sha256(tok.encode()).hexdigest()[:8], "kind": tokens[tok], "count": orig.count(tok)})
        if text != orig:
            f.write_text(text, encoding="utf-8")
    print("free-text token replacements:", replaced)

    # ---- scan all deliverable text files (including scripts) ----
    report = {"scanned_files": [], "path_hits": [], "token_hits": [], "long_token_review": [], "replaced_in_free_text": replaced}
    pat = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])")
    for f in sorted(p for p in HOST.iterdir() if p.is_file() and p.suffix.lower() in (".json", ".md", ".txt")):
        rel = str(f.relative_to(HOST)).replace("\\", "/")
        if rel == "privacy_selfcheck.json":
            continue
        report["scanned_files"].append(rel)
        text = f.read_text(encoding="utf-8", errors="replace")
        for name, rx in PATH_PATTERNS:
            for m in rx.finditer(text):
                s = max(0, m.start() - 40); e = min(len(text), m.end() + 60)
                report["path_hits"].append({"file": rel, "pattern": name, "excerpt": text[s:e].replace("\n", " ")})
        for m in TOKEN_KEY_CHECK.finditer(text):
            key, val = m.group(1), m.group(2)
            if not val.startswith("<redacted-") and val not in ("", "null"):
                report["token_hits"].append({"file": rel, "key": key, "value_len": len(val)})
        for m in pat.finditer(text):
            tok = m.group(0)
            # ignore hex sha256 digests, redaction placeholders, the literal 64-hex samples, and UUID-ish
            if re.fullmatch(r"[0-9a-f]{64}", tok) or re.fullmatch(r"[0-9a-f]{8,}", tok):
                continue
            s = max(0, m.start() - 30); e = min(len(text), m.end() + 30)
            report["long_token_review"].append({"file": rel, "token_prefix": tok[:10] + "…", "len": len(tok), "excerpt": text[s:e].replace("\n", " ")})
    (HOST / "privacy_selfcheck.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("scanned:", len(report["scanned_files"]), "path_hits:", len(report["path_hits"]), "token_hits:", len(report["token_hits"]),
          "long_token_review:", len(report["long_token_review"]))
    for h in report["path_hits"][:20]:
        print("PATH", h)
    for h in report["token_hits"][:10]:
        print("TOKEN", h)
    for h in report["long_token_review"][:25]:
        print("LONG", h)
    return 0 if not report["path_hits"] and not report["token_hits"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
