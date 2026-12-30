#!/usr/bin/env python3
"""Run JADX single-class with timeout and captured logs."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
JAVA = Path(r"C:\Program Files\Eclipse Adoptium\jdk-17.0.18.8-hotspot\bin\java.exe")
JAR = HERE / "tools" / "jadx" / "lib" / "jadx-1.5.7-all.jar"
DEFAULT_DEX = HERE / "audit" / "dex" / "classes18.dex"

dex = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DEX
cls = sys.argv[2] if len(sys.argv) > 2 else "com.dragon.read.rpc.model.BookAlbumAlgoType"
out = Path(sys.argv[3]) if len(sys.argv) > 3 else HERE / "audit" / "jadx_out.java"
cmd = [str(JAVA), "-Xmx2g", "-jar", str(JAR), "--no-res",
       "--single-class", cls, "--single-class-output", str(out), str(dex)]
print("RUN", " ".join(cmd), flush=True)
try:
    proc = subprocess.run(cmd, capture_output=True, timeout=90)
    print("RC", proc.returncode)
    print("STDOUT", proc.stdout.decode("utf-8", "replace")[-3000:])
    print("STDERR", proc.stderr.decode("utf-8", "replace")[-3000:])
    print("OUTPUT_EXISTS", out.exists(), out.stat().st_size if out.exists() else 0)
except subprocess.TimeoutExpired as exc:
    print("TIMEOUT, stdout tail:", (exc.stdout or b"").decode("utf-8", "replace")[-2000:])
    print("stderr tail:", (exc.stderr or b"").decode("utf-8", "replace")[-2000:])
