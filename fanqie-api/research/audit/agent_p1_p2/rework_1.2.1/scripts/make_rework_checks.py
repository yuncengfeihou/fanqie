#!/usr/bin/env python3
"""Derive the 1.2.1 R03-style migration/reproducibility checker from the
1.2.0 script (kept unchanged as historical evidence)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / "research/audit/agent_p1_p2/migration/run_r03.py"
DST = ROOT / "research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py"

text = SRC.read_text(encoding="utf-8")
replacements = [
    ("ROOT = Path(__file__).resolve().parents[4]",
     "ROOT = Path(__file__).resolve().parents[5]"),
    ("EVIDENCE = Path(__file__).resolve().parent",
     'EVIDENCE = Path(__file__).resolve().parents[1] / "migration"'),
    ("research/audit/agent_p1_p2/migration/run_r03.py",
     "research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py"),
    ('NON_BUILD_INPUTS = {"docs/AGENT_P1_P2_DELIVERY_REPORT.md"}',
     'NON_BUILD_INPUTS = {"docs/AGENT_P1_P2_DELIVERY_REPORT.md", '
     '"docs/AGENT_P1_P2_REWORK_1.2.1.md"}'),
    ("1.2.0", "1.2.1"),
    ("0.5.0", "0.5.1"),
    ("r03", "rework121"),
]
for old, new in replacements:
    if old not in text:
        raise SystemExit("expected literal not found: %r" % old)
    text = text.replace(old, new)
if DST.exists():
    raise SystemExit("refuse to overwrite: %s" % DST)
DST.write_text(text, encoding="utf-8", newline="\n")
print("wrote", DST, len(text))
