#!/usr/bin/env python
"""R04 rework 1.2.1 host prep: isolated extraction + install consistency checks.

Writes only under research/audit/agent_p1_p2/rework_1.2.1/host/ and reads the
official dist ZIP, the installed DSH bundle symlink and installed standard Skill.
No credentials are read, copied or printed.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

HOST = Path(__file__).resolve().parents[1]
PRODUCT = HOST.parents[4]          # .../fanqie-api
REWORK = HOST.parent              # .../rework_1.2.1
ZIP_PATH = PRODUCT / "dist" / "fanqie-agent.zip"
MANIFEST_PATH = PRODUCT / "dist" / "fanqie-agent.manifest.json"
EXTRACT_ROOT = HOST / "scratch" / "official_121"
INSTALLED_BUNDLE = Path.home() / ".dsh" / "profiles" / "desktop" / "node_modules" / "@local" / "fanqie-mcp"
INSTALLED_SKILL_DIR = Path.home() / ".dsh" / "skills" / "fanqie-novel"
OUT = HOST / "extract_verify.json"

MCP_CORE = [
    "fanqie_mcp.py", "fanqie_api.py", "official_api.py", "pua_tables.json",
    "bookshelf_store.py", "fanqie_paths.py", "agent_exports.py",
    "download_jobs.py", "detail_projection.py",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    import zipfile

    report: dict = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "zip": {}, "manifest": {}, "extracted": {}, "installed": {}, "verdict": {}}

    zip_sha = sha256(ZIP_PATH)
    zip_bytes = ZIP_PATH.stat().st_size
    report["zip"] = {"name": "dist/fanqie-agent.zip", "bytes": zip_bytes, "sha256": zip_sha, "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ZIP_PATH.stat().st_mtime))}

    if EXTRACT_ROOT.exists():
        shutil.rmtree(EXTRACT_ROOT)
    EXTRACT_ROOT.mkdir(parents=True)

    entries = []
    with zipfile.ZipFile(ZIP_PATH) as zf:
        bad = zf.testzip()
        for info in zf.infolist():
            if info.is_dir():
                continue
            entries.append({"name": info.filename, "bytes": info.file_size})
            # explicit relative target, no traversal
            rel = Path(info.filename)
            if rel.is_absolute() or ".." in rel.parts:
                raise SystemExit("unsafe zip entry: %r" % info.filename)
            target = EXTRACT_ROOT / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
    report["zip"]["crc_check"] = "ok" if bad is None else "bad:%s" % bad
    report["zip"]["entries"] = entries

    pkg = EXTRACT_ROOT / "fanqie-agent"
    manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
    dist_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    report["manifest"] = {
        "release_version": manifest.get("release_version"),
        "mcp_version": manifest.get("mcp_version"),
        "file_count": manifest.get("file_count"),
        "manifest_equals_dist": manifest == dist_manifest,
        "root": manifest.get("root"),
    }

    files = []
    ok_all = True
    for item in manifest["files"]:
        p = pkg / item["path"]
        actual = {"path": item["path"], "exists": p.is_file(), "expected_bytes": item["bytes"], "expected_sha256": item["sha256"]}
        if p.is_file():
            actual["bytes"] = p.stat().st_size
            actual["sha256"] = sha256(p)
            actual["match"] = actual["bytes"] == item["bytes"] and actual["sha256"] == item["sha256"]
        else:
            actual["match"] = False
        ok_all = ok_all and actual["match"]
        files.append(actual)
    # manifest.json inside zip is not listed in itself
    extra = [str(p.relative_to(pkg)).replace("\\", "/") for p in pkg.rglob("*") if p.is_file()]
    listed = {f["path"] for f in files} | {"manifest.json"}
    report["extracted"] = {"path": "scratch/official_121/fanqie-agent (isolated)", "files": files, "all_match": ok_all, "unlisted": sorted(set(extra) - listed), "missing": sorted(listed - set(extra))}

    # ---- installed DSH bundle (+ symlink chain) ----
    inst: dict = {"bundle": {}, "skill": {}}
    link = INSTALLED_BUNDLE
    chain = []
    cur = link
    for _ in range(6):
        if not cur.exists():
            chain.append({"exists": False})
            break
        tgt = None
        try:
            tgt = os.readlink(cur)
        except OSError:
            tgt = None
        suffix = None
        if tgt:
            raw_t = str(tgt).replace("\\", "/")
            if "/fanqie-api/" in raw_t:
                suffix = "<project>/" + raw_t.split("/fanqie-api/", 1)[1]
            elif "/dsh-bundle/fanqie-mcp" in raw_t:
                suffix = "<bundle>/dsh-bundle/fanqie-mcp"
            else:
                suffix = "<redacted-path>/" + raw_t.rsplit("/", 1)[-1]
        chain.append({"path_kind": "symlink" if cur.is_symlink() else "dir", "resolved_exists": cur.exists(), "target": suffix})
        if tgt is None:
            break
        cur = Path(tgt) if Path(tgt).is_absolute() else (cur.parent / tgt)
    inst["bundle"]["link_chain"] = chain

    bundle_files = []
    # installed bundle is flat (package root = MCP server dir), official zip keeps them in mcp/
    for name in MCP_CORE:
        ip = INSTALLED_BUNDLE / name
        ep = pkg / "mcp" / name
        row = {"name": name, "installed_exists": ip.is_file(), "zip_exists": ep.is_file()}
        if ip.is_file() and ep.is_file():
            row["installed_sha256"] = sha256(ip)
            row["zip_sha256"] = sha256(ep)
            row["same"] = row["installed_sha256"] == row["zip_sha256"]
            row["installed_bytes"] = ip.stat().st_size
        else:
            row["same"] = False
        bundle_files.append(row)
    pkg_json = json.loads((INSTALLED_BUNDLE / "package.json").read_text(encoding="utf-8"))
    inst["bundle"]["mcp_version"] = pkg_json.get("version")
    inst["bundle"]["mcp_core"] = bundle_files
    inst["bundle"]["mcp_core_all_same"] = all(r["same"] for r in bundle_files)
    inst["bundle"]["cordis_patch_sha256"] = sha256(INSTALLED_BUNDLE / "cordis.patch.yml") if (INSTALLED_BUNDLE / "cordis.patch.yml").is_file() else None
    inst["bundle"]["package_json_sha256"] = sha256(INSTALLED_BUNDLE / "package.json")
    inst["bundle"]["fanqie_mcp_version_header"] = None
    mcp_src = (INSTALLED_BUNDLE / "fanqie_mcp.py").read_text(encoding="utf-8") if (INSTALLED_BUNDLE / "fanqie_mcp.py").is_file() else ""
    for line in mcp_src.splitlines():
        if "SERVER_VERSION" in line and "=" in line:
            inst["bundle"]["fanqie_mcp_version_header"] = line.strip()
            break
    inst["bundle"]["cordis_patch_text"] = (INSTALLED_BUNDLE / "cordis.patch.yml").read_text(encoding="utf-8").strip() if (INSTALLED_BUNDLE / "cordis.patch.yml").is_file() else None

    # ---- installed standard skill ----
    skill_entries = []
    if INSTALLED_SKILL_DIR.is_dir():
        for p in sorted(INSTALLED_SKILL_DIR.rglob("*")):
            if p.is_file():
                skill_entries.append({"rel": str(p.relative_to(INSTALLED_SKILL_DIR)).replace("\\", "/"), "bytes": p.stat().st_size, "sha256": sha256(p)})
    zip_skill = pkg / "skills" / "fanqie-novel" / "SKILL.md"
    inst["skill"] = {
        "installed_files": skill_entries,
        "installed_file_count": len(skill_entries),
        "zip_skill_bytes": zip_skill.stat().st_size,
        "zip_skill_sha256": sha256(zip_skill),
        "installed_skill_same_as_zip": (len(skill_entries) == 1 and skill_entries[0]["rel"] == "SKILL.md" and skill_entries[0]["sha256"] == sha256(zip_skill)),
        "skill_frontmatter_disable_model_invocation_false": "disable-model-invocation: false" in (INSTALLED_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8") if (INSTALLED_SKILL_DIR / "SKILL.md").is_file() else False,
    }
    report["installed"] = inst

    report["verdict"] = {
        "zip_manifest_all_match": ok_all,
        "installed_bundle_matches_zip_mcp_core": inst["bundle"]["mcp_core_all_same"],
        "installed_mcp_version": inst["bundle"]["mcp_version"],
        "installed_skill_same_as_zip_and_single_file": inst["skill"]["installed_skill_same_as_zip"],
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "zip": report["zip"],
        "manifest": report["manifest"],
        "extracted_all_match": ok_all,
        "extracted_files": len(files),
        "installed_bundle": {k: v for k, v in inst["bundle"].items() if k not in {"mcp_core", "link_chain", "cordis_patch_text"}},
        "link_chain": [(c.get("path_kind"), c.get("target_suffix")) for c in chain],
        "skill": {k: v for k, v in inst["skill"].items() if k != "installed_files"},
        "verdict": report["verdict"],
    }, ensure_ascii=False, indent=2))
    return 0 if (ok_all and inst["bundle"]["mcp_core_all_same"] and inst["skill"]["installed_skill_same_as_zip"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
