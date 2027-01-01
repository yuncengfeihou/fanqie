#!/usr/bin/env python3
"""Find methods whose code references given string literals."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1]
sys.path.insert(0, str(RESEARCH))
from dex_inspect import iter_dex  # noqa: E402
from dex_code import code_strings  # noqa: E402

APK = sys.argv[1]
TARGETS = [x for x in sys.argv[2].split(",") if x]
for dex_name, dex in iter_dex(APK):
    for idx in range(dex.class_defs_size):
        cd = dex.class_data(idx)
        d = cd["descriptor"]
        for mc, mn, mr, mp, access, code_off in cd["methods"]:
            if not code_off:
                continue
            try:
                ss = code_strings(dex, code_off)
            except Exception:
                continue
            hit = [s for s in ss if any(t in s for t in TARGETS)]
            if hit:
                print(f"{d}.{mn}\t{hit}")
