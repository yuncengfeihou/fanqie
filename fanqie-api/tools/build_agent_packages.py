#!/usr/bin/env python3
"""Reproducible builder and read-only checker for the Agent delivery packages.

Usage (from anywhere; paths are based on this file):
  python -X utf8 tools/build_agent_packages.py
  python -X utf8 tools/build_agent_packages.py --check
  python -X utf8 tools/build_agent_packages.py --check --dist-dir <directory>
  python -X utf8 tools/build_agent_packages.py --sync-bundles

The builder has one authoritative source for runtime code: the project root
Python modules and data files.  It syncs those files into the compatibility
Skill's ``scripts/`` directory and the DSH bundle, assembles two ZIPs in a
fresh temporary directory, and atomically publishes only the named delivery
artifacts.  It never deletes or moves caches, bookshelves, downloads, or any
other user data.  The checker opens the *final* ZIPs and verifies whitelist,
manifest, hashes, versions, forbidden members, and source consistency without
writing anything.

Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIST = ROOT / "dist"

RELEASE_VERSION = "1.2.2"
RELEASE_DATE = "2026-12-25"
STANDARD_ROOT = "fanqie-agent"
COMPAT_SKILL_DIR = "fanqie-novel-api"
STANDARD_ZIP = "fanqie-agent.zip"
COMPAT_ZIP = "fanqie-cli-skill.zip"
STANDARD_MANIFEST = "fanqie-agent.manifest.json"
COMPAT_MANIFEST = "fanqie-cli-skill.manifest.json"
CHECKSUMS = "SHA256SUMS.txt"
ANTIGRAVITY_PLUGIN_NAME = "fanqie-novel"
ANTIGRAVITY_MCP_ARGS = [
    "-B", "-X", "utf8", "${PLUGIN_ROOT}/fanqie_mcp.py",
]
ANTIGRAVITY_ENV_REQUIRED = {
    "PYTHONUNBUFFERED": "1",
    "PYTHONUTF8": "1",
    "FANQIE_BOOKSHELF_DIR": "${PLUGIN_DATA}/bookshelf",
    "FANQIE_DOWNLOAD_DIR": "${PLUGIN_DATA}/downloads",
    "FANQIE_EXPORT_DIR": "${PLUGIN_DATA}/exports",
    "FANQIE_JOB_DIR": "${PLUGIN_DATA}/jobs",
    "FANQIE_DEVICE_CACHE": "${PLUGIN_DATA}/cache/device.json",
}

# Fixed timestamps/order/modes make both ZIP files byte-reproducible.
ZIP_TIMESTAMP = (2026, 12, 25, 0, 0, 0)
ZIP_FILE_MODE = (0o100644 & 0xFFFF) << 16

MCP_CORE = (
    "fanqie_mcp.py",
    "fanqie_api.py",
    "official_api.py",
    "bookshelf_store.py",
    "fanqie_paths.py",
    "agent_exports.py",
    "download_jobs.py",
    "detail_projection.py",
    "pua_tables.json",
)
CLI_CORE = (
    "fanqie_cli.py",
    "fanqie_api.py",
    "official_api.py",
    "bookshelf_store.py",
    "fanqie_paths.py",
    "pua_tables.json",
)

FORBIDDEN_PARTS = {
    ".cache", "__pycache__", ".git", "bookshelf", "downloads", "snapshots",
    "backups", ".env", "node_modules", ".venv", "venv", "research", "jobs", "exports",
}
FORBIDDEN_SUFFIXES = {".pyc", ".pyo", ".log", ".png", ".jpg", ".jpeg", ".webp",
                      ".apk", ".sqlite", ".db"}
FORBIDDEN_NAMES = {"device.json", "shelf.json", ".env", "Thumbs.db",
                   "desktop.ini", "manifest.lock"}


class CheckFailure(Exception):
    """Raised when project inputs cannot be built/checked safely."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_mcp_version(root: Path) -> str:
    text = (root / "fanqie_mcp.py").read_text(encoding="utf-8")
    match = re.search(r'^SERVER_VERSION = "([^"]+)"', text, re.MULTILINE)
    if not match:
        raise CheckFailure("fanqie_mcp.py 中找不到 SERVER_VERSION")
    return match.group(1)


