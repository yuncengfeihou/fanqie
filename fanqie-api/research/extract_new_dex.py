#!/usr/bin/env python3
"""Re-extract the 26 DEX files of the target 7.4.9.32 APK for static audit scripts.

Output: research/audit/dex_new/classes*.dex (temporary; remove after analysis).
The original APK is read only. Standard library only.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APK = ROOT.parent / "novelapp_43536163a_v1327_74932_74932_8f2b_1797335994.apk"
OUT = HERE / "audit" / "dex_new"


def main() -> int:
    if not APK.exists():
        raise SystemExit("APK not found: %s" % APK)
    OUT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(APK) as zf:
        names = sorted((n for n in zf.namelist() if re.fullmatch(r"classes\d*\.dex", n)),
                       key=lambda n: (len(n), n))
        for name in names:
            (OUT / name).write_bytes(zf.read(name))
    print("extracted", len(names), "DEX files to", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
