"""Offline maintenance checks. Never rebuild dist, run a host or use live data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "research" / "audit"
CURRENT = AUDIT / "independent_1.3.0_R04"
PROBES = AUDIT / "independent_1.2.1_R02"
PYTHON = [sys.executable, "-B", "-X", "utf8"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cwd, args, env=None):
    proc = subprocess.run(PYTHON + list(map(str, args)), cwd=cwd, env=env,
                          capture_output=True, encoding="utf-8", timeout=90)
    if proc.returncode:
        raise ValueError((proc.stderr or proc.stdout)[-800:])
    return proc.stdout


def baseline():
    for path in ["docs/SPEC.md", "docs/MAINTENANCE.md", "docs/README.md",
                 "docs/FANQIE_AGENT_P1_P2_ACCEPTANCE_1.2.2_R03.md",
                 "docs/FANQIE_AGENT_1.3.0_R04_CANDIDATE.md"]:
        require((ROOT / path).is_file(), "Missing " + path)
    expected = json.loads((CURRENT / "candidate.json").read_text(encoding="utf-8"))["hashes"]
    actual = {f.name: digest(f) for f in (ROOT / "dist").iterdir() if f.is_file()}
    require(expected == actual and len(expected) == 5,
            "Candidate differs from the R03 receipt. Inspect before any build.")
    run(ROOT, ["tools/build_agent_packages.py", "--check"])
    print("OK 1.3.0 / MCP 0.6.0 | 5 artifacts match R04 candidate | read-only --check")
    for name in ("gift_export.py", "resume_optional.py"):
        previous = json.loads((CURRENT / "baseline.json").read_text(encoding="utf-8"))
        require(digest(PROBES / name) == previous["probes"][name], "Probe drift: " + name)
    installed = Path.home() / ".dsh" / "skills" / "fanqie-novel" / "SKILL.md"
    if installed.is_file():
        if digest(installed) != digest(ROOT / "skills/fanqie-novel/SKILL.md"):
            print("WARN installed fanqie-novel guide differs. R04 must check the active profile.")
    else:
        print("INFO no personal DSH guide at the default location. Host not tested.")


def quick():
    parent = Path(tempfile.gettempdir()).resolve()
    scratch = parent / ("fanqie-quick-" + uuid.uuid4().hex)
    scratch.mkdir()
    try:
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("FANQIE_") and k != "PYTHONPATH"}
        env.update(TEMP=str(scratch), TMP=str(scratch), PYTHONDONTWRITEBYTECODE="1")
        for key in ("JOB", "BOOKSHELF", "EXPORT", "DOWNLOAD"):
            env["FANQIE_" + key + "_DIR"] = str(scratch / key)
        with zipfile.ZipFile(ROOT / "dist/fanqie-agent.zip") as archive:
            for member in archive.namelist():
                require((scratch / member).resolve().is_relative_to(scratch),
                        "Unexpected archive path")
            archive.extractall(scratch)
        folder = scratch / "fanqie-agent"
        for name in ("gift_export", "resume_optional"):
            result = json.loads(run(folder, [PROBES / (name + ".py")], env))
            if name == "gift_export":
                require(len(result) == 5 and all(v["passed"] for v in result),
                        "Gift export regression")
            else:
                require(len(result) == 6 and all(v["replay_requests"] == 1 and
                        not v["null_args"] and not v["error"] for v in result.values()),
                        "Optional parameter replay regression")
            print("OK ZIP", name, len(result))
        src = scratch / "source"
        (src / "tests").mkdir(parents=True)
        for source in list(ROOT.glob("*.py")) + [ROOT / "pua_tables.json",
                ROOT / "tests/test_agent_p1.py"]:
            shutil.copyfile(source, src / source.relative_to(ROOT))
        adapter = AUDIT / "independent_1.2.0_R01" / "adapt.py"
        run(src, [adapter, "tests/test_agent_p1.py", "RankExportRegressionTests"], env)
        print("OK isolated source RankExportRegressionTests")
    finally:
        require(scratch.resolve().parent == parent and scratch.name.startswith("fanqie-quick-")
                and not scratch.is_symlink() and not getattr(scratch, "is_junction", lambda: False)(),
                "Unexpected temporary directory")
        shutil.rmtree(scratch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="also run offline R02 regressions")
    args = parser.parse_args()
    try:
        baseline()
        if args.quick:
            quick()
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))
    print("Offline checks only. This command does not sign off a release.")