def _must_under(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError:
        raise CheckFailure("拒绝越界目标：%s 不在 %s 内" % (path, root))
    return resolved


def _atomic_write(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp",
                                    dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _write_if_changed(path: Path, data: bytes) -> None:
    path = Path(path)
    if path.is_file():
        try:
            if path.read_bytes() == data:
                return
        except OSError:
            pass
    _atomic_write(path, data)


def _safe_member(name: str) -> bool:
    if not name or name.startswith(("/", "\\")) or "\\" in name:
        return False
    if ":" in name:
        return False
    parts = PurePosixPath(name).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        return False
    return str(PurePosixPath(name)) == name


def _forbidden_reason(name: str, standard: bool) -> str:
    parts = PurePosixPath(name).parts
    lower_parts = [part.lower() for part in parts]
    for part in lower_parts:
        if part in FORBIDDEN_PARTS:
            return "禁止项：运行数据/私有目录 %s" % part
        if part in FORBIDDEN_NAMES or part.endswith(".pyc") or part.endswith(".pyo"):
            return "禁止项：%s" % part
    suffix = PurePosixPath(name).suffix.lower()
    if suffix in FORBIDDEN_SUFFIXES:
        return "禁止项：扩展名 %s" % suffix
    if standard:
        if parts and parts[-1] in ("fanqie_cli.py", "fanqie.py"):
            return "禁止项：标准版不得包含 CLI/包装脚本 %s" % parts[-1]
        if "scripts" in lower_parts or "web" in lower_parts:
            return "禁止项：标准版不得包含 scripts/ 或 web/"
    return ""


def _standard_spec(root: Path):
    """Return {path relative to fanqie-agent/: source Path} (no manifest)."""
    spec = {
        "README.md": root / "packaging" / "standard" / "README.md",
        ".mcp.json": root / "packaging" / "standard" / ".mcp.json",
        "skills/fanqie-novel/SKILL.md": root / "skills" / "fanqie-novel" / "SKILL.md",
        "THIRD_PARTY_NOTICES.md": root / "THIRD_PARTY_NOTICES.md",
        "licenses/GPL-3.0.txt": root / "licenses" / "GPL-3.0.txt",
    }
    for name in MCP_CORE:
        spec["mcp/" + name] = root / name
    return spec


def _compat_spec(root: Path):
    """Return {path relative to archive root: source Path} (no manifest)."""
    spec = {
        "README.md": root / "packaging" / "compat" / "README.md",
        COMPAT_SKILL_DIR + "/SKILL.md": root / "skills" / "fanqie-novel-api" / "SKILL.md",
        COMPAT_SKILL_DIR + "/THIRD_PARTY_NOTICES.md": root / "THIRD_PARTY_NOTICES.md",
        COMPAT_SKILL_DIR + "/scripts/fanqie.py": root / "skills" / "fanqie-novel-api" / "scripts" / "fanqie.py",
        "THIRD_PARTY_NOTICES.md": root / "THIRD_PARTY_NOTICES.md",
        "licenses/GPL-3.0.txt": root / "licenses" / "GPL-3.0.txt",
    }
    for name in CLI_CORE:
        spec[COMPAT_SKILL_DIR + "/scripts/" + name] = root / name
    return spec


def _read_spec(spec):
    files = {}
    missing = []
    for name in sorted(spec):
        path = Path(spec[name])
        if not path.is_file():
            missing.append("%s <- %s" % (name, path))
            continue
        files[name] = path.read_bytes()
    if missing:
        raise CheckFailure("权威源文件缺失：" + "; ".join(missing))
    return files


def _manifest_bytes(artifact_type, root_label, files, mcp_version=None):
    entries = []
    for name in sorted(files):
        entries.append({"path": name, "bytes": len(files[name]),
                        "sha256": _sha256(files[name])})
    manifest = {
        "manifest_version": 1,
        "artifact_type": artifact_type,
        "release_version": RELEASE_VERSION,
        "release_date": RELEASE_DATE,
        "files": entries,
    }
    if mcp_version is not None:
        manifest["mcp_version"] = mcp_version
    manifest["root"] = root_label
    manifest["file_count"] = len(entries)
    return (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _write_zip(path: Path, members: dict[str, bytes]) -> None:
    """Write a deterministically ordered/dated ZIP to a temp then replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp",
                                    dir=str(path.parent))
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp_name, "w", compression=zipfile.ZIP_DEFLATED,
                             compresslevel=9, allowZip64=False) as zf:
            for name in sorted(members):
                if not _safe_member(name):
                    raise CheckFailure("拒绝不安全的归档成员：%r" % name)
                info = zipfile.ZipInfo(filename=name, date_time=ZIP_TIMESTAMP)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = ZIP_FILE_MODE
                zf.writestr(info, members[name], compress_type=zipfile.ZIP_DEFLATED,
                            compresslevel=9)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def _sync_copy(src: Path, dst: Path, root: Path) -> None:
    _must_under(dst, root)
    data = src.read_bytes()
    _write_if_changed(dst, data)


def _sync_sources(root: Path, mcp_version: str) -> None:
    """Sync generated code copies into compatibility Skill and DSH bundle."""
    # Compatibility Skill scripts + notices.  SKILL.md is an editable guide.
    scripts = root / "skills" / "fanqie-novel-api" / "scripts"
    for name in CLI_CORE:
        _sync_copy(root / name, scripts / name, root)
    _sync_copy(root / "THIRD_PARTY_NOTICES.md",
               root / "skills" / "fanqie-novel-api" / "THIRD_PARTY_NOTICES.md", root)

    # DSH bundle runtime copies, license, notices, and package metadata.
    bundle = root / "dsh-bundle" / "fanqie-mcp"
    for name in MCP_CORE:
        _sync_copy(root / name, bundle / name, root)
    _sync_copy(root / "THIRD_PARTY_NOTICES.md", bundle / "THIRD_PARTY_NOTICES.md", root)
    _sync_copy(root / "licenses" / "GPL-3.0.txt",
               bundle / "licenses" / "GPL-3.0.txt", root)

    pkg_path = bundle / "package.json"
    try:
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CheckFailure("无法读取 DSH bundle package.json：%s" % exc)
    if not isinstance(pkg, dict):
        raise CheckFailure("DSH bundle package.json 不是对象")
    pkg["version"] = mcp_version
    files = pkg.get("files")
    if not isinstance(files, list):
        files = []
        pkg["files"] = files
    for required in list(MCP_CORE) + ["THIRD_PARTY_NOTICES.md", "licenses/GPL-3.0.txt",
                                      "cordis.patch.yml", "docs", "locale/*.json", "icon.svg"]:
        if required not in files:
            files.append(required)
    new_pkg = (json.dumps(pkg, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _write_if_changed(pkg_path, new_pkg)

    # Antigravity plugin bundle runtime copies, skill, license, logo, and version.
    ag_bundle = root / "antigravity-plugin" / "fanqie-novel"
    for name in MCP_CORE:
        _sync_copy(root / name, ag_bundle / name, root)
    _sync_copy(root / "THIRD_PARTY_NOTICES.md",
               ag_bundle / "THIRD_PARTY_NOTICES.md", root)
    _sync_copy(root / "licenses" / "GPL-3.0.txt",
               ag_bundle / "licenses" / "GPL-3.0.txt", root)
    _sync_copy(root / "skills" / "fanqie-novel" / "SKILL.md",
               ag_bundle / "skills" / "fanqie-novel" / "SKILL.md", root)
    _sync_copy(root / "dsh-bundle" / "fanqie-mcp" / "icon.svg",
               ag_bundle / "assets" / "logo.svg", root)
    plugin_path = ag_bundle / "plugin.json"
    try:
        plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CheckFailure("无法读取 Antigravity plugin.json：%s" % exc)
    if not isinstance(plugin, dict):
        raise CheckFailure("Antigravity plugin.json 不是对象")
    plugin["version"] = RELEASE_VERSION
    new_plugin = (json.dumps(plugin, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _write_if_changed(plugin_path, new_plugin)


def _sum_entries(manifest: dict) -> list:
    return manifest.get("files") if isinstance(manifest, dict) else None


def _load_zip(path: Path):
    """Read all files and return (members, info_names, errors)."""
    errors = []
    members = {}
    names = []
    if not path.is_file():
        return members, names, ["缺少归档：%s" % path.name]
    try:
        zf = zipfile.ZipFile(path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        return members, names, ["%s 不是可读 ZIP：%s" % (path.name, exc)]
    with zf:
        infos = zf.infolist()
        seen = set()
        for info in infos:
            name = info.filename
            names.append(name)
            if name in seen:
                errors.append("%s：重复归档成员 %s" % (path.name, name))
                continue
            seen.add(name)
            if not _safe_member(name):
                errors.append("%s：不安全路径 %r" % (path.name, name))
                continue
            mode = (info.external_attr >> 16) & 0o170000
            if stat.S_ISLNK(mode):
                errors.append("%s：不允许符号链接 %s" % (path.name, name))
                continue
            if info.is_dir():
                continue
            try:
                members[name] = zf.read(info)
            except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
                errors.append("%s：无法读取成员 %s：%s" % (path.name, name, exc))
    return members, names, errors


def _check_archive(path: Path, *, artifact_type: str, expected_spec: dict,
                   top_prefix: str, manifest_rel: str, manifest_root: str,
                   mcp_version: str | None, standard: bool,
                   source_root: Path) -> list[str]:
    """Check one final ZIP. Return list of human-readable errors."""
    errors = []
    members, names, read_errors = _load_zip(path)
    errors.extend(read_errors)
    if read_errors and not members:
        return errors

    prefix = (top_prefix.rstrip("/") + "/") if top_prefix else ""
    # Basic path whitelist / forbidden checks on the raw archive names.
    for name in names:
        if prefix and not name.startswith(prefix):
            errors.append("%s：顶层/越界成员 %s" % (path.name, name))
            continue
        if prefix and name == prefix:
            continue
        rel = name[len(prefix):] if prefix else name
        reason = _forbidden_reason(rel, standard)
        if reason:
            errors.append("%s：%s" % (path.name, name))

    manifest_name = prefix + manifest_rel
    manifest_bytes = members.get(manifest_name)
    if manifest_bytes is None:
        errors.append("%s：缺少清单 %s" % (path.name, manifest_name))
        return errors
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        errors.append("%s：清单不是有效 JSON：%s" % (path.name, exc))
        return errors

    if not isinstance(manifest, dict):
        errors.append("%s：清单必须是对象" % path.name)
        return errors
    if manifest.get("manifest_version") != 1:
        errors.append("%s：manifest_version 必须为 1" % path.name)
    if manifest.get("artifact_type") != artifact_type:
        errors.append("%s：artifact_type 期望 %s 实际 %r" %
                      (path.name, artifact_type, manifest.get("artifact_type")))
    if manifest.get("release_version") != RELEASE_VERSION:
        errors.append("%s：release_version 期望 %s 实际 %r" %
                      (path.name, RELEASE_VERSION, manifest.get("release_version")))
    if manifest.get("root") != manifest_root:
        errors.append("%s：manifest root 期望 %r 实际 %r" %
                      (path.name, manifest_root, manifest.get("root")))
    if mcp_version is not None and manifest.get("mcp_version") != mcp_version:
        errors.append("%s：manifest mcp_version 期望 %s 实际 %r" %
                      (path.name, mcp_version, manifest.get("mcp_version")))

    entries = manifest.get("files")
    if not isinstance(entries, list):
        errors.append("%s：清单 files 必须是数组" % path.name)
        entries = []
    listed = {}
    listed_order = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append("%s：清单 files[%d] 不是对象" % (path.name, idx))
            continue
        name = entry.get("path")
        if not isinstance(name, str) or not name:
            errors.append("%s：清单 files[%d] 缺少 path" % (path.name, idx))
            continue
        if name in listed:
            errors.append("%s：清单重复条目 %s" % (path.name, name))
            continue
        listed[name] = entry
        listed_order.append(name)
        if name == manifest_rel:
            errors.append("%s：清单不得包含自身 %s" % (path.name, name))
        if name.startswith("/") or ".." in PurePosixPath(name).parts:
            errors.append("%s：清单路径越界 %s" % (path.name, name))
        for field in ("bytes", "sha256"):
            if field not in entry:
                errors.append("%s：清单条目 %s 缺少 %s" % (path.name, name, field))
    if listed_order != sorted(listed_order):
        errors.append("%s：清单 files 未按相对路径排序" % path.name)

    # Actual non-manifest relative paths.
    actual = {}
    for full_name, data in members.items():
        if full_name == manifest_name:
            continue
        if prefix:
            if not full_name.startswith(prefix):
                continue
            rel = full_name[len(prefix):]
        else:
            rel = full_name
        if _forbidden_reason(rel, standard):
            continue  # already reported above
        actual[rel] = data

    # Whitelist and source consistency against freshly read authoritative sources.
    for rel in sorted(actual):
        if rel not in expected_spec:
            errors.append("%s：白名单外文件 %s" % (path.name, prefix + rel))
            continue
        data = actual[rel]
        try:
            source_data = Path(expected_spec[rel]).read_bytes()
        except OSError as exc:
            errors.append("%s：权威源缺失 %s：%s" % (path.name, expected_spec[rel], exc))
            continue
        if _sha256(data) != _sha256(source_data):
            errors.append("%s：内容与权威源不一致 %s（请重新构建）" %
                          (path.name, prefix + rel))
        entry = listed.get(rel)
        if entry is None:
            errors.append("%s：清单未列出文件 %s" % (path.name, prefix + rel))
        else:
            if entry.get("bytes") != len(data):
                errors.append("%s：清单字节数不符 %s" % (path.name, prefix + rel))
            if entry.get("sha256") != _sha256(data):
                errors.append("%s：清单 SHA-256 不符 %s" % (path.name, prefix + rel))
    for rel in sorted(expected_spec):
        full = prefix + rel
        if rel not in actual:
            errors.append("%s：缺少必需文件 %s" % (path.name, full))
        if rel not in listed:
            errors.append("%s：清单缺少条目 %s" % (path.name, full))
    for rel in sorted(listed):
        if rel not in actual and rel != manifest_rel:
            errors.append("%s：清单列出但归档缺失 %s" % (path.name, prefix + rel))

    if len(listed) != manifest.get("file_count"):
        errors.append("%s：清单 file_count 与实际条目数不符" % path.name)
    if manifest.get("release_date") != RELEASE_DATE:
        errors.append("%s：清单 release_date 与构建常量不一致" % path.name)

    # Version and config checks from real archive bytes (not from the manifest).
    if standard:
        marker = prefix + "mcp/fanqie_mcp.py"
        data = members.get(marker)
        if data is not None:
            match = re.search(rb'^SERVER_VERSION = "([^"]+)"', data, re.MULTILINE)
            found = match.group(1).decode("ascii") if match else None
            if mcp_version is not None and found != mcp_version:
                errors.append("%s：mcp/fanqie_mcp.py SERVER_VERSION=%r，清单 mcp_version=%r" %
                              (path.name, found, mcp_version))
        cfg_name = prefix + ".mcp.json"
        try:
            cfg = json.loads(members[cfg_name].decode("utf-8"))
            servers = cfg.get("mcpServers")
            if not isinstance(servers, dict) or set(servers) != {"fanqie"}:
                errors.append("%s：.mcp.json 只能声明 fanqie 一个服务" % path.name)
            else:
                srv = servers["fanqie"]
                if srv.get("type") != "stdio" or srv.get("command") != "python":
                    errors.append("%s：.mcp.json fanqie 必须为 python stdio" % path.name)
                allowed_args = ["-X", "utf8", "mcp/fanqie_mcp.py"]
                if srv.get("args") != allowed_args:
                    errors.append("%s：.mcp.json args 必须为 %r" % (path.name, allowed_args))
        except (KeyError, UnicodeDecodeError, ValueError) as exc:
            errors.append("%s：.mcp.json 缺失或无效：%s" % (path.name, exc))
    return errors


def _check_separate_manifest(dist_dir: Path, zip_path: Path, manifest_file: str,
                             errors: list[str]) -> None:
    path = dist_dir / manifest_file
    if not path.is_file():
        errors.append("dist：缺少独立清单 %s" % manifest_file)
        return
    zpath = zip_path
    try:
        with zipfile.ZipFile(zpath) as zf:
            if zpath.name == STANDARD_ZIP:
                embedded = zf.read(STANDARD_ROOT + "/manifest.json")
            else:
                embedded = zf.read("manifest.json")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        errors.append("dist：无法读取 %s 内嵌清单：%s" % (zip_path.name, exc))
        return
    if path.read_bytes() != embedded:
        errors.append("dist：%s 与 ZIP 内嵌清单不一致" % manifest_file)


def _check_checksums(dist_dir: Path, errors: list[str]) -> None:
    path = dist_dir / CHECKSUMS
    if not path.is_file():
        errors.append("dist：缺少 %s" % CHECKSUMS)
        return
    lines = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        parts = raw.split(None, 1)
        if len(parts) != 2:
            errors.append("dist：%s 行格式无效" % CHECKSUMS)
            continue
        lines[parts[1].strip().lstrip("*")] = parts[0].strip().lower()
    for name in (STANDARD_ZIP, COMPAT_ZIP, STANDARD_MANIFEST, COMPAT_MANIFEST):
        target = dist_dir / name
        if not target.is_file():
            errors.append("dist：校验值引用的文件缺失 %s" % name)
            continue
        if lines.get(name) != _sha256(target.read_bytes()):
            errors.append("dist：%s 校验值与 %s 不一致" % (name, CHECKSUMS))


def _check_dsh_and_sources(root: Path, mcp_version: str) -> list[str]:
    errors = []
    # Compatibility skill scripts/notices must be copies of root sources.
    for name in CLI_CORE:
        target = root / "skills" / "fanqie-novel-api" / "scripts" / name
        if not target.is_file():
            errors.append("skills/fanqie-novel-api/scripts/%s：缺失" % name)
        elif target.read_bytes() != (root / name).read_bytes():
            errors.append("skills/fanqie-novel-api/scripts/%s：与根权威源不一致" % name)
    notices_copy = root / "skills" / "fanqie-novel-api" / "THIRD_PARTY_NOTICES.md"
    if not notices_copy.is_file() or notices_copy.read_bytes() != (root / "THIRD_PARTY_NOTICES.md").read_bytes():
        errors.append("skills/fanqie-novel-api/THIRD_PARTY_NOTICES.md：与根权威源不一致")

    # Standard skill directory contains exactly one file.
    skill_dir = root / "skills" / "fanqie-novel"
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        errors.append("skills/fanqie-novel/SKILL.md：缺失")
    else:
        files_in_dir = [p for p in skill_dir.rglob("*") if p.is_file()]
        if len(files_in_dir) != 1:
            errors.append("skills/fanqie-novel/：标准 Skill 目录必须只有 SKILL.md，实际 %d 个文件" % len(files_in_dir))

    # DSH bundle generated copies and metadata.
    bundle = root / "dsh-bundle" / "fanqie-mcp"
    for name in MCP_CORE:
        target = bundle / name
        if not target.is_file():
            errors.append("dsh-bundle/fanqie-mcp/%s：缺失" % name)
        elif target.read_bytes() != (root / name).read_bytes():
            errors.append("dsh-bundle/fanqie-mcp/%s：与根权威源不一致" % name)
    for name in ("THIRD_PARTY_NOTICES.md", "licenses/GPL-3.0.txt"):
        target = bundle / name
        if not target.is_file() or target.read_bytes() != (root / name).read_bytes():
            errors.append("dsh-bundle/fanqie-mcp/%s：与根权威源不一致" % name)
    pkg_path = bundle / "package.json"
    try:
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append("dsh-bundle/fanqie-mcp/package.json：无法解析：%s" % exc)
        pkg = {}
    if pkg.get("version") != mcp_version:
        errors.append("dsh-bundle/fanqie-mcp/package.json：version=%r 应为 %s" %
                      (pkg.get("version"), mcp_version))
    if pkg.get("name") != "@local/fanqie-mcp":
        errors.append("dsh-bundle/fanqie-mcp/package.json：name 必须是 @local/fanqie-mcp")
    files_field = pkg.get("files")
    if not isinstance(files_field, list):
        errors.append("dsh-bundle/fanqie-mcp/package.json：files 必须是数组")
        files_field = []
    for required in list(MCP_CORE) + ["THIRD_PARTY_NOTICES.md", "licenses/GPL-3.0.txt",
                                      "cordis.patch.yml", "docs", "locale/*.json", "icon.svg"]:
        if required not in files_field:
            errors.append("dsh-bundle/fanqie-mcp/package.json：files 缺少 %s" % required)
    for entry in files_field:
        reason = _forbidden_reason(str(entry), standard=False)
        if reason:
            errors.append("dsh-bundle/fanqie-mcp/package.json：files 不得包含运行数据 %s（%s）" %
                          (entry, reason))
    for path in bundle.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(bundle).as_posix()
        reason = _forbidden_reason(relative, standard=False)
        if reason:
            errors.append("dsh-bundle/fanqie-mcp：实际目录含运行数据 %s（%s）" %
                          (relative, reason))
    try:
        cordis = (bundle / "cordis.patch.yml").read_text(encoding="utf-8")
    except OSError as exc:
        errors.append("dsh-bundle/fanqie-mcp/cordis.patch.yml：无法读取：%s" % exc)
        cordis = ""
    for needle in (
        "id: mcp-server-fanqie",
        "@deepseek-ai/dsh-mcp-manager/server",
        "serverName: fanqie",
        "transport: stdio",
        "command: python",
        "'fanqie_mcp.py'",
        "'node_modules/@local/fanqie-mcp'",
        "startupTimeoutMs: 30000",
        "toolCallTimeoutMs: 600000",
    ):
        if needle not in cordis:
            errors.append("dsh-bundle/fanqie-mcp/cordis.patch.yml：缺少 %r" % needle)
    detail_path = bundle / "docs" / "DETAIL.md"
    if not detail_path.is_file():
        errors.append("dsh-bundle/fanqie-mcp/docs/DETAIL.md：缺失")
    else:
        detail = detail_path.read_text(encoding="utf-8")
        if mcp_version not in detail:
            errors.append("dsh-bundle/fanqie-mcp/docs/DETAIL.md：未注明版本 %s" % mcp_version)
    return errors


def _check_antigravity_plugin(root: Path) -> list[str]:
    errors = []
    bundle = root / "antigravity-plugin" / "fanqie-novel"
    if not bundle.is_dir():
        return ["antigravity-plugin/fanqie-novel/：目录缺失"]
    for name in MCP_CORE:
        target = bundle / name
        if not target.is_file():
            errors.append("antigravity-plugin/fanqie-novel/%s：缺失" % name)
        elif target.read_bytes() != (root / name).read_bytes():
            errors.append("antigravity-plugin/fanqie-novel/%s：与根权威源不一致" % name)
    for name, source in (
        ("THIRD_PARTY_NOTICES.md", root / "THIRD_PARTY_NOTICES.md"),
        ("licenses/GPL-3.0.txt", root / "licenses" / "GPL-3.0.txt"),
        ("skills/fanqie-novel/SKILL.md", root / "skills" / "fanqie-novel" / "SKILL.md"),
        ("assets/logo.svg", root / "dsh-bundle" / "fanqie-mcp" / "icon.svg"),
    ):
        target = bundle / name
        if not target.is_file():
            errors.append("antigravity-plugin/fanqie-novel/%s：缺失" % name)
        elif target.read_bytes() != source.read_bytes():
            errors.append("antigravity-plugin/fanqie-novel/%s：与权威源不一致" % name)

    skill_file = bundle / "skills" / "fanqie-novel" / "SKILL.md"
    if skill_file.is_file():
        skill_text = skill_file.read_text(encoding="utf-8")
        if "name: fanqie-novel" not in skill_text:
            errors.append("antigravity-plugin/fanqie-novel/skills/fanqie-novel/SKILL.md：缺少 name: fanqie-novel")
        if "disable-model-invocation: false" not in skill_text:
            errors.append("antigravity-plugin/fanqie-novel/skills/fanqie-novel/SKILL.md：disable-model-invocation 必须为 false")

    plugin_path = bundle / "plugin.json"
    try:
        plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append("antigravity-plugin/fanqie-novel/plugin.json：无法解析：%s" % exc)
        plugin = {}
    if not isinstance(plugin, dict):
        errors.append("antigravity-plugin/fanqie-novel/plugin.json：必须是对象")
        plugin = {}
    if plugin.get("name") != ANTIGRAVITY_PLUGIN_NAME:
        errors.append("antigravity-plugin/fanqie-novel/plugin.json：name 必须是 %s" % ANTIGRAVITY_PLUGIN_NAME)
    if plugin.get("version") != RELEASE_VERSION:
        errors.append("antigravity-plugin/fanqie-novel/plugin.json：version=%r 应为 %s" %
                      (plugin.get("version"), RELEASE_VERSION))
    if not str(plugin.get("displayName") or "").strip():
        errors.append("antigravity-plugin/fanqie-novel/plugin.json：缺少 displayName")
    if not str(plugin.get("description") or "").strip():
        errors.append("antigravity-plugin/fanqie-novel/plugin.json：缺少 description")

    cfg_path = bundle / "mcp_config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：无法解析：%s" % exc)
        cfg = {}
    servers = cfg.get("mcpServers") if isinstance(cfg, dict) else None
    if not isinstance(servers, dict) or set(servers) != {"fanqie"}:
        errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：只能声明 fanqie 一个服务")
    else:
        srv = servers["fanqie"]
        if not isinstance(srv, dict):
            errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：fanqie 配置必须是对象")
        else:
            if srv.get("command") != "python":
                errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：command 必须为 python")
            if srv.get("args") != ANTIGRAVITY_MCP_ARGS:
                errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：args 必须为 %r" % ANTIGRAVITY_MCP_ARGS)
            env = srv.get("env")
            if not isinstance(env, dict):
                errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：env 必须是对象")
            else:
                for key, expected in ANTIGRAVITY_ENV_REQUIRED.items():
                    if env.get(key) != expected:
                        errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：env.%s 应为 %r" % (key, expected))
                for key, value in env.items():
                    if isinstance(value, str) and re.search(r"(?:[A-Za-z]:[\\/]|^/)", value):
                        errors.append("antigravity-plugin/fanqie-novel/mcp_config.json：env.%s 不得写死绝对路径" % key)

    sidecar_dir = bundle / "sidecars" / "status"
    for name in ("sidecar.json", "main.mjs", "status-reader.mjs",
                 "index.html", "app.js", "styles.css"):
        if not (sidecar_dir / name).is_file():
            errors.append("antigravity-plugin/fanqie-novel/sidecars/status/%s：缺失" % name)
    sidecar_cfg_path = sidecar_dir / "sidecar.json"
    try:
        sidecar_cfg = json.loads(sidecar_cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        errors.append("antigravity-plugin/fanqie-novel/sidecars/status/sidecar.json：无法解析：%s" % exc)
        sidecar_cfg = {}
    if not isinstance(sidecar_cfg, dict):
        errors.append("antigravity-plugin/fanqie-novel/sidecars/status/sidecar.json：必须是对象")
    else:
        if sidecar_cfg.get("command") != "node":
            errors.append("antigravity-plugin/fanqie-novel/sidecars/status/sidecar.json：command 必须为 node")
        if sidecar_cfg.get("args") != ["main.mjs"]:
            errors.append("antigravity-plugin/fanqie-novel/sidecars/status/sidecar.json：args 必须为 ['main.mjs']")
        if sidecar_cfg.get("has_web_ui") is not True:
            errors.append("antigravity-plugin/fanqie-novel/sidecars/status/sidecar.json：has_web_ui 必须为 true")
        ui_cfg = sidecar_cfg.get("ui_config")
        views = ui_cfg.get("views") if isinstance(ui_cfg, dict) else None
        if not isinstance(views, list) or not any(
            isinstance(v, dict) and v.get("entrypoint") == "SIDECAR_UI_ENTRYPOINT_AUX_PANE"
            for v in views
        ):
            errors.append("antigravity-plugin/fanqie-novel/sidecars/status/sidecar.json：缺少 AUX_PANE 视图")

    for path in bundle.rglob("*"):
        relative = path.relative_to(bundle).as_posix()
        reason = _forbidden_reason(relative, standard=False)
        if reason:
            errors.append("antigravity-plugin/fanqie-novel：实际目录含禁止项 %s（%s）" % (relative, reason))
    return errors


def build(dist_dir: Path | None = None, root: Path = ROOT) -> dict:
    """Sync generated copies and publish both ZIPs + manifests + checksums."""
    root = Path(root).resolve()
    dist_dir = Path(dist_dir or (root / "dist")).resolve()
    dist_dir.mkdir(parents=True, exist_ok=True)
    # All writes inside dist must resolve under it.  Filenames are constants.
    for fixed in (STANDARD_ZIP, COMPAT_ZIP, STANDARD_MANIFEST, COMPAT_MANIFEST, CHECKSUMS):
        _must_under(dist_dir / fixed, dist_dir)

    mcp_version = _read_mcp_version(root)
    _sync_sources(root, mcp_version)

    standard = _read_spec(_standard_spec(root))
    compat = _read_spec(_compat_spec(root))
    std_manifest = _manifest_bytes("agent-standard", STANDARD_ROOT, standard, mcp_version)
    compat_manifest = _manifest_bytes("agent-compat-cli", ".", compat)

    std_members = {STANDARD_ROOT + "/" + name: data for name, data in standard.items()}
    std_members[STANDARD_ROOT + "/manifest.json"] = std_manifest
    compat_members = dict(compat)
    compat_members["manifest.json"] = compat_manifest

    std_zip = dist_dir / STANDARD_ZIP
    compat_zip = dist_dir / COMPAT_ZIP
    _write_zip(std_zip, std_members)
    _write_zip(compat_zip, compat_members)
    _atomic_write(dist_dir / STANDARD_MANIFEST, std_manifest)
    _atomic_write(dist_dir / COMPAT_MANIFEST, compat_manifest)
    sums = []
    for name in (STANDARD_ZIP, COMPAT_ZIP, STANDARD_MANIFEST, COMPAT_MANIFEST):
        sums.append("%s  %s" % (_sha256((dist_dir / name).read_bytes()), name))
    _atomic_write(dist_dir / CHECKSUMS, ("\n".join(sums) + "\n").encode("utf-8"))
    return {
        "release_version": RELEASE_VERSION,
        "mcp_version": mcp_version,
        "artifacts": {name: _sha256((dist_dir / name).read_bytes())
                      for name in (STANDARD_ZIP, COMPAT_ZIP, STANDARD_MANIFEST,
                                   COMPAT_MANIFEST, CHECKSUMS)},
    }


def check(dist_dir: Path | None = None, root: Path = ROOT) -> list[str]:
    """Verify final ZIPs and generated copies. Return [] when everything is fine."""
    root = Path(root).resolve()
    dist_dir = Path(dist_dir or (root / "dist")).resolve()
    errors: list[str] = []
    try:
        mcp_version = _read_mcp_version(root)
    except (OSError, CheckFailure) as exc:
        return ["fanqie_mcp.py：无法读取 MCP 版本：%s" % exc]

    std_zip = dist_dir / STANDARD_ZIP
    compat_zip = dist_dir / COMPAT_ZIP
    errors.extend(_check_archive(
        std_zip, artifact_type="agent-standard",
        expected_spec=_standard_spec(root), top_prefix=STANDARD_ROOT,
        manifest_rel="manifest.json", manifest_root=STANDARD_ROOT,
        mcp_version=mcp_version, standard=True, source_root=root))
    errors.extend(_check_archive(
        compat_zip, artifact_type="agent-compat-cli",
        expected_spec=_compat_spec(root), top_prefix="",
        manifest_rel="manifest.json", manifest_root=".",
        mcp_version=None, standard=False, source_root=root))
    _check_separate_manifest(dist_dir, std_zip, STANDARD_MANIFEST, errors)
    _check_separate_manifest(dist_dir, compat_zip, COMPAT_MANIFEST, errors)
    _check_checksums(dist_dir, errors)
    errors.extend(_check_dsh_and_sources(root, mcp_version))
    errors.extend(_check_antigravity_plugin(root))
    return errors


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="构建/只读校验番茄小说 Agent 标准版与兼容版归档")
    parser.add_argument("--check", action="store_true",
                        help="只读校验最终 ZIP、清单、版本与源文件；不写文件")
    parser.add_argument("--dist-dir", default=str(DEFAULT_DIST),
                        help="归档输出/校验目录（默认项目 dist/）")
    parser.add_argument("--sync-bundles", action="store_true",
                        help="只同步生成副本到兼容 Skill、DSH bundle 与 Antigravity 插件；不改 dist/")
    args = parser.parse_args(argv)
    if args.check and args.sync_bundles:
        parser.error("--check 与 --sync-bundles 不能同时使用")
    dist_dir = Path(args.dist_dir)
    if args.sync_bundles:
        try:
            mcp_version = _read_mcp_version(ROOT)
            _sync_sources(ROOT, mcp_version)
        except (CheckFailure, OSError, ValueError) as exc:
            print("同步失败：%s" % exc, file=sys.stderr)
            return 1
        print("同步完成：release=%s mcp=%s（未修改 dist/）" % (
            RELEASE_VERSION, _read_mcp_version(ROOT)))
        return 0
    if args.check:
        errors = check(dist_dir)
        if errors:
            print("校验失败：%d 项" % len(errors))
            for err in errors:
                print(" - " + err)
            return 1
        print("校验通过：%s 与 %s；版本 %s；MCP %s；DSH bundle/Antigravity 插件/源副本一致" % (
            STANDARD_ZIP, COMPAT_ZIP, RELEASE_VERSION,
            _read_mcp_version(ROOT)))
        return 0
    try:
        result = build(dist_dir)
    except (CheckFailure, OSError, ValueError) as exc:
        print("构建失败：%s" % exc, file=sys.stderr)
        return 1
    print("构建完成：release=%s mcp=%s" % (
        result["release_version"], result["mcp_version"]))
    for name, digest in result["artifacts"].items():
        print("%s  %s" % (digest, name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
