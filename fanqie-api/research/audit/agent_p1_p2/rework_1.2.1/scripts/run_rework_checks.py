#!/usr/bin/env python3
"""R03 isolated packaging/migration audit for fanqie-api.

This script never builds in the authoritative source tree.  It copies the
complete build-relevant source tree to a temporary directory, builds there,
and uses only temporary synthetic fixtures.  It writes redacted evidence only
under research/audit/agent_p1_p2/rework_1.2.1/migration/.

Run from any directory:
    python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py

Only the Python standard library is used.  No network requests are made.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import queue
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[5]
EVIDENCE = Path(__file__).resolve().parents[1] / "migration"
BASELINE = ROOT / "research" / "audit" / "agent_p1_p2" / "baseline_1.0.4"
ARTIFACTS = (
    "fanqie-agent.zip",
    "fanqie-cli-skill.zip",
    "fanqie-agent.manifest.json",
    "fanqie-cli-skill.manifest.json",
    "SHA256SUMS.txt",
)
BUILD_DIRS = ("tools", "packaging", "skill", "dsh-bundle", "licenses", "web",
              "tests", "docs", "dist")
PRIVATE_NAMES = {
    ".cache", "__pycache__", ".git", "bookshelf", "downloads", "snapshots",
    "backups", ".env", "node_modules", ".venv", "venv", "device.json",
    "shelf.json", "manifest.lock",
}
ROOT_SUFFIXES = {".py", ".md", ".json", ".txt", ".yml", ".yaml", ".toml",
                 ".ini", ".cfg"}
NON_BUILD_INPUTS = {"docs/AGENT_P1_P2_DELIVERY_REPORT.md", "docs/AGENT_P1_P2_REWORK_1.2.1.md"}
SHANGHAI = timezone(timedelta(hours=8))
OPEN_MCP: set["McpProc"] = set()


class AuditFailure(Exception):
    pass


class AuditBlocked(Exception):
    pass


def now_iso() -> str:
    return datetime.now(SHANGHAI).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_record(path: Path) -> dict:
    data = Path(path).read_bytes()
    return {"bytes": len(data), "sha256": sha256_bytes(data)}


def artifact_hashes(dist: Path) -> dict:
    return {name: file_record(dist / name) for name in ARTIFACTS}


def tree_hashes(root: Path, *, exclude: set[str] | None = None) -> dict:
    root = Path(root)
    exclude = exclude or set()
    out = {}
    if not root.exists():
        return out
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in exclude for part in PurePosixPath(rel).parts):
            continue
        out[rel] = sha256_bytes(path.read_bytes())
    return out


def job_record_hashes(root: Path) -> dict:
    return {
        rel: digest for rel, digest in tree_hashes(root).items()
        if PurePosixPath(rel).name.startswith("job-") and PurePosixPath(rel).suffix == ".json"
    }


def source_fingerprint() -> dict:
    files = {}
    for path in sorted(ROOT.iterdir()):
        if not path.is_file():
            continue
        if path.name in PRIVATE_NAMES or path.suffix.lower() not in ROOT_SUFFIXES:
            continue
        rel = path.relative_to(ROOT).as_posix()
        files[rel] = file_record(path)
    for dirname in BUILD_DIRS:
        base = ROOT / dirname
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel in NON_BUILD_INPUTS:
                continue
            parts = PurePosixPath(rel).parts
            if any(part.lower() in PRIVATE_NAMES for part in parts):
                continue
            if path.suffix.lower() in {".pyc", ".pyo"}:
                continue
            files[rel] = file_record(path)
    script_rel = "research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py"
    files[script_rel] = file_record(ROOT / script_rel)
    for name in ("fanqie-agent.zip", "fanqie-cli-skill.zip",
                 "fanqie-agent.manifest.json", "fanqie-cli-skill.manifest.json",
                 "SHA256SUMS.txt", "baseline_summary.json"):
        path = BASELINE / name
        rel = "research/audit/agent_p1_p2/baseline_1.0.4/" + name
        files[rel] = file_record(path)
    aggregate = sha256_bytes("".join(
        "%s\0%s\0%s\n" % (rel, files[rel]["bytes"], files[rel]["sha256"])
        for rel in sorted(files)
    ).encode("utf-8"))
    return {"aggregate_sha256": aggregate, "file_count": len(files), "files": files}


def sanitize(text: str, *, tmp: Path | None = None, root: Path | None = None) -> str:
    text = str(text)
    if tmp is not None:
        text = text.replace(str(tmp), "<TMP>")
        text = text.replace(str(tmp).replace("\\", "/"), "<TMP>")
    if root is not None:
        text = text.replace(str(root), "<ROOT>")
        text = text.replace(str(root).replace("\\", "/"), "<ROOT>")
    text = re.sub(r"(?i)[A-Za-z]:[\\/][^\s\"'<>]+", "<local-path>", text)
    text = re.sub(r"(?i)\\\\[^\s\"'<>]+", "<local-path>", text)
    return text


def privacy_findings(text: str) -> list[str]:
    patterns = {
        "windows_absolute_path": r"(?i)[A-Za-z]:[\\/][^\s\"'<>]+",
        "unc_path": r"(?i)\\\\[^\s\"'<>]+",
        "file_url": r"(?i)file://[^\s\"'<>]+",
        "posix_absolute_path": r"(?i)(?<![#:/<>A-Za-z0-9_])/(?:home|Users|tmp|workspace|var|opt|root|private|mnt|media)/[^\s\"'<>]+",
    }
    return [name for name, pattern in patterns.items() if re.search(pattern, text)]


def clean_env(extra: dict | None = None) -> dict:
    # Allowlist only OS/runtime essentials; do not inherit unrelated tokens,
    # proxy credentials, user-site packages, FANQIE_* or PYTHONPATH.
    allowed = ("SystemRoot", "WINDIR", "PATH", "PATHEXT", "TEMP", "TMP")
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    if extra:
        env.update({str(k): str(v) for k, v in extra.items()})
    return env


def run_command(argv, *, cwd: Path, env: dict | None = None,
                timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(x) for x in argv], cwd=str(cwd), env=env or clean_env(),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout,
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AuditFailure(message)


def copy_build_source(source: Path, target: Path) -> None:
    """Copy all build-relevant source, excluding runtime/private data."""
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.iterdir()):
        if not path.is_file():
            continue
        if path.name in PRIVATE_NAMES or path.suffix.lower() not in ROOT_SUFFIXES:
            continue
        shutil.copy2(path, target / path.name)

    def ignore(directory, names):
        ignored = set()
        for name in names:
            lower = name.lower()
            if lower in PRIVATE_NAMES or name.endswith((".pyc", ".pyo")):
                ignored.add(name)
        return ignored

    for dirname in BUILD_DIRS:
        src = source / dirname
        if not src.exists():
            continue
        shutil.copytree(src, target / dirname, ignore=ignore, dirs_exist_ok=True)


def safe_extract(zip_path: Path, dest: Path) -> list[str]:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    unsafe = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename
            pure = PurePosixPath(name)
            mode = (info.external_attr >> 16) & 0o170000
            if (not name or name.startswith(("/", "\\")) or "\\" in name
                    or ":" in name or ".." in pure.parts
                    or stat.S_ISLNK(mode)):
                unsafe.append(name)
                continue
            target = (dest / name).resolve()
            try:
                target.relative_to(root)
            except ValueError:
                unsafe.append(name)
                continue
        require(not unsafe, "隔离解压发现不安全成员：%r" % unsafe)
        zf.extractall(dest)
    return unsafe


def verify_manifest_zip(zip_path: Path, manifest_file: str,
                        manifest_member: str, prefix: str = "") -> dict:
    with zipfile.ZipFile(zip_path) as zf:
        embedded = zf.read(manifest_member)
        separate = (zip_path.parent / manifest_file).read_bytes()
        require(embedded == separate, "%s 与内嵌清单不一致" % manifest_file)
        manifest = json.loads(embedded.decode("utf-8"))
        for entry in manifest.get("files", []):
            member = prefix + entry["path"]
            data = zf.read(member)
            require(len(data) == entry["bytes"], "%s 字节数不符" % member)
            require(sha256_bytes(data) == entry["sha256"], "%s SHA-256 不符" % member)
    return {
        "release_version": manifest.get("release_version"),
        "mcp_version": manifest.get("mcp_version"),
        "file_count": manifest.get("file_count"),
        "manifest_sha256": sha256_bytes(embedded),
    }


class McpProc:
    """Small stdio MCP client with bounded reads and complete cleanup."""

    def __init__(self, argv, *, cwd: Path, env: dict, timeout: int = 30):
        self.argv = [str(x) for x in argv]
        self.timeout = timeout
        self.proc = subprocess.Popen(
            self.argv, cwd=str(cwd), env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
        )
        self.lines: queue.Queue = queue.Queue()
        self.stderr_chunks: list[str] = []
        self.next_id = 0
        self._closed = False
        OPEN_MCP.add(self)
        self._stdout_thread = threading.Thread(target=self._read_stdout, daemon=True)
        self._stderr_thread = threading.Thread(target=self._read_stderr, daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

    def _read_stdout(self):
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.lines.put(line)

    def _read_stderr(self):
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self.stderr_chunks.append(line)

    def send(self, message):
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def notify(self, method, params=None):
        self.send({"jsonrpc": "2.0", "method": method,
                   "params": params if params is not None else {}})

    def request(self, method, params=None):
        self.next_id += 1
        rid = self.next_id
        self.send({"jsonrpc": "2.0", "id": rid, "method": method,
                   "params": params if params is not None else {}})
        try:
            line = self.lines.get(timeout=self.timeout)
        except queue.Empty as exc:
            raise AuditFailure("MCP 请求超时：%s" % method) from exc
        try:
            response = json.loads(line)
        except ValueError as exc:
            raise AuditFailure("MCP stdout 非 JSON-RPC：%r" % line[:160]) from exc
        require(response.get("id") == rid, "MCP 响应 id 不匹配")
        return response

    def initialize(self):
        response = self.request("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "fanqie-rework121-audit", "version": "1.0"},
        })
        self.notify("notifications/initialized")
        return response

    def list_tools(self):
        return self.request("tools/list", {})["result"]["tools"]

    def tool(self, name, arguments=None):
        result = self.request("tools/call", {
            "name": name, "arguments": arguments or {},
        })["result"]
        require(not result.get("isError"), "MCP 工具 %s 返回 isError" % name)
        content = result.get("content") or []
        require(bool(content), "MCP 工具 %s 无 content" % name)
        return json.loads(content[0]["text"])

    def close(self) -> str:
        if self._closed:
            return "".join(self.stderr_chunks)
        self._closed = True
        OPEN_MCP.discard(self)
        if self.proc.poll() is None:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        self._stdout_thread.join(timeout=2)
        self._stderr_thread.join(timeout=2)
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream:
                stream.close()
        return "".join(self.stderr_chunks)


def config_argv(pkg: Path, *, resolve_against_config: bool) -> list[str]:
    cfg = json.loads((pkg / ".mcp.json").read_text(encoding="utf-8"))
    servers = cfg.get("mcpServers") or {}
    require(set(servers) == {"fanqie"}, ".mcp.json 必须且只能声明 fanqie")
    srv = servers["fanqie"]
    require(srv.get("type") == "stdio", ".mcp.json fanqie 必须为 stdio")
    require(srv.get("command") == "python", ".mcp.json command 必须为 python")
    args = list(srv.get("args") or [])
    if resolve_against_config:
        resolved = []
        for arg in args:
            if arg.endswith(".py") and not Path(arg).is_absolute():
                resolved.append(str(pkg / arg))
            else:
                resolved.append(arg)
        args = resolved
    return [sys.executable] + args


def start_config_mcp(pkg: Path, *, cwd: Path, env: dict,
                     resolve_against_config: bool = False) -> McpProc:
    return McpProc(config_argv(pkg, resolve_against_config=resolve_against_config),
                   cwd=cwd, env=env)


def import_origin_probe(pkg: Path, module_dir: str, cwd: Path,
                        modules: tuple[str, ...]) -> dict:
    module_list = ",".join(repr(name) for name in modules)
    code = (
        "import sys,json;from pathlib import Path;"
        "pkg=Path(sys.argv[1]).resolve();sys.path.insert(0,str(pkg/sys.argv[2]));"
        "mods=[__import__(n) for n in (%s)];"
        "print(json.dumps({'all_inside':all(Path(m.__file__).resolve().is_relative_to(pkg) "
        "for m in mods),'module_count':len(mods)}))" % module_list
    )
    result = run_command([sys.executable, "-X", "utf8", "-c", code, str(pkg), module_dir],
                         cwd=cwd, env=clean_env(), timeout=30)
    require(result.returncode == 0, "导入来源探针失败：%s" % sanitize(result.stderr[-500:]))
    return json.loads(result.stdout.strip())


def make_synthetic_runtime(build_copy: Path) -> list[str]:
    fixtures = {
        ".cache/device.json": b'{"synthetic":true,"note":"R03 fixture; not a credential"}\n',
        "bookshelf/shelf.json": b'{"synthetic":true,"books":{}}\n',
        "downloads/R03 synthetic keep.txt": b"R03 synthetic runtime sentinel\n",
        "dsh-bundle/fanqie-mcp/.cache/device.json": b'{"synthetic":true}\n',
        "dsh-bundle/fanqie-mcp/bookshelf/shelf.json": b'{"synthetic":true}\n',
        "skill/fanqie-novel-api/scripts/__pycache__/fanqie.cpython-314.pyc": b"synthetic-pyc",
        "backups/R03 synthetic.bak": b"synthetic-backup",
    }
    for rel, data in fixtures.items():
        path = build_copy / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return sorted(fixtures)


def selected_hashes(build_copy: Path, rels: list[str]) -> dict:
    return {rel: sha256_bytes((build_copy / rel).read_bytes()) for rel in rels}


def test_reproducible(ctx: dict, before_dist: dict) -> dict:
    build_copy = ctx["tmp"] / "build source"
    copy_build_source(ROOT, build_copy)
    sentinel_rels = make_synthetic_runtime(build_copy)
    sentinels_before = selected_hashes(build_copy, sentinel_rels)
    unrelated = ctx["tmp"] / "unrelated cwd"
    unrelated.mkdir(exist_ok=True)
    script = build_copy / "tools" / "build_agent_packages.py"
    command = [sys.executable, "-X", "utf8", str(script)]
    r1 = run_command(command, cwd=unrelated, env=clean_env())
    require(r1.returncode == 0, "第一次构建失败：%s" % sanitize(r1.stderr[-800:], tmp=ctx["tmp"]))
    first = artifact_hashes(build_copy / "dist")
    first_bytes = {name: (build_copy / "dist" / name).read_bytes() for name in ARTIFACTS}
    r2 = run_command(command, cwd=unrelated, env=clean_env())
    require(r2.returncode == 0, "第二次构建失败：%s" % sanitize(r2.stderr[-800:], tmp=ctx["tmp"]))
    second = artifact_hashes(build_copy / "dist")
    second_bytes = {name: (build_copy / "dist" / name).read_bytes() for name in ARTIFACTS}
    require(first_bytes == second_bytes, "两次构建不是字节级一致")
    require(first == before_dist, "临时重建与正式 dist 不一致")
    sentinels_after_build = selected_hashes(build_copy, sentinel_rels)
    require(sentinels_after_build == sentinels_before,
            "构建改动了合成缓存/用户数据哨兵")
    # The builder's readonly source check intentionally rejects runtime data in
    # generated source-copy directories.  Remove only the synthetic sentinels
    # we created after proving both builds left them untouched, then check the
    # clean temporary source copy and final artifacts.
    for rel in (".cache", "bookshelf", "downloads", "backups",
                "dsh-bundle/fanqie-mcp/.cache", "dsh-bundle/fanqie-mcp/bookshelf",
                "skill/fanqie-novel-api/scripts/__pycache__"):
        target = build_copy / rel
        if target.exists():
            shutil.rmtree(target)
    check = run_command([sys.executable, "-X", "utf8", str(script), "--check",
                         "--dist-dir", str(build_copy / "dist")],
                        cwd=unrelated, env=clean_env())
    require(check.returncode == 0, "重建后 --check 失败：%s" %
            sanitize((check.stdout + check.stderr)[-1000:], tmp=ctx["tmp"]))
    with zipfile.ZipFile(build_copy / "dist" / "fanqie-agent.zip") as zf:
        names = zf.namelist()
    forbidden = [n for n in names if (
        PurePosixPath(n).name in {"fanqie_cli.py", "fanqie.py"}
        or "/scripts/" in n or "/web/" in n
        or any(part in PRIVATE_NAMES for part in PurePosixPath(n).parts)
    )]
    require(not forbidden, "标准包混入业务/运行数据：%r" % forbidden)
    ctx["build_copy"] = build_copy
    return {
        "summary": "两次重建字节/SHA 一致，与正式 dist 一致；合成运行数据未被构建改动；清理临时哨兵后 --check 通过；标准包无 CLI/Web/脚本副本",
        "commands": [
            "python -X utf8 tools/build_agent_packages.py（cwd=<TMP>/build source）",
            "python -X utf8 tools/build_agent_packages.py --check --dist-dir <TMP>/build source/dist",
        ],
        "details": {
            "build_exit_codes": [r1.returncode, r2.returncode],
            "check_exit_code": check.returncode,
            "artifact_hashes": first,
            "byte_identical": True,
            "matches_formal_dist": True,
            "synthetic_runtime_files_unchanged": len(sentinels_before),
            "synthetic_sentinels_removed_before_readonly_check": True,
            "standard_forbidden_members": forbidden,
            "standard_archive_file_count": len(names),
        },
    }


def mutate_zip(path: Path, case: str) -> None:
    with zipfile.ZipFile(path) as zf:
        members = {info.filename: zf.read(info) for info in zf.infolist()}
    if case == "missing_core":
        members.pop("fanqie-agent/mcp/bookshelf_store.py", None)
    elif case == "tampered_core":
        name = "fanqie-agent/mcp/fanqie_api.py"
        members[name] = members[name] + b"\n# R03 synthetic tamper\n"
    elif case == "fake_cache":
        members["fanqie-agent/mcp/__pycache__/fanqie_mcp.cpython-314.pyc"] = b"synthetic-pyc"
    elif case in {"fake_cli", "fake_cli_manifest_rewritten"}:
        members["fanqie-agent/fanqie_cli.py"] = b"print('synthetic cli')\n"
    elif case == "symlink":
        pass
    elif case == "unsafe_path":
        members["fanqie-agent/../escape.py"] = b"synthetic escape\n"
    else:
        raise AuditFailure("未知篡改用例：%s" % case)
    if case == "fake_cli_manifest_rewritten":
        manifest_name = "fanqie-agent/manifest.json"
        manifest = json.loads(members[manifest_name].decode("utf-8"))
        prefix = "fanqie-agent/"
        files = {k[len(prefix):]: v for k, v in members.items()
                 if k.startswith(prefix) and k != manifest_name}
        manifest["files"] = [
            {"path": k, "bytes": len(v), "sha256": sha256_bytes(v)}
            for k, v in sorted(files.items())
        ]
        manifest["file_count"] = len(manifest["files"])
        members[manifest_name] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    tmp = path.with_suffix(".rebuild.zip")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(members):
            zf.writestr(name, members[name])
        if case == "symlink":
            info = zipfile.ZipInfo("fanqie-agent/mcp/link.py")
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, b"fanqie_api.py")
    os.replace(tmp, path)


def test_tamper(ctx: dict) -> dict:
    build_copy = ctx.get("build_copy")
    if build_copy is None:
        raise AuditBlocked("构建副本不可用，篡改检查未执行")
    cases = {
        "missing_core": "bookshelf_store.py",
        "tampered_core": "fanqie_api.py",
        "fake_cache": "__pycache__",
        "fake_cli": "fanqie_cli.py",
        "fake_cli_manifest_rewritten": "fanqie_cli.py",
        "symlink": "link.py",
        "unsafe_path": "不安全路径",
    }
    script = build_copy / "tools" / "build_agent_packages.py"
    unrelated = ctx["tmp"] / "unrelated cwd"
    observations = []
    for case, needle in cases.items():
        case_dir = ctx["tmp"] / "tamper" / case
        case_dir.mkdir(parents=True)
        for name in ARTIFACTS:
            shutil.copy2(build_copy / "dist" / name, case_dir / name)
        mutate_zip(case_dir / "fanqie-agent.zip", case)
        before = artifact_hashes(case_dir)
        result = run_command([sys.executable, "-X", "utf8", str(script), "--check",
                              "--dist-dir", str(case_dir)],
                             cwd=unrelated, env=clean_env())
        output = sanitize(result.stdout + "\n" + result.stderr, tmp=ctx["tmp"], root=ROOT)
        require(result.returncode != 0, "篡改用例未失败：%s" % case)
        require(needle in output, "篡改用例未定位到 %s：%s" % (case, needle))
        require(artifact_hashes(case_dir) == before, "只读校验改动了篡改副本：%s" % case)
        located = next((line.strip() for line in output.splitlines() if needle in line), "")
        observations.append({
            "case": case,
            "exit_code": result.returncode,
            "located": located[:240],
            "checker_left_case_unchanged": True,
        })
    return {
        "summary": "7 类篡改/禁用成员均被只读 --check 拒绝并定位；正式 dist 未参与写入",
        "commands": [
            "python -X utf8 tools/build_agent_packages.py --check --dist-dir <TMP>/tamper/<case>",
        ],
        "details": {"cases": observations, "case_count": len(observations)},
    }


def test_standard(ctx: dict) -> dict:
    build_copy = ctx.get("build_copy")
    if build_copy is None:
        raise AuditBlocked("构建副本不可用，标准包隔离测试未执行")
    extract_root = ctx["tmp"] / "中文 空格 目录" / "解压 副本"
    safe_extract(build_copy / "dist" / "fanqie-agent.zip", extract_root)
    pkg = extract_root / "fanqie-agent"
    unrelated = ctx["tmp"] / "无关 cwd"
    unrelated.mkdir(exist_ok=True)
    env = clean_env()
    proc = start_config_mcp(pkg, cwd=pkg, env=env)
    try:
        init = proc.initialize()
        tools = proc.list_tools()
        catalog = proc.tool("catalog")
        stderr = proc.close()
    finally:
        if proc.proc.poll() is None:
            proc.close()
    require(init["result"]["serverInfo"]["version"] == "0.5.1", "标准包 MCP 版本不是 0.5.1")
    require(len(tools) == 15, "标准包工具数不是 15")
    require(catalog["counts"]["app_ranks"] == 65, "标准包 catalog 榜单数不是 65")
    require(stderr.strip() == "", "标准包正常 stdio stderr 非空")
    proc2 = start_config_mcp(pkg, cwd=unrelated, env=env, resolve_against_config=True)
    try:
        init2 = proc2.initialize()
        catalog2 = proc2.tool("catalog")
        stderr2 = proc2.close()
    finally:
        if proc2.proc.poll() is None:
            proc2.close()
    require(init2["result"]["serverInfo"]["version"] == "0.5.1", "无关 cwd 启动版本不符")
    require(catalog2["counts"]["app_ranks"] == 65, "无关 cwd catalog 不符")
    require(stderr2.strip() == "", "无关 cwd 正常 stdio stderr 非空")
    origins = import_origin_probe(
        pkg, "mcp", unrelated,
        ("fanqie_mcp", "fanqie_api", "official_api", "bookshelf_store", "fanqie_paths"),
    )
    require(origins["all_inside"], "标准包导入泄漏到包外")
    skill_dir = pkg / "skills" / "fanqie-novel"
    skill_files = sorted(p.relative_to(skill_dir).as_posix() for p in skill_dir.rglob("*") if p.is_file())
    require(skill_files == ["SKILL.md"], "标准 Skill 不是唯一 SKILL.md：%r" % skill_files)
    with zipfile.ZipFile(build_copy / "dist" / "fanqie-agent.zip") as zf:
        names = zf.namelist()
    require(not any(PurePosixPath(n).name in {"fanqie_cli.py", "fanqie.py"} for n in names),
            "标准包含 CLI/包装脚本")
    require(not any("/scripts/" in n or "/web/" in n for n in names),
            "标准包含 scripts/ 或 web/")
    return {
        "summary": "中文+空格目录安全解压；清空 FANQIE_*/PYTHONPATH 后按包根 .mcp.json 从包根及无关 cwd 启动；标准 Skill 仅 SKILL.md",
        "commands": [
            "python -X utf8 <PKG>/mcp/fanqie_mcp.py（由 <PKG>/.mcp.json 驱动，cwd=<TMP>/无关 cwd）",
            "python -X utf8 -c <import-origin-probe> <PKG> mcp（cwd=<TMP>/无关 cwd）",
        ],
        "details": {
            "package_sha256": file_record(build_copy / "dist" / "fanqie-agent.zip")["sha256"],
            "unsafe_zip_members": 0,
            "mcp_version": "0.5.1",
            "tool_count": len(tools),
            "catalog_app_ranks": catalog["counts"]["app_ranks"],
            "documented_cwd_start": True,
            "unrelated_cwd_config_root_start": True,
            "mcp_process_exit_codes": [proc.proc.returncode, proc2.proc.returncode],
            "import_origins_inside_package": origins["all_inside"],
            "standard_skill_files": skill_files,
            "stderr_empty": True,
            "fanqie_and_pythonpath_cleared": True,
        },
    }


def test_compat(ctx: dict) -> dict:
    build_copy = ctx.get("build_copy")
    if build_copy is None:
        raise AuditBlocked("构建副本不可用，兼容包测试未执行")
    extract_root = ctx["tmp"] / "兼容 中文 空格" / "解压 副本"
    safe_extract(build_copy / "dist" / "fanqie-cli-skill.zip", extract_root)
    skill = extract_root / "fanqie-novel-api"
    wrapper = skill / "scripts" / "fanqie.py"
    unrelated = ctx["tmp"] / "无关 cwd"
    unrelated.mkdir(exist_ok=True)
    env = clean_env()
    help_result = run_command([sys.executable, "-X", "utf8", str(wrapper), "--help"],
                              cwd=unrelated, env=env, timeout=30)
    require(help_result.returncode == 0, "兼容包 --help 失败：%s" %
            sanitize(help_result.stderr[-500:], tmp=ctx["tmp"]))
    require("download" in help_result.stdout and "search" in help_result.stdout,
            "兼容包 --help 缺少命令")
    ranks_result = run_command([sys.executable, "-X", "utf8", str(wrapper), "ranks"],
                               cwd=unrelated, env=env, timeout=30)
    require(ranks_result.returncode == 0, "兼容包 ranks 失败：%s" %
            sanitize(ranks_result.stderr[-500:], tmp=ctx["tmp"]))
    require("app_recommend" in ranks_result.stdout, "兼容包 ranks 输出不符")
    origins = import_origin_probe(
        skill / "scripts", ".", unrelated,
        ("fanqie_cli", "fanqie_api", "official_api", "bookshelf_store", "fanqie_paths"),
    )
    require(origins["all_inside"], "兼容包导入泄漏到包外")
    return {
        "summary": "兼容包在中文+空格目录独立解压；清空 FANQIE_*/PYTHONPATH 后从无关 cwd 运行 --help/ranks，导入均来自包内",
        "commands": [
            "python -X utf8 <COMPAT>/fanqie-novel-api/scripts/fanqie.py --help（cwd=<TMP>/无关 cwd）",
            "python -X utf8 <COMPAT>/fanqie-novel-api/scripts/fanqie.py ranks（cwd=<TMP>/无关 cwd）",
            "python -X utf8 -c <import-origin-probe> <COMPAT>/fanqie-novel-api/scripts .",
        ],
        "details": {
            "package_sha256": file_record(build_copy / "dist" / "fanqie-cli-skill.zip")["sha256"],
            "unsafe_zip_members": 0,
            "help_exit_code": help_result.returncode,
            "ranks_exit_code": ranks_result.returncode,
            "import_origins_inside_package": origins["all_inside"],
            "fanqie_and_pythonpath_cleared": True,
        },
    }


OLD_FIXTURE_CODE = r'''
import hashlib
import json
import sys
from pathlib import Path

pkg_mcp = Path(sys.argv[1])
shelf_dir = Path(sys.argv[2])
download_dir = Path(sys.argv[3])
book_id = sys.argv[4]
sys.path.insert(0, str(pkg_mcp))
from bookshelf_store import BookshelfStore

store = BookshelfStore(shelf_dir)
store.snapshot_book({
    "book_id": book_id,
    "title": "R03 合成旧书",
    "author": "合成作者",
    "category": "合成分类",
    "abstract": "仅用于迁移审计的合成简介。",
}, raw={"synthetic": True, "fixture": "rework121-old-shelf"}, source="rework121_synthetic_fixture")
txt = download_dir / "R03 合成旧书.txt"
txt.write_text("R03 合成旧 TXT\n第1章 合成内容\n", encoding="utf-8")
store.mark_offline_done(book_id, txt, {"chapters": 1, "missing": [], "chars": 30})
entry = store.get_entry(book_id)
print(json.dumps({
    "title": entry["title"],
    "offline_status": entry["offline"]["status"],
    "txt_sha256": hashlib.sha256(txt.read_bytes()).hexdigest(),
}, ensure_ascii=False))
'''

NEW_FIXTURE_CODE = r'''
import hashlib
import json
import sys
import time
from pathlib import Path

pkg_mcp = Path(sys.argv[1])
job_dir = Path(sys.argv[2])
export_dir = Path(sys.argv[3])
download_dir = Path(sys.argv[4])
book_id = sys.argv[5]
sys.path.insert(0, str(pkg_mcp))
import fanqie_api as F
import official_api as OA
from agent_exports import ExportStore
from download_jobs import JobManager

class FakeOfficial:
    def __init__(self):
        self.delay = 0

    def fetch_book(self, requested_id, range_start=None, range_end=None,
                   on_progress=None, should_cancel=None):
        book = OA.Book(requested_id, "R03 合成新任务书", "合成作者")
        book.chapters = [(1, "第1章 合成", ["R03 合成新任务正文"])]
        book.missing = []
        return book

def client_factory():
    client = F.FanqieClient.__new__(F.FanqieClient)
    client.device = lambda: {}
    client.delay = 0
    client.official = FakeOfficial()
    return client

manager = JobManager(job_dir, client_factory)
job = manager.submit(book_id, start=1, end=1, output_dir=download_dir, overwrite=False)
deadline = time.time() + 20
current = job
while time.time() < deadline:
    current = manager.get(job["job_id"])
    if current.get("status") not in ("queued", "running", "cancelling"):
        break
    time.sleep(0.02)
manager.close()
if current.get("status") != "succeeded":
    raise SystemExit("synthetic job did not complete")

exports = ExportStore(export_dir)
summary, error = exports.create_snapshot(
    source="rework121_synthetic_fixture",
    observed_at="2026-12-25T00:00:00Z",
    rows=[{
        "book_id": book_id,
        "title": "R03 合成导出书",
        "author": "合成作者",
        "category": "合成分类",
        "score": 9.0,
    }],
)
if error is not None:
    raise SystemExit("synthetic snapshot failed")
receipts = [
    exports.export_books(summary["snapshot_id"], "json", "rework121-synthetic.json"),
    exports.export_books(summary["snapshot_id"], "csv", "rework121-synthetic.csv"),
]
print(json.dumps({
    "job_status": current.get("status"),
    "job_rows": 1,
    "export_rows": [r["rows_written"] for r in receipts],
    "export_bytes": [r["bytes"] for r in receipts],
}, ensure_ascii=False))
'''


def write_fixture_script(path: Path, code: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code.lstrip(), encoding="utf-8")


def run_fixture(script: Path, args: list[str], ctx: dict) -> dict:
    result = run_command([sys.executable, "-X", "utf8", str(script)] + [str(a) for a in args],
                         cwd=ctx["tmp"] / "unrelated cwd", env=clean_env(), timeout=60)
    require(result.returncode == 0, "合成 fixture 失败：%s" %
            sanitize((result.stdout + result.stderr)[-800:], tmp=ctx["tmp"], root=ROOT))
    return json.loads(result.stdout.strip())


def verify_baseline() -> dict:
    summary = json.loads((BASELINE / "baseline_summary.json").read_text(encoding="utf-8"))
    for item in summary["artifacts"]:
        actual = file_record(BASELINE / item["file"])
        require(actual["bytes"] == item["bytes"], "1.0.4 基线字节数不符：%s" % item["file"])
        require(actual["sha256"] == item["sha256"], "1.0.4 基线 SHA-256 不符：%s" % item["file"])
    checksum_lines = {}
    for line in (BASELINE / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            checksum_lines[name.strip()] = digest.strip()
    for name in ("fanqie-agent.zip", "fanqie-cli-skill.zip",
                 "fanqie-agent.manifest.json", "fanqie-cli-skill.manifest.json"):
        require(checksum_lines.get(name) == sha256_bytes((BASELINE / name).read_bytes()),
                "1.0.4 SHA256SUMS 不符：%s" % name)
    standard = verify_manifest_zip(
        BASELINE / "fanqie-agent.zip", "fanqie-agent.manifest.json",
        "fanqie-agent/manifest.json", "fanqie-agent/",
    )
    compat = verify_manifest_zip(
        BASELINE / "fanqie-cli-skill.zip", "fanqie-cli-skill.manifest.json",
        "manifest.json", "",
    )
    require(standard["release_version"] == "1.0.4" and standard["mcp_version"] == "0.3.4",
            "1.0.4 标准包身份不符")
    require(compat["release_version"] == "1.0.4", "1.0.4 兼容包身份不符")
    return {"artifacts": summary["artifacts"], "standard": standard, "compat": compat}


def shared_env(shared: Path) -> dict:
    return clean_env({
        "FANQIE_BOOKSHELF_DIR": shared / "shelf",
        "FANQIE_DOWNLOAD_DIR": shared / "downloads",
        "FANQIE_JOB_DIR": shared / "jobs",
        "FANQIE_EXPORT_DIR": shared / "exports",
    })


def shelf_via_mcp(pkg: Path, shared: Path, ctx: dict, *, expected_version: str,
                  expected_tools: int) -> dict:
    proc = start_config_mcp(pkg, cwd=pkg, env=shared_env(shared))
    try:
        init = proc.initialize()
        tools = proc.list_tools()
        shelf = proc.tool("local_bookshelf", {"action": "list"})
        stderr = proc.close()
    finally:
        if proc.proc.poll() is None:
            proc.close()
    require(init["result"]["serverInfo"]["version"] == expected_version,
            "MCP 版本不符：期望 %s" % expected_version)
    require(len(tools) == expected_tools, "MCP 工具数不符：期望 %d" % expected_tools)
    require(shelf["count"] == 1 and shelf["books"][0]["title"] == "R03 合成旧书",
            "旧书架不可读或标题不符")
    require(shelf["books"][0]["offline"]["status"] == "ready", "旧 TXT 关联不是 ready")
    require(stderr.strip() == "", "迁移 MCP 正常 stderr 非空")
    return {"mcp_version": expected_version, "tool_count": len(tools),
            "shelf_count": shelf["count"], "offline_status": "ready",
            "process_exit_code": proc.proc.returncode}


def shelf_via_compat(skill: Path, shared: Path, ctx: dict) -> dict:
    wrapper = skill / "scripts" / "fanqie.py"
    result = run_command([sys.executable, "-X", "utf8", str(wrapper), "shelf", "list", "--json"],
                         cwd=ctx["tmp"] / "unrelated cwd", env=shared_env(shared), timeout=30)
    require(result.returncode == 0, "旧兼容 Skill 读取书架失败：%s" %
            sanitize(result.stderr[-500:], tmp=ctx["tmp"]))
    payload = json.loads(result.stdout)
    require(payload["books"][0]["title"] == "R03 合成旧书", "旧兼容 Skill 书架标题不符")
    require(payload["books"][0]["offline"]["status"] == "ready", "旧兼容 Skill TXT 关联不符")
    return {"exit_code": result.returncode, "shelf_count": len(payload["books"]),
            "offline_status": "ready"}


def test_migration(ctx: dict) -> dict:
    build_copy = ctx.get("build_copy")
    if build_copy is None:
        raise AuditBlocked("构建副本不可用，升级/回滚测试未执行")
    baseline = verify_baseline()
    tmp = ctx["tmp"]
    old_std_extract = tmp / "migration" / "old standard"
    old_compat_extract = tmp / "migration" / "old compat"
    new_std_extract = tmp / "migration" / "new standard"
    safe_extract(BASELINE / "fanqie-agent.zip", old_std_extract)
    safe_extract(BASELINE / "fanqie-cli-skill.zip", old_compat_extract)
    safe_extract(build_copy / "dist" / "fanqie-agent.zip", new_std_extract)
    old_std_pkg = old_std_extract / "fanqie-agent"
    old_compat_skill = old_compat_extract / "fanqie-novel-api"
    new_std_pkg = new_std_extract / "fanqie-agent"

    shared = tmp / "migration" / "shared data"
    for name in ("shelf", "downloads", "jobs", "exports", "new-downloads"):
        (shared / name).mkdir(parents=True, exist_ok=True)
    old_book_id = "9000000000000000001"
    new_book_id = "9000000000000000002"
    old_script = tmp / "migration" / "fixtures" / "old_shelf_fixture.py"
    new_script = tmp / "migration" / "fixtures" / "new_jobs_exports_fixture.py"
    write_fixture_script(old_script, OLD_FIXTURE_CODE)
    write_fixture_script(new_script, NEW_FIXTURE_CODE)
    old_fixture = run_fixture(old_script, [old_std_pkg / "mcp", shared / "shelf",
                                          shared / "downloads", old_book_id], ctx)
    require(old_fixture["offline_status"] == "ready", "旧书架 fixture 未就绪")
    old_shelf_before = tree_hashes(shared / "shelf")
    old_downloads_before = tree_hashes(shared / "downloads")

    host = tmp / "migration" / "host"
    installed = host / "installed" / "fanqie-agent"
    skills = host / "skills"
    backup = host / "backup"
    upgraded = host / "upgraded"
    installed.parent.mkdir(parents=True)
    skills.mkdir(parents=True)
    backup.mkdir(parents=True)
    upgraded.mkdir(parents=True)
    shutil.copytree(old_std_pkg, installed)
    shutil.copytree(old_compat_skill, skills / "fanqie-novel-api")

    old_active = shelf_via_mcp(installed, shared, ctx,
                               expected_version="0.3.4", expected_tools=12)
    old_cli_before = shelf_via_compat(skills / "fanqie-novel-api", shared, ctx)
    require(tree_hashes(shared / "shelf") == old_shelf_before, "旧版只读操作改写了书架")
    require(tree_hashes(shared / "downloads") == old_downloads_before, "旧版只读操作改写了 TXT")

    # Upgrade: stop old entry points, move old code outside discovery, install 1.2.1.
    shutil.move(str(installed), str(backup / "fanqie-agent-1.0.4"))
    shutil.move(str(skills / "fanqie-novel-api"), str(backup / "fanqie-novel-api-1.0.4"))
    shutil.copytree(new_std_pkg, installed)
    shutil.copytree(new_std_pkg / "skills" / "fanqie-novel", skills / "fanqie-novel")
    require(sorted(p.name for p in skills.iterdir() if p.is_dir()) == ["fanqie-novel"],
            "升级后 Skill 发现目录不唯一")
    require(tree_hashes(shared / "shelf") == old_shelf_before, "升级改写了旧书架")
    require(tree_hashes(shared / "downloads") == old_downloads_before, "升级改写了旧 TXT")
    new_active = shelf_via_mcp(installed, shared, ctx,
                               expected_version="0.5.1", expected_tools=15)
    new_fixture = run_fixture(new_script, [installed / "mcp", shared / "jobs",
                                          shared / "exports", shared / "new-downloads",
                                          new_book_id], ctx)
    require(new_fixture["job_status"] == "succeeded", "新合成任务未完成")
    require(new_fixture["export_rows"] == [1, 1], "新合成导出行数不符")
    job_hashes = job_record_hashes(shared / "jobs")
    export_hashes = tree_hashes(shared / "exports")
    new_download_hashes = tree_hashes(shared / "new-downloads")
    require(len(job_hashes) == 1, "新任务记录数量不符")
    require(sorted(export_hashes) == ["rework121-synthetic.csv", "rework121-synthetic.json"],
            "新导出文件集合不符")
    require(len(new_download_hashes) == 1, "新任务 TXT 数量不符")

    proc = start_config_mcp(installed, cwd=installed, env=shared_env(shared))
    try:
        init = proc.initialize()
        jobs = proc.tool("download_job", {"action": "list", "limit": 10})
        stderr = proc.close()
    finally:
        if proc.proc.poll() is None:
            proc.close()
    require(init["result"]["serverInfo"]["version"] == "0.5.1", "新任务查询版本不符")
    require(jobs["count"] == 1 and jobs["jobs"][0]["status"] == "succeeded", "新任务状态不可持久读取")
    require(stderr.strip() == "", "新任务查询 stderr 非空")
    require(tree_hashes(shared / "shelf") == old_shelf_before, "新版读取改写了旧书架")
    require(tree_hashes(shared / "downloads") == old_downloads_before, "新版读取改写了旧 TXT")

    # Rollback: restore the real 1.0.4 package and CLI Skill, keep shared data in place.
    shutil.move(str(installed), str(upgraded / "fanqie-agent-1.2.1"))
    shutil.move(str(skills / "fanqie-novel"), str(upgraded / "fanqie-novel-1.2.1"))
    shutil.move(str(backup / "fanqie-agent-1.0.4"), str(installed))
    shutil.move(str(backup / "fanqie-novel-api-1.0.4"), str(skills / "fanqie-novel-api"))
    require(sorted(p.name for p in skills.iterdir() if p.is_dir()) == ["fanqie-novel-api"],
            "回滚后 Skill 发现目录不唯一")
    require(tree_hashes(shared / "shelf") == old_shelf_before, "回滚改写了旧书架")
    require(tree_hashes(shared / "downloads") == old_downloads_before, "回滚改写了旧 TXT")
    require(job_record_hashes(shared / "jobs") == job_hashes,
            "回滚改写了新任务记录")
    require(tree_hashes(shared / "exports") == export_hashes, "回滚改写了新导出文件")
    require(tree_hashes(shared / "new-downloads") == new_download_hashes,
            "回滚改写了新任务 TXT")
    old_restored = shelf_via_mcp(installed, shared, ctx,
                                 expected_version="0.3.4", expected_tools=12)
    old_cli_after = shelf_via_compat(skills / "fanqie-novel-api", shared, ctx)
    require(tree_hashes(shared / "shelf") == old_shelf_before, "回滚后旧读取改写信架")
    require(tree_hashes(shared / "downloads") == old_downloads_before, "回滚后旧读取改写 TXT")
    require(job_record_hashes(shared / "jobs") == job_hashes,
            "回滚后旧读取改写新任务记录")
    require(tree_hashes(shared / "exports") == export_hashes, "回滚后旧读取改写新导出")
    require(tree_hashes(shared / "new-downloads") == new_download_hashes,
            "回滚后旧读取改写新任务 TXT")
    return {
        "summary": "真实 1.0.4 基线包升级到 1.2.1 再回滚；旧书架/TXT 全程字节不变，新 jobs/exports/TXT 保留，旧版恢复可读，无重复 Skill/服务",
        "commands": [
            "python -X utf8 <TMP>/migration/fixtures/old_shelf_fixture.py <OLD>/mcp <SHARED>/shelf <SHARED>/downloads <SYNTHETIC_ID>",
            "python -X utf8 <TMP>/migration/fixtures/new_jobs_exports_fixture.py <NEW>/mcp <SHARED>/jobs <SHARED>/exports <SHARED>/new-downloads <SYNTHETIC_ID>",
            "python -X utf8 <ACTIVE>/mcp/fanqie_mcp.py（由 <ACTIVE>/.mcp.json 驱动）",
            "python -X utf8 <SKILL>/scripts/fanqie.py shelf list --json",
        ],
        "details": {
            "baseline_1_0_4": baseline,
            "old_active_before_upgrade": old_active,
            "old_cli_before_upgrade": old_cli_before,
            "new_active_after_upgrade": new_active,
            "new_job_status": new_fixture["job_status"],
            "new_job_query_exit_code": proc.proc.returncode,
            "new_export_rows": new_fixture["export_rows"],
            "new_export_bytes": new_fixture["export_bytes"],
            "old_active_after_rollback": old_restored,
            "old_cli_after_rollback": old_cli_after,
            "old_shelf_files_byte_identical": len(old_shelf_before),
            "old_txt_files_byte_identical": len(old_downloads_before),
            "new_job_records_byte_identical": len(job_hashes),
            "job_hash_scope": "durable job-*.json records only; volatile lock files excluded",
            "new_export_files_byte_identical": len(export_hashes),
            "new_task_txt_files_byte_identical": len(new_download_hashes),
            "single_skill_before_upgrade": "fanqie-novel-api",
            "single_skill_after_upgrade": "fanqie-novel",
            "single_skill_after_rollback": "fanqie-novel-api",
            "single_mcp_service_config": True,
            "old_program_interpreted_new_jobs": False,
            "network_used": False,
            "fixture_scope": "synthetic metadata and one-chapter synthetic body; network fetcher replaced only for new job fixture",
        },
    }


def write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def make_report(results: dict) -> str:
    lines = [
        "# R03 重建、隔离解压、升级与回滚审计",
        "",
        "> 实施方自测结论；本脚本不写权威源码或 dist。所有构建/解压/fixture 写入均在临时目录，fixture 均为合成数据，未联网、未读取真实私人目录、未复制凭据。",
        "",
        "- 开始时间：%s" % results["started_at"],
        "- 环境：Python %s / %s / %s" % (
            results["environment"]["python"], results["environment"]["platform"],
            results["environment"]["machine"]),
        "- 源码聚合 SHA-256：`%s`" % results["source_fingerprint_before"],
        "- 指纹口径：%s" % results["fingerprint_policy"],
        "- 源码前后一致：%s" % ("是" if results["source_stable"] else "否，必须按新哈希复跑"),
        "- 正式 dist 前后一致：%s" % ("是" if results["formal_dist_stable"] else "否"),
        "- 正式包 SHA-256：标准 `%s`；兼容 `%s`" % (
            results["formal_dist_hashes_before"]["fanqie-agent.zip"]["sha256"],
            results["formal_dist_hashes_before"]["fanqie-cli-skill.zip"]["sha256"],
        ),
        "",
        "| 子项 | 状态 | 预期与实际 | 命令 | 证据 |",
        "|---|---|---|---|---|",
    ]
    for key, item in results["subitems"].items():
        commands = "<br>".join(item.get("commands", []))
        summary = item.get("summary") or item.get("error") or ""
        lines.append("| %s | %s | %s | %s | `%s` |" % (
            key, item["status"], summary.replace("|", "\\|"), commands.replace("|", "\\|"),
            item.get("evidence", "rework121_results.json"),
        ))
    lines.extend([
        "",
        "## 证据索引",
        "",
        "- `rework121_results.json`：逐子项状态、命令、退出码、哈希与清理状态。",
        "- `source_fingerprint.json`：本次证据对应的源码、测试、文档、构建副本输入、正式 dist 与 1.0.4 基线包哈希。",
        "- `rework121_console.txt`：脱敏运行摘要。",
        "- `run_rework_checks.py`：可复跑脚本；构建只发生在临时完整构建源副本。",
        "",
        "## 清理与限制",
        "",
        "- 临时目录清理：%s" % results["cleanup"]["temporary_directory_removed"],
        "- 残留 MCP 子进程：%d" % results["cleanup"]["remaining_mcp_processes"],
        "- 若源码前后哈希不同，本报告仅对开始时的源码快照有效，需在最终源码/包稳定后复跑。",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    started_at = now_iso()
    before_fp = source_fingerprint()
    before_dist = artifact_hashes(ROOT / "dist")
    results = {
        "audit": "R03",
        "started_at": started_at,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.system(),
            "machine": platform.machine(),
        },
        "source_fingerprint_before": before_fp["aggregate_sha256"],
        "fingerprint_policy": "docs/AGENT_P1_P2_DELIVERY_REPORT.md is a non-build input and is excluded from the source fingerprint; other build-related docs, Skill files, code, tests and dist remain included.",
        "source_fingerprint_after": None,
        "source_stable": False,
        "formal_dist_hashes_before": before_dist,
        "formal_dist_hashes_after": None,
        "formal_dist_stable": False,
        "subitems": {},
        "cleanup": {},
    }
    console = ["R03 audit started %s" % started_at]
    tmp_root = None
    remaining = 0
    try:
        with tempfile.TemporaryDirectory(prefix="fanqie_rework121_") as tmp_name:
            tmp_root = Path(tmp_name)
            ctx = {"tmp": tmp_root}
            tests = [
                ("reproducible_build", lambda: test_reproducible(ctx, before_dist)),
                ("tamper_check", lambda: test_tamper(ctx)),
                ("isolated_standard_startup", lambda: test_standard(ctx)),
                ("compat_independent_startup", lambda: test_compat(ctx)),
                ("upgrade_and_rollback", lambda: test_migration(ctx)),
            ]
            for name, fn in tests:
                try:
                    item = fn()
                    item["status"] = "通过"
                    item["evidence"] = "rework121_results.json#/subitems/" + name
                    results["subitems"][name] = item
                    console.append("[PASS] %s: %s" % (name, item["summary"]))
                except AuditBlocked as exc:
                    results["subitems"][name] = {
                        "status": "受阻", "error": sanitize(str(exc), tmp=tmp_root, root=ROOT),
                        "commands": [], "summary": "",
                        "evidence": "rework121_results.json#/subitems/" + name,
                    }
                    console.append("[BLOCKED] %s: %s" % (
                        name, sanitize(str(exc), tmp=tmp_root, root=ROOT)))
                except Exception as exc:
                    results["subitems"][name] = {
                        "status": "失败",
                        "error": sanitize("%s: %s" % (type(exc).__name__, exc), tmp=tmp_root, root=ROOT),
                        "commands": [], "summary": "",
                        "evidence": "rework121_results.json#/subitems/" + name,
                    }
                    console.append("[FAIL] %s: %s: %s" % (
                        name, type(exc).__name__, sanitize(str(exc), tmp=tmp_root, root=ROOT)))
            for proc in list(OPEN_MCP):
                try:
                    proc.close()
                except Exception:
                    pass
            remaining = len(OPEN_MCP)
    finally:
        removed = tmp_root is None or not tmp_root.exists()
        results["cleanup"] = {
            "temporary_directory_removed": removed,
            "remaining_mcp_processes": remaining,
            "temporary_path_policy": "all fixture/build/extraction paths were under a managed temporary directory",
        }
        console.append("[CLEANUP] temporary_directory_removed=%s" % removed)

    after_fp = source_fingerprint()
    after_dist = artifact_hashes(ROOT / "dist")
    results["source_fingerprint_after"] = after_fp["aggregate_sha256"]
    results["source_stable"] = before_fp == after_fp
    results["formal_dist_hashes_after"] = after_dist
    results["formal_dist_stable"] = before_dist == after_dist
    if results["source_stable"] and results["formal_dist_stable"]:
        results["subitems"]["source_and_dist_untouched"] = {
            "status": "通过",
            "summary": "权威源码与正式 dist 前后字节/SHA 一致",
            "commands": ["python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py"],
            "evidence": "rework121_results.json#/subitems/source_and_dist_untouched",
            "details": {
                "source_aggregate_sha256": before_fp["aggregate_sha256"],
                "formal_dist_hashes": before_dist,
            },
        }
    else:
        results["subitems"]["source_and_dist_untouched"] = {
            "status": "失败",
            "summary": "运行期间权威源码或正式 dist 发生变化；当前证据仅对应开始哈希，必须复跑",
            "commands": ["python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py"],
            "evidence": "rework121_results.json#/subitems/source_and_dist_untouched",
            "details": {
                "source_aggregate_before": before_fp["aggregate_sha256"],
                "source_aggregate_after": after_fp["aggregate_sha256"],
                "formal_dist_before": before_dist,
                "formal_dist_after": after_dist,
            },
        }
    console.append("[SOURCE] stable=%s aggregate=%s" % (
        results["source_stable"], before_fp["aggregate_sha256"]))
    console.append("[DIST] stable=%s" % results["formal_dist_stable"])
    cleanup_ok = results["cleanup"]["temporary_directory_removed"] and results["cleanup"]["remaining_mcp_processes"] == 0
    results["subitems"]["temporary_cleanup"] = {
        "status": "通过" if cleanup_ok else "失败",
        "summary": "临时目录已删除且无残留 MCP 子进程" if cleanup_ok else "临时目录或 MCP 子进程清理不完整",
        "commands": ["python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py"],
        "evidence": "rework121_results.json#/subitems/temporary_cleanup",
        "details": results["cleanup"],
    }

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    fingerprint_payload = {
        "aggregate_sha256_before": before_fp["aggregate_sha256"],
        "aggregate_sha256_after": after_fp["aggregate_sha256"],
        "stable": before_fp == after_fp,
        "file_count": before_fp["file_count"],
        "files_before": before_fp["files"],
        "files_after": after_fp["files"],
    }
    evidence_text = json.dumps(results, ensure_ascii=False) + "\n" + json.dumps(fingerprint_payload, ensure_ascii=False)
    findings = privacy_findings(evidence_text)
    write_json(EVIDENCE / "source_fingerprint.json", fingerprint_payload)
    results["subitems"]["evidence_privacy"] = {
        "status": "通过" if not findings else "失败",
        "summary": "脱敏证据未发现私有绝对路径/UNC/file URL" if not findings else "脱敏证据发现绝对路径模式：%r" % findings,
        "commands": ["python -X utf8 research/audit/agent_p1_p2/rework_1.2.1/scripts/run_rework_checks.py"],
        "evidence": "rework121_results.json#/subitems/evidence_privacy",
        "details": {"findings": findings},
    }
    console.append("[PRIVACY] findings=%d" % len(findings))
    results["finished_at"] = now_iso()
    results["overall_status"] = "通过" if all(
        item["status"] == "通过" for item in results["subitems"].values()
    ) else "待返工/复验"
    write_json(EVIDENCE / "rework121_results.json", results)
    (EVIDENCE / "rework121_report.md").write_text(make_report(results), encoding="utf-8")
    (EVIDENCE / "rework121_console.txt").write_text(
        sanitize("\n".join(console) + "\n", root=ROOT), encoding="utf-8")
    print("R03 overall=%s source_stable=%s dist_stable=%s" % (
        results["overall_status"], results["source_stable"], results["formal_dist_stable"]))
    for name, item in results["subitems"].items():
        print("%s: %s" % (name, item["status"]))
    print("evidence=research/audit/agent_p1_p2/rework_1.2.1/migration/rework121_results.json")
    return 0 if results["overall_status"] == "通过" else 1


if __name__ == "__main__":
    raise SystemExit(main())
