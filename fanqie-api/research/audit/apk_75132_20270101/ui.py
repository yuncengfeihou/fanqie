#!/usr/bin/env python3
"""Tiny ADB UI helper for the capture session (read/tap by text)."""
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ADB = os.environ.get("ADB", "adb")
SERIAL = os.environ.get("FANQIE_SERIAL", "")
HERE = Path(__file__).resolve().parent


def adb(*args):
    prefix = [ADB] + (["-s", SERIAL] if SERIAL else [])
    return subprocess.run([*prefix, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)


def dump():
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    adb("pull", "/sdcard/ui.xml", str(HERE / "ui.xml"))
    root = ET.parse(HERE / "ui.xml").getroot()
    out = []
    for n in root.iter("node"):
        text = (n.get("text") or "").strip()
        desc = (n.get("content-desc") or "").strip()
        label = text or desc
        if not label:
            continue
        m = re.findall(r"\d+", n.get("bounds") or "")
        if len(m) != 4:
            continue
        x = (int(m[0]) + int(m[2])) // 2
        y = (int(m[1]) + int(m[3])) // 2
        out.append((label, x, y, n.get("class") or "", n.get("resource-id") or ""))
    return out


def tap(text):
    nodes = dump()
    for label, x, y, cls, rid in nodes:
        if text in label:
            adb("shell", "input", "tap", str(x), str(y))
            return (label, x, y)
    return None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "dump"
    if cmd == "dump":
        for label, x, y, cls, rid in dump():
            print(f"{x},{y}\t{label}\t{cls}\t{rid}")
    elif cmd == "tap":
        r = tap(sys.argv[2])
        print("TAP", r)
    elif cmd == "tapxy":
        adb("shell", "input", "tap", sys.argv[2], sys.argv[3])
        print("TAPXY", sys.argv[2], sys.argv[3])
    elif cmd == "key":
        adb("shell", "input", "keyevent", sys.argv[2])
    elif cmd == "swipe":
        adb("shell", "input", "swipe", *sys.argv[2:6])
    elif cmd == "shot":
        adb("shell", "screencap", "-p", "/sdcard/shot.png")
        adb("pull", "/sdcard/shot.png", str(HERE / sys.argv[2]))
        print("SHOT", HERE / sys.argv[2])
    else:
        print("usage: ui.py dump|tap <text>|tapxy x y|key <code>|swipe x1 y1 x2 y2|shot name")
