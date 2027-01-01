#!/usr/bin/env python3
"""FQ-AGENT-001 P0 delivery tests (A01-A16).

Run from anywhere:
    python -X utf8 tests/test_agent_delivery.py

The suite covers the packaging/reproducibility contract, self-contained
standard MCP package, compatibility CLI Skill package, shared bookshelf/TXT
directory rules, overwrite/failure branches, and the live A07-A09 MCP flows.
Real DSH host, browser, migration and final archive checks are recorded in
``docs/AGENT_DELIVERY_REPORT.md`` and ``research/audit/agent_delivery/``.

Tests never print raw search_id/passback, device data, cookies, review text or
novel text.  They use temporary directories for every write test.
"""
from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
DIST = ROOT / "dist"
STANDARD_ZIP = "fanqie-agent.zip"
COMPAT_ZIP = "fanqie-cli-skill.zip"
STANDARD_MANIFEST = "fanqie-agent.manifest.json"
COMPAT_MANIFEST = "fanqie-cli-skill.manifest.json"
BOOK_ID = "7297316760233970688"
SHORT_BOOK = "7350599113370520638"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fanqie_api as F  # noqa: E402
import fanqie_cli  # noqa: E402
import fanqie_mcp as MCP  # noqa: E402
import fanqie_paths as FP  # noqa: E402
import official_api as OA  # noqa: E402
import web_server as WEB  # noqa: E402
from bookshelf_store import BookshelfStore  # noqa: E402


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def clean_env(extra=None):
    env = dict(os.environ)
    for key in list(env):
        if key.startswith("FANQIE_") or key in ("PYTHONPATH", "PYTHONSTARTUP"):
            env.pop(key, None)
    env["PYTHONIOENCODING"] = "utf-8"
    if extra:
        env.update({k: str(v) for k, v in extra.items()})
    return env


@contextlib.contextmanager
def env_ctx(**changes):
    old = {key: os.environ.get(key) for key in changes}
    try:
        for key, value in changes.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = str(value)
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def run(cmd, *, cwd=None, env=None, timeout=180, input_text=None):
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, input=input_text)


def ensure_dist():
    if not (DIST / STANDARD_ZIP).is_file():
        result = run([PY, "-X", "utf8", str(ROOT / "tools" / "build_agent_packages.py")],
                     cwd=ROOT)
        if result.returncode != 0:
            raise AssertionError("构建失败：%s %s" % (result.stdout, result.stderr))


def extract(zip_name: str, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(DIST / zip_name) as zf:
        root = dest.resolve()
        for name in zf.namelist():
            target = (dest / name).resolve()
            target.relative_to(root)
        zf.extractall(dest)
    return dest


def standard_package(dest: Path) -> Path:
    return extract(STANDARD_ZIP, dest) / "fanqie-agent"


def compat_package(dest: Path) -> Path:
    return extract(COMPAT_ZIP, dest)


def load_cfg_args(pkg_root: Path):
    cfg = json.loads((pkg_root / ".mcp.json").read_text(encoding="utf-8"))
    srv = cfg["mcpServers"]["fanqie"]
    if srv.get("command") != "python":
        raise AssertionError("cfg command must be python")
    return list(srv.get("args") or [])


class McpProc:
    """Small stdio MCP client that asserts stdout is pure JSON-RPC lines."""

    def __init__(self, argv, *, cwd, env, timeout=90):
        self.argv = [str(a) for a in argv]
        self.cwd = str(cwd)
        self.proc = subprocess.Popen(
            self.argv, cwd=self.cwd, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", bufsize=1)
        self._next_id = 0
        self.stdout_lines = []

    def send(self, message):
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def notify(self, method, params=None):
        self.send({"jsonrpc": "2.0", "method": method,
                   "params": params if params is not None else {}})

    def request(self, method, params=None, timeout=90):
        self._next_id += 1
        rid = self._next_id
        self.send({"jsonrpc": "2.0", "id": rid, "method": method,
                   "params": params if params is not None else {}})
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        if not line:
            err = self.stderr_text()
            raise AssertionError("MCP 提前关闭（%s）：%s" % (method, err[-2000:]))
        self.stdout_lines.append(line)
        try:
            response = json.loads(line)
        except ValueError as exc:
            raise AssertionError("stdout 出现非 JSON-RPC 内容：%r (%s)" % (line[:300], exc))
        if response.get("id") != rid:
            raise AssertionError("响应 id 不匹配：%s" % response.get("id"))
        return response

    def initialize(self, version="2025-11-25"):
        response = self.request("initialize", {
            "protocolVersion": version, "capabilities": {},
            "clientInfo": {"name": "fanqie-delivery-test", "version": "1.0"},
        })
        self.protocol_version = response["result"].get("protocolVersion")
        self.server_info = response["result"].get("serverInfo") or {}
        self.notify("notifications/initialized")
        return response

    def list_tools(self):
        return self.request("tools/list", {})["result"]["tools"]

    def tool(self, name, arguments=None):
        result = self.request("tools/call", {
            "name": name, "arguments": arguments or {}})["result"]
        if result.get("isError"):
            raise AssertionError("工具 %s 返回 isError：%s" % (
                name, (result.get("content") or [{}])[0].get("text")))
        content = result.get("content") or []
        if not content:
            raise AssertionError("工具 %s 没有 content" % name)
        return json.loads(content[0]["text"])

    def tool_result(self, name, arguments=None):
        return self.request("tools/call", {
            "name": name, "arguments": arguments or {}})["result"]

    def stderr_text(self):
        if self.proc.stderr is None:
            return ""
        try:
            return self.proc.stderr.read() if self.proc.poll() is not None else ""
        except Exception:
            return ""

    def close(self):
        if self.proc.poll() is None:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        stderr = ""
        try:
            if self.proc.stderr:
                stderr = self.proc.stderr.read()
        except Exception:
            pass
        if self.proc.stdout:
            self.proc.stdout.close()
        if self.proc.stderr:
            self.proc.stderr.close()
        return stderr

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


def start_source_mcp(cwd=None, env=None):
    return McpProc([PY, "-X", "utf8", "fanqie_mcp.py"], cwd=cwd or ROOT,
                   env=env or clean_env())


def start_package_mcp(pkg_root: Path, env=None):
    return McpProc([PY] + load_cfg_args(pkg_root), cwd=pkg_root,
                   env=env or clean_env())


def clean_bundle_copy(dest: Path) -> Path:
    """Copy only whether package.json ``files`` whitelist contains (clean DSH install)."""
    bundle = ROOT / "dsh-bundle" / "fanqie-mcp"
    pkg = json.loads((bundle / "package.json").read_text(encoding="utf-8"))
    dest.mkdir(parents=True, exist_ok=True)
    for entry in pkg.get("files") or []:
        matches = list(bundle.glob(entry)) if any(ch in entry for ch in "*?[") else [bundle / entry]
        for src in matches:
            if not src.exists():
                continue
            rel = src.relative_to(bundle)
            target = dest / rel
            if src.is_dir():
                shutil.copytree(src, target, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns(".cache", "__pycache__",
                                                              "bookshelf", "downloads"))
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
    shutil.copy2(bundle / "package.json", dest / "package.json")
    return dest


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def http_json(base, path, params=None, method="GET", body=None, timeout=60):
    url = base + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def wait_health(base, proc, timeout=45):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        if proc.poll() is not None:
            raise AssertionError("Web 服务提前退出")
        try:
            status, payload = http_json(base, "/api/health", timeout=5)
            if status == 200 and payload.get("ok"):
                return payload
        except Exception as exc:
            last = exc
            time.sleep(0.4)
    raise AssertionError("Web 服务启动超时：%s" % last)


def make_store_fixture(root: Path, book_id=SHORT_BOOK, title="本地夹具书"):
    store = BookshelfStore(root)
    book = {"book_id": book_id, "title": title, "author": "夹具作者",
            "category": "都市", "status": "完结", "score": 8.8,
            "word_count": 1234, "word_count_text": "1.2千字"}
    entry = store.snapshot_book(book, raw={"fixture": True}, source="fixture")
    return store, entry


def make_book(book_id=SHORT_BOOK, title="下载哨兵书"):
    book = OA.Book(book_id, title, "夹具作者")
    book.chapters = [(1, "第1章 开始", ["第一段正文。", "第二段正文。"])]
    book.missing = []
    return book


class FakeOfficial:
    def __init__(self, book=None, error=None):
        self.book = book or make_book()
        self.error = error
        self.delay = 0
        self.calls = []

    def fetch_book(self, book_id, range_start=None, range_end=None, on_progress=None,
                   should_cancel=None):
        self.calls.append(book_id)
        if self.error:
            raise self.error
        return self.book


ORIGINAL_FANQIE_CLIENT = F.FanqieClient


def production_download_client(book=None, error=None):
    """Real FanqieClient.download_book with only the network fetcher replaced."""
    client = ORIGINAL_FANQIE_CLIENT.__new__(ORIGINAL_FANQIE_CLIENT)
    client.device = lambda: {}
    client.delay = 0
    client.official = FakeOfficial(book=book, error=error)
    return client


def mcp_tool_result(name, arguments):
    """In-process call through the real tools/call error layering."""
    return MCP._handle_tools_call({"name": name, "arguments": arguments})


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------


class AgentDeliveryTests(unittest.TestCase):
    maxDiff = None

    def test_A01_reproducible_build_with_caches_present(self):
        ensure_dist()
        watched = []
        for rel in (".cache", "bookshelf", "downloads", "dsh-bundle/fanqie-mcp/.cache",
                    "dsh-bundle/fanqie-mcp/bookshelf", "skills/fanqie-novel-api/scripts"):
            p = ROOT / rel
            if p.exists():
                for f in sorted(p.rglob("*")):
                    if f.is_file():
                        watched.append((str(f.relative_to(ROOT)), f.stat().st_size, sha256(f)))
        before = list(watched)
        build_script = ROOT / "tools" / "build_agent_packages.py"
        r1 = run([PY, "-X", "utf8", str(build_script)], cwd=ROOT)
        self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
        snap1 = {name: (DIST / name).read_bytes() for name in (
            STANDARD_ZIP, COMPAT_ZIP, STANDARD_MANIFEST, COMPAT_MANIFEST, "SHA256SUMS.txt")}
        r2 = run([PY, "-X", "utf8", str(build_script)], cwd=ROOT)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        snap2 = {name: (DIST / name).read_bytes() for name in snap1}
        # Members, contents, manifests and final archive bytes are all identical.
        self.assertEqual(snap1, snap2, "连续两次构建不是字节级可复现")
        after = []
        for rel in (".cache", "bookshelf", "downloads", "dsh-bundle/fanqie-mcp/.cache",
                    "dsh-bundle/fanqie-mcp/bookshelf", "skills/fanqie-novel-api/scripts"):
            p = ROOT / rel
            if p.exists():
                for f in sorted(p.rglob("*")):
                    if f.is_file():
                        after.append((str(f.relative_to(ROOT)), f.stat().st_size, sha256(f)))
        # Scripts copy is a generated sync target; user data/caches must be untouched.
        watched_after = [x for x in after if not x[0].startswith("skills/fanqie-novel-api/scripts")]
        self.assertEqual(before, watched_after, "构建改动了缓存或用户数据")
        # Both archives exclude runtime data.
        for name in (STANDARD_ZIP, COMPAT_ZIP):
            with zipfile.ZipFile(DIST / name) as zf:
                for member in zf.namelist():
                    self.assertNotRegex(member, r"(^|/)(\.cache|__pycache__|bookshelf|downloads|snapshots)(/|$)")
                    self.assertNotIn("device.json", member)
        from tools.build_agent_packages import _check_dsh_and_sources
        probe = ROOT / "dsh-bundle" / "fanqie-mcp" / ".cache" / "agent_delivery_probe.tmp"
        created_cache = not probe.parent.exists()
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_text("synthetic runtime-data probe", encoding="utf-8")
        try:
            errors = _check_dsh_and_sources(ROOT, "0.6.0")
            self.assertTrue(any("agent_delivery_probe.tmp" in error for error in errors),
                            "bundle 实际目录中的运行数据未被只读检查识别")
        finally:
            probe.unlink(missing_ok=True)
            if created_cache:
                try:
                    probe.parent.rmdir()
                except OSError:
                    pass
        print("[A01] 两次构建字节一致；%d 个缓存/用户数据文件未变；生成 ZIP 无运行数据；bundle 运行数据探针被拒绝" %
              len(watched_after))

    def _make_tampered_copy(self, tmp: Path, label: str):
        target = tmp / label
        shutil.copytree(DIST, target)
        return target

    def _mutate_zip(self, path: Path, *, remove=None, tamper=None, add=None,
                    refresh_manifest=False):
        with zipfile.ZipFile(path) as zf:
            members = {info.filename: zf.read(info) for info in zf.infolist()}
        if remove:
            members.pop(remove, None)
        if tamper:
            name, data = tamper
            members[name] = data
        if add:
            for name, data in add.items():
                members[name] = data
        if refresh_manifest:
            # Make the modified manifest self-consistent; whitelist/source checks must still fail.
            manifest_name = (next(n for n in members if n.endswith("/manifest.json"))
                             if any(n.startswith("fanqie-agent/") for n in members)
                             else "manifest.json")
            manifest = json.loads(members[manifest_name].decode("utf-8"))
            files = {k: v for k, v in members.items()
                     if k != manifest_name and manifest.get("root", ".") in (".", "")}
            prefix = "" if manifest.get("root", ".") in (".", "") else manifest["root"] + "/"
            files = {k[len(prefix):]: v for k, v in members.items()
                     if k != manifest_name and k.startswith(prefix)}
            entries = [{"path": k, "bytes": len(v),
                        "sha256": hashlib.sha256(v).hexdigest()}
                       for k, v in sorted(files.items())]
            manifest["files"] = entries
            manifest["file_count"] = len(entries)
            members[manifest_name] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        tmp = path.with_suffix(".rebuild.zip")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            for name in sorted(members):
                zf.writestr(name, members[name])
        os.replace(tmp, path)

    def test_A02_check_rejects_tampering_and_keeps_formal_dist(self):
        ensure_dist()
        before = {p.name: sha256(p) for p in DIST.iterdir() if p.is_file()}
        script = ROOT / "tools" / "build_agent_packages.py"
        with tempfile.TemporaryDirectory(prefix="fanqie_tamper_") as tmp:
            tmp_path = Path(tmp)
            cases = []
            c1 = self._make_tampered_copy(tmp_path, "missing_core")
            self._mutate_zip(c1 / STANDARD_ZIP,
                             remove="fanqie-agent/mcp/bookshelf_store.py")
            cases.append(("missing_core", c1, "bookshelf_store.py"))

            c2 = self._make_tampered_copy(tmp_path, "tampered_core")
            old = None
            with zipfile.ZipFile(c2 / STANDARD_ZIP) as zf:
                old = zf.read("fanqie-agent/mcp/fanqie_api.py")
            self._mutate_zip(c2 / STANDARD_ZIP,
                             tamper=("fanqie-agent/mcp/fanqie_api.py", old + b"\n# tampered\n"))
            cases.append(("tampered_core", c2, "fanqie_api.py"))

            c3 = self._make_tampered_copy(tmp_path, "fake_cache")
            self._mutate_zip(c3 / STANDARD_ZIP, add={
                "fanqie-agent/mcp/__pycache__/fanqie_mcp.cpython-314.pyc": b"fake-pyc"})
            cases.append(("fake_cache", c3, "__pycache__"))

            c4 = self._make_tampered_copy(tmp_path, "fake_cli")
            self._mutate_zip(c4 / STANDARD_ZIP, add={
                "fanqie-agent/fanqie_cli.py": b"print('fake cli')\n"})
            cases.append(("fake_cli", c4, "fanqie_cli.py"))

            c5 = self._make_tampered_copy(tmp_path, "fake_cli_manifest_rewritten")
            self._mutate_zip(c5 / STANDARD_ZIP, add={
                "fanqie-agent/fanqie_cli.py": b"print('fake cli')\n"},
                refresh_manifest=True)
            cases.append(("fake_cli_manifest_rewritten", c5, "fanqie_cli.py"))

            for label, case_dir, needle in cases:
                result = run([PY, "-X", "utf8", str(script), "--check",
                              "--dist-dir", str(case_dir)], cwd=ROOT)
                self.assertNotEqual(result.returncode, 0, "篡改用例未失败：%s" % label)
                self.assertIn(needle, result.stdout + result.stderr,
                              "错误定位缺少 %s：%s" % (needle, result.stdout[-1000:]))
                located = next((ln.strip() for ln in (result.stdout + "\n" + result.stderr).splitlines()
                                if needle in ln), "")
                print("[A02] %s -> 非零退出(%d)，定位：%s" %
                      (label, result.returncode, located[:220]))
        after = {p.name: sha256(p) for p in DIST.iterdir() if p.is_file()}
        self.assertEqual(before, after, "只读校验改动了正式制品")
        print("[A02] 5 个篡改用例全部非零退出并定位到具体文件；正式 dist 未变化")

    def test_A03_standard_package_extracted_chinese_space_self_contained(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_standard_") as tmp:
            base = Path(tmp) / "中文 空格 目录" / "解压 副本"
            pkg = standard_package(base)
            self.assertTrue((pkg / ".mcp.json").is_file())
            self.assertTrue((pkg / "skills" / "fanqie-novel" / "SKILL.md").is_file())
            unrelated = Path(tmp) / "unrelated cwd"
            unrelated.mkdir()
            # Import-origin probe: only the extracted package is on sys.path.
            probe = run([PY, "-X", "utf8", "-c",
                         "import sys,os,json;sys.path.insert(0,'mcp');"
                         "import fanqie_mcp,fanqie_api,official_api,bookshelf_store,fanqie_paths;"
                         "print(json.dumps({'root':os.getcwd(),'mcp':fanqie_mcp.__file__,"
                         "'api':fanqie_api.__file__,'paths':fanqie_paths.__file__},ensure_ascii=False))"],
                        cwd=pkg, env=clean_env())
            self.assertEqual(probe.returncode, 0, probe.stderr)
            info = json.loads(probe.stdout)
            for key in ("mcp", "api", "paths"):
                self.assertTrue(Path(info[key]).resolve().is_relative_to(pkg.resolve()), info)
            self.assertNotEqual(Path(info["mcp"]).resolve(), (ROOT / "fanqie_mcp.py").resolve())
            self.assertNotIn("fanqie_cli.py",
                             [Path(n).name for n in zipfile.ZipFile(DIST / STANDARD_ZIP).namelist()])
            proc = start_package_mcp(pkg)
            try:
                init = proc.initialize()
                self.assertEqual(init["result"]["serverInfo"]["version"], "0.6.0")
                tools = proc.list_tools()
                self.assertEqual(len(tools), 20)
                catalog = proc.tool("catalog")
                self.assertEqual(catalog["server"]["version"], "0.6.0")
                self.assertEqual(catalog["counts"]["app_ranks"], 65)
                rank = proc.tool("app_rank", {"rank": "app_recommend", "limit": 2,
                                              "pages": 1, "detail": "brief"})
                self.assertEqual(rank["source"], "app_rank")
                self.assertEqual(rank["count"], len(rank["books"]))
                self.assertGreaterEqual(len(rank["books"]), 1)
            finally:
                stderr = proc.close()
            self.assertEqual(stderr.strip(), "", "正常调用时 stderr 不应有日志：%r" % stderr[:500])
            print("[A03] 中文+空格路径解压、无关 cwd、清空 FANQIE_*/PYTHONPATH 后 stdio 初始化/20 工具/catalog/app_rank 成功；导入均来自解压副本")

    def test_A04_tool_contract_and_catalog_variants(self):
        ensure_dist()
        baseline = json.loads((ROOT / "tests" / "fixtures" / "mcp_baseline_0.2.0.json").read_text(encoding="utf-8"))
        base_tools = baseline["tools"]
        base_by_name = {t["name"]: t for t in base_tools}
        base_names = [t["name"] for t in base_tools]
        expected_changed_desc = {"local_bookshelf", "download_book", "search", "book_comments", "book_detail", "catalog", "categories", "app_category_books", "app_rank", "web_rank"}
        expected_changed_props = {
            "local_bookshelf": {"output_dir"}, "download_book": {"output_dir"},
            "app_rank": {"prepare_export"}, "web_rank": {"prepare_export"},
            "app_category_books": {"prepare_export", "new_page", "category_type", "genre_type", "gender"},
            "web_category_books": {"prepare_export"}, "recommend": {"prepare_export"},
            # book_comments.include_raw: 1.2.1 S6 description clarifies that
            # include_raw is single-page only and incompatible with pages>1
            # (no structural/schema-type change).
            "search": {"pages", "prepare_export", "selected_items", "search_source_id", "clicked_content"},
            "book_comments": {"pages", "include_raw"},
            "book_detail": {"fields"},
            "categories": {"legacy", "source", "tab", "dimension"},
        }
        expected_changed_values = {
            "categories": {"source": "app_new"},
            "app_category_books": {"new_page": True},
        }
        new_tool_names = {"export_books", "download_job", "batch_book_detail", "complete_rank", "author_works", "book_topics", "community_square", "book_circle"}
        expected_changed_schema_keys = {"book_detail": {"oneOf"}}
        source_catalog = None
        with tempfile.TemporaryDirectory(prefix="fanqie_variants_") as tmp:
            tmp_path = Path(tmp)
            pkg = standard_package(tmp_path / "standard")
            bundle = clean_bundle_copy(tmp_path / "clean_dsh_bundle")
            variants = [
                ("source", start_source_mcp()),
                ("standard", start_package_mcp(pkg)),
                ("dsh_clean", McpProc([PY, "-X", "utf8", "fanqie_mcp.py"], cwd=bundle,
                                      env=clean_env())),
            ]
            try:
                tool_sets = {}
                catalogs = {}
                rank_sigs = {}
                init_results = {}
                for label, proc in variants:
                    init = proc.initialize()
                    init_results[label] = init
                    self.assertEqual(init["result"]["serverInfo"]["version"], "0.6.0", label)
                    tools = proc.list_tools()
                    names = [t["name"] for t in tools]
                    self.assertEqual([n for n in names if n in base_by_name], base_names, label)
                    self.assertEqual(set(names) - set(base_names), new_tool_names, label)
                    tool_sets[label] = tools
                    for tool in tools:
                        if tool["name"] in new_tool_names:
                            continue
                        old = base_by_name[tool["name"]]
                        # Directory wording changed for 1.0.2; parameters,
                        # types, defaults, required and annotations stay exact.
                        changed_props = set()
                        for prop, pnew in (tool["inputSchema"].get("properties") or {}).items():
                            pold = (old["inputSchema"].get("properties") or {}).get(prop)
                            if pnew != pold:
                                changed_props.add(prop)
                                if pold is None:
                                    self.assertIn(prop, expected_changed_props.get(tool["name"], set()),
                                                  "%s %s.%s 未记录的新增参数" %
                                                  (label, tool["name"], prop))
                                else:
                                    allowed = expected_changed_values.get(tool["name"], {})
                                    if prop in allowed:
                                        self.assertEqual(pnew.get("default"), allowed[prop],
                                                         "%s %s.%s 新默认值" %
                                                         (label, tool["name"], prop))
                                    else:
                                        self.assertEqual({k: v for k, v in pnew.items()
                                                          if k != "description"},
                                                         {k: v for k, v in pold.items()
                                                          if k != "description"},
                                                         "%s %s.%s 非说明字段改变" %
                                                         (label, tool["name"], prop))
                                self.assertIn("description", pnew)
                        self.assertEqual(changed_props, expected_changed_props.get(tool["name"], set()),
                                         "%s %s 未记录的 Schema 字段变化" % (label, tool["name"]))
                        self.assertEqual(
                            {k: v for k, v in tool["inputSchema"].items()
                             if k not in {"properties"} | expected_changed_schema_keys.get(tool["name"], set())},
                            {k: v for k, v in old["inputSchema"].items() if k != "properties"},
                            "%s %s schema 顶层字段改变" % (label, tool["name"]))
                        self.assertEqual(
                            set(tool["inputSchema"]) - set(old["inputSchema"]),
                            expected_changed_schema_keys.get(tool["name"], set()),
                            "%s %s schema 顶层新增字段改变" % (label, tool["name"]))
                        self.assertEqual(tool.get("annotations"), old.get("annotations"),
                                         "%s %s annotations changed" % (label, tool["name"]))
                        if tool.get("description") != old.get("description"):
                            self.assertIn(tool["name"], expected_changed_desc,
                                          "%s 未记录的工具说明变化 %s" % (label, tool["name"]))
                    cat = proc.tool("catalog")
                    catalogs[label] = cat
                    self.assertEqual(sorted(cat.keys()),
                                     sorted(baseline["catalog_keys_sorted"] +
                                            ["book_detail_projection_fields",
                                             "batch_book_detail_defaults",
                                             "baseline", "book_circle",
                                             "community_square_tabs", "complete_ranks"]), label)
                    self.assertEqual(cat["counts"], {
                        "app_ranks": 65, "groups": 10,
                        "complete_ranks": 18, "complete_novel_ranks": 11,
                        "complete_pub_ranks": 7, "app_new_tabs": 12,
                        "search_tabs": 10, "community_square_tabs": 4,
                        "book_circle_tabs": 3,
                    }, label)
                    compact = [{"key": r["key"], "group": r["group"], "label": r["label"],
                                "algo_type": r.get("algo_type")} for r in cat["app_ranks"]]
                    self.assertEqual(compact, baseline["catalog_app_ranks"], label)
                    self.assertEqual(len({r["key"] for r in cat["app_ranks"]}), 65, label)
                    rank = proc.tool("app_rank", {"rank": "app_recommend", "limit": 2,
                                                  "pages": 1, "detail": "brief"})
                    rank_sigs[label] = {
                        "top": sorted(rank.keys()),
                        "book": sorted((rank.get("books") or [{}])[0].keys()),
                        "pagination": sorted((rank.get("pagination") or {}).keys()),
                        "source": rank.get("source"), "count": len(rank.get("books") or []),
                    }
                    if label == "source":
                        source_catalog = cat
                for label, tools in tool_sets.items():
                    normalized = [{k: v for k, v in t.items() if k != "description"}
                                  for t in tools]
                    root_normalized = [{k: v for k, v in t.items() if k != "description"}
                                       for t in tool_sets["source"]]
                    self.assertEqual(normalized, root_normalized, label)
                for label in ("standard", "dsh_clean"):
                    self.assertEqual(rank_sigs[label]["top"], rank_sigs["source"]["top"])
                    self.assertEqual(rank_sigs[label]["book"], rank_sigs["source"]["book"])
                    self.assertEqual(rank_sigs[label]["pagination"], rank_sigs["source"]["pagination"])
                    self.assertEqual(catalogs[label], source_catalog, label)
                # Authoritative catalog comparison.
                auth = F.FanqieClient.app_rank_catalog()
                auth_compact = [{"key": r["key"], "group": r["group"], "label": r["label"],
                                 "algo_type": r.get("algo_type")} for r in auth]
                got = [{"key": r["key"], "group": r["group"], "label": r["label"],
                        "algo_type": r.get("algo_type")} for r in source_catalog["app_ranks"]]
                self.assertEqual(got, auth_compact)
                self.assertEqual(len(source_catalog["app_rank_groups"]), 10)
                # Full 0.2.0 baseline catalog: version changes, plus the one
                # documented local_bookshelf wording hint for R1/R2.
                raw_baseline = json.loads((ROOT / "research" / "audit" / "agent_delivery" /
                                           "baseline" / "mcp_baseline.json").read_text(encoding="utf-8"))
                old_catalog = json.loads(raw_baseline[2]["result"]["content"][0]["text"])
                old_catalog["server"]["version"] = source_catalog["server"]["version"]
                self.assertEqual(source_catalog["book_detail_fields"],
                                 old_catalog["book_detail_fields"])
                self.assertEqual(set(source_catalog["book_detail_projection_fields"]),
                                 set(MCP.DP.ALLOWED_FIELDS))
                old_catalog["book_detail_projection_fields"] = source_catalog["book_detail_projection_fields"]
                self.assertEqual(source_catalog["batch_book_detail_defaults"],
                                 list(MCP.DP.DEFAULT_BATCH_FIELDS))
                old_catalog["batch_book_detail_defaults"] = source_catalog["batch_book_detail_defaults"]
                old_hints = old_catalog["hints"]
                new_hints = source_catalog["hints"]
                # 1.3.0 inserts three hints after old[4] (complete_rank / search filters /
                # author+topics); the 1.2.0 field-projection+batch hints and every old hint
                # remain, in order. 0.2.0 baseline 11 -> current 15.
                self.assertEqual(len(new_hints), len(old_hints) + 4)
                self.assertEqual(new_hints[:5], old_hints[:5])
                self.assertIn("complete_rank", new_hints[5])
                self.assertIn("selected_items", new_hints[6])
                self.assertIn("author_works", new_hints[7])
                self.assertIn("book_topics", new_hints[7])
                self.assertEqual(new_hints[8], old_hints[5])
                self.assertTrue(new_hints[9].startswith(old_hints[6]))
                self.assertIn("指定 fields", new_hints[9])
                self.assertIn("batch_book_detail", new_hints[10])
                self.assertEqual(new_hints[11], old_hints[7])
                self.assertEqual(new_hints[12], old_hints[8])
                self.assertTrue(new_hints[13].startswith("local_bookshelf"))
                self.assertIn("last_success", new_hints[13])
                self.assertEqual(new_hints[14], old_hints[10])
                old_catalog["hints"] = new_hints
                self.assertEqual(source_catalog, old_catalog,
                                 "0.2.0 基线 catalog 除版本与已记录 P0/P1/P2 扩展外发生变化")
                self.assertEqual(raw_baseline[0]["result"].get("instructions"),
                                 init_results["source"]["result"].get("instructions"))
                self.assertEqual(raw_baseline[0]["result"].get("capabilities"),
                                 {"tools": {"listChanged": False}})
            finally:
                for _, proc in variants:
                    proc.close()
        print("[A04] source/标准包/DSH 干净副本工具契约一致；18 工具；10 组/65 唯一 key；目录与返回结构一致")

    def test_A05_error_layering_and_stdout_clean(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_errors_") as tmp:
            pkg = standard_package(Path(tmp))
            proc = start_package_mcp(pkg)
            try:
                proc.initialize()
                r1 = proc.request("no/such/method", {})
                self.assertIn("error", r1)
                self.assertEqual(r1["error"].get("code"), -32601)
                r2 = proc.request("tools/call", {"name": "does_not_exist", "arguments": {}})
                self.assertIn("error", r2)
                self.assertEqual(r2["error"].get("code"), -32602)
                r3 = proc.tool_result("app_rank", {"rank": "app_recommend", "pages": 11})
                self.assertTrue(r3.get("isError"), r3)
                self.assertIn("pages", r3.get("content", [{}])[0].get("text", ""))
                r4 = proc.tool_result("app_rank", {"rank": "no_such_rank_xyz"})
                self.assertTrue(r4.get("isError"), r4)
                cat = proc.tool("catalog")
                self.assertEqual(cat["server"]["version"], "0.6.0")
                self.assertEqual(proc.request("ping", {})["result"], {})
                self.assertTrue(all(line.lstrip().startswith("{") for line in proc.stdout_lines))
            finally:
                stderr = proc.close()
            self.assertEqual(stderr.strip(), "", "stderr 不应有正常日志：%r" % stderr[:300])
        print("[A05] 未知 method/工具/非法 pages/未知 rank 后进程仍活、catalog 可调用；stdout 无日志污染")

    def test_A06_standard_skill_contract(self):
        ensure_dist()
        skill_dir = ROOT / "skills" / "fanqie-novel"
        files = [p.relative_to(skill_dir).as_posix() for p in skill_dir.rglob("*") if p.is_file()]
        self.assertEqual(files, ["SKILL.md"])
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^name:\s*fanqie-novel\s*$")
        self.assertRegex(text, r"(?m)^disable-model-invocation:\s*false\s*$")
        self.assertIn("MCP", text.split("---", 2)[1])
        for needle in ("catalog", "limit=30", "session_id", "search_id", "passback",
                       "app_new", "new_page", "next_cursor", "score_count", "comment_count",
                       "latest", "null", "overwrite", "save_offline", "FANQIE_DOWNLOAD_DIR",
                       "snapshot_id", "format", "filename", "allow_partial",
                       "FANQIE_EXPORT_DIR", "FANQIE_JOB_DIR", "1000", "4 MiB",
                       "跨榜去重", "比较热门与最新书评", "结束条件", "找不到归属于"):
            self.assertIn(needle, text, "标准 Skill 缺少要点：%s" % needle)
        for banned in ("scripts/", "fanqie_cli.py", "python -X utf8", "fanqie-novel-api",
                       "export_books(query_snapshot", "query_snapshot=", "filename_stem=",
                       "5000 条", "mode(prepare_export/export)"):
            self.assertNotIn(banned, text, "标准 Skill 不应包含 CLI/备用路径或旧导出合同：%s" % banned)
        with zipfile.ZipFile(DIST / STANDARD_ZIP) as zf:
            names = zf.namelist()
            self.assertIn("fanqie-agent/skills/fanqie-novel/SKILL.md", names)
            self.assertFalse(any("/scripts/" in n or n.endswith("fanqie_cli.py") for n in names))
            self.assertEqual(zf.read("fanqie-agent/skills/fanqie-novel/SKILL.md").decode("utf-8"), text)
        compat = (ROOT / "skills" / "fanqie-novel-api" / "SKILL.md").read_text(encoding="utf-8")
        head = compat.split("---", 2)[1]
        self.assertIn("ONLY when fanqie MCP tools are unavailable", head)
        self.assertIn("不要运行本 CLI 自检", compat)
        print("[A06] 标准 Skill 目录仅 1 个文件；无 CLI/脚本；要点齐全；兼容 Skill 已限定无 MCP/明确 CLI 场景")

    def test_A07_catalog_and_app_rank_pagination_live(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_rank_") as tmp:
            pkg = standard_package(Path(tmp))
            proc = start_package_mcp(pkg)
            try:
                proc.initialize()
                cat = proc.tool("catalog")
                ranks = cat["app_ranks"]
                self.assertEqual(len(ranks), 65)
                self.assertEqual(len({r["key"] for r in ranks}), 65)
                self.assertEqual(cat["counts"]["groups"], 10)
                # Fresh anonymous device: the first app_recommend request initializes the
                # dynamic feed; an offset=30 request issued immediately after that first
                # response can replay part of the cold-start list. Warm once (as the App's
                # initial page load does) before measuring the next_offset+session_id contract.
                proc.tool("app_rank", {"rank": "app_recommend", "limit": 30,
                                       "pages": 1, "offset": 0, "detail": "brief"})
                first = proc.tool("app_rank", {"rank": "app_recommend", "limit": 30,
                                               "pages": 1, "offset": 0, "detail": "brief"})
                self.assertEqual(first["source"], "app_rank")
                self.assertEqual((first.get("rank") or {}).get("key"), "app_recommend")
                ids1 = [b["book_id"] for b in first["books"]]
                self.assertGreaterEqual(len(ids1), 1)
                self.assertEqual(first["count"], len(ids1))
                pag = first["pagination"]
                self.assertIn("next_offset", pag)
                second = proc.tool("app_rank", {
                    "rank": "app_recommend", "limit": 30, "offset": pag["next_offset"],
                    "session_id": pag.get("session_id"), "detail": "brief"})
                self.assertEqual((second.get("rank") or {}).get("key"), "app_recommend")
                ids2 = [b["book_id"] for b in second["books"]]
                self.assertGreaterEqual(len(ids2), 1)
                overlap = set(ids1) & set(ids2)
                self.assertEqual(overlap, set(), "连续翻页出现重复 book_id")
            finally:
                proc.close()
        print("[A07] catalog 10 组/65 唯一 key；app_recommend 两页 30+30 实收=%d/%d，去重后交集=0" %
              (len(ids1), len(ids2)))

    def test_A08_search_pagination_and_new_category_live(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_search_") as tmp:
            pkg = standard_package(Path(tmp))
            proc = start_package_mcp(pkg)
            try:
                proc.initialize()
                first = proc.tool("search", {"query": "斗破", "mode": "books",
                                              "offset": 0, "detail": "brief"})
                ids1 = [b["book_id"] for b in first["books"]]
                self.assertGreaterEqual(len(ids1), 1)
                self.assertTrue(first.get("search_id"), "首页缺少 search_id")
                self.assertTrue(first.get("passback"), "首页缺少 passback")
                next_offset = first.get("next_offset")
                self.assertIsNotNone(next_offset)
                second = proc.tool("search", {
                    "query": "斗破", "mode": "books", "offset": next_offset,
                    "search_id": first["search_id"], "passback": first["passback"],
                    "detail": "brief"})
                ids2 = [b["book_id"] for b in second["books"]]
                self.assertGreaterEqual(len(ids2), 1)
                self.assertEqual(set(ids1) & set(ids2), set(), "携带三参数后仍重复第一页")
                # New App category atoms -> landing page.
                cats = proc.tool("categories", {"source": "app_new", "tab": "女生",
                                                 "dimension": "口碑"})
                atoms = []
                for dim in cats.get("dimensions") or []:
                    atoms.extend(dim.get("atoms") or [])
                atom = next((a for a in atoms if a.get("category_id")
                             and a.get("category_type") is not None
                             and a.get("selected_items") is not None), None)
                self.assertIsNotNone(atom, "没有找到可用于落地页的新分类原子")
                args = {"new_page": True, "category": atom["category_id"],
                        "gender": "neutral",
                        "category_type": atom.get("category_type")
                        or (cats.get("selected_tab") or {}).get("new_category_type"),
                        "selected_items": atom.get("selected_items"),
                        "selected_item_from_front_page": atom.get("selected_item_from_front_page"),
                        "limit": 2, "detail": "brief"}
                page = proc.tool("app_category_books", args)
                self.assertEqual(page.get("mode"), "new_715")
                self.assertLessEqual(len(page.get("books") or []), 2)
                self.assertGreaterEqual(len(page.get("books") or []), 1)
            finally:
                proc.close()
        print("[A08] 搜索两页 10+%d 条无交集（offset+search_id+passback）；app_new 维度→原子→new_715 落地页 %d 本" %
              (len(ids2), len(page.get("books") or [])))

    def test_A09_detail_reviews_metrics_and_null_latest_live(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_reviews_") as tmp:
            pkg = standard_package(Path(tmp))
            proc = start_package_mcp(pkg)
            try:
                proc.initialize()
                detail = proc.tool("book_detail", {"book_id": BOOK_ID})["book"]
                self.assertIsNotNone(detail.get("score"))
                self.assertGreater(float(detail["score"]), 0)
                self.assertIsInstance(detail.get("score_count"), int)
                self.assertGreater(detail["score_count"], 0)
                self.assertIsInstance(detail.get("comment_count"), int)
                self.assertGreater(detail["comment_count"], 0)
                smart = proc.tool("book_comments", {"book_id": BOOK_ID, "sort": "smart",
                                                     "count": 10})
                self.assertTrue(smart.get("stats_available"))
                self.assertEqual(smart.get("score_count"), detail["score_count"])
                self.assertEqual(smart.get("comment_count"), smart.get("total"))
                self.assertEqual(len(smart.get("comments") or []), 10)
                self.assertTrue(smart.get("has_more"))
                self.assertTrue(smart.get("next_cursor"))
                page2 = proc.tool("book_comments", {"book_id": BOOK_ID, "sort": "smart",
                                                     "count": 10,
                                                     "cursor": smart["next_cursor"]})
                ids1 = {c["comment_id"] for c in smart["comments"]}
                ids2 = {c["comment_id"] for c in page2["comments"]}
                self.assertGreaterEqual(len(ids2), 1)
                self.assertEqual(ids1 & ids2, set(), "书评游标翻页重复")
                latest = proc.tool("book_comments", {"book_id": BOOK_ID, "sort": "latest",
                                                      "count": 10})
                self.assertIs(latest.get("stats_available"), False)
                self.assertIsNone(latest.get("score_count"), "latest 缺失统计必须为 null 而非 0")
                self.assertIsNone(latest.get("comment_count"), "latest 缺失统计必须为 null 而非 0")
                self.assertEqual(len(latest.get("comments") or []), 10)
                times = [c.get("created_ts") for c in latest["comments"] if c.get("created_ts")]
                self.assertEqual(times, sorted(times, reverse=True))
            finally:
                proc.close()
        print("[A09] score=%s score_count=%s comment_count=%s；smart 10 条+续页 %d 条无交集；latest 10 条 stats=null" %
              (detail.get("score"), detail.get("score_count"), detail.get("comment_count"),
               len(ids2)))

    def test_A10_compat_cli_package_clean_env_json_csv_input_json(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_compat_") as tmp:
            tmp_path = Path(tmp)
            comp = compat_package(tmp_path / "中文 解压")
            skill = comp / "fanqie-novel-api"
            script = skill / "scripts" / "fanqie.py"
            self.assertTrue((skill / "SKILL.md").is_file())
            self.assertTrue(script.is_file())
            env = clean_env()
            r_help = run([PY, "-X", "utf8", str(script), "--help"], cwd=tmp_path, env=env)
            self.assertEqual(r_help.returncode, 0, r_help.stderr)
            self.assertIn("download", r_help.stdout)
            self.assertIn("search", r_help.stdout)
            r_ranks = run([PY, "-X", "utf8", str(script), "ranks"], cwd=tmp_path, env=env)
            self.assertEqual(r_ranks.returncode, 0, r_ranks.stderr)
            self.assertIn("app_recommend", r_ranks.stdout)
            out_json = tmp_path / "out" / "rank.json"
            r_json = run([PY, "-X", "utf8", str(script), "rank", "--source", "app",
                          "--rank", "app_recommend", "--limit", "3", "--pages", "1",
                          "--format", "json", "--out", str(out_json)],
                         cwd=tmp_path, env=env)
            self.assertEqual(r_json.returncode, 0, r_json.stderr)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(payload["rank"]["key"], "app_recommend")
            self.assertEqual(len(payload["books"]), 3)
            out_csv = tmp_path / "out" / "rank.csv"
            r_csv = run([PY, "-X", "utf8", str(script), "rank", "--source", "app",
                         "--rank", "app_recommend", "--limit", "3", "--pages", "1",
                         "--format", "csv", "--out", str(out_csv)],
                        cwd=tmp_path, env=env)
            self.assertEqual(r_csv.returncode, 0, r_csv.stderr)
            lines = [l for l in out_csv.read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertGreaterEqual(len(lines), 4)
            self.assertIn("book_id", lines[0])
            # Multi-page search in the extracted CLI.
            out_search = tmp_path / "out" / "search.json"
            r_search = run([PY, "-X", "utf8", str(script), "search", "斗破",
                            "--pages", "2", "--limit", "20", "--format", "json",
                            "--out", str(out_search)], cwd=tmp_path, env=env)
            self.assertEqual(r_search.returncode, 0, r_search.stderr)
            search = json.loads(out_search.read_text(encoding="utf-8"))
            self.assertGreaterEqual(search.get("pages_fetched", 0), 2)
            self.assertGreaterEqual(len(search.get("books") or []), 1)
            # The multi-page search export feeds the same extractor used by --input-json.
            extract_code = ("import sys,json;sys.path.insert(0,sys.argv[1]);import fanqie_cli;"
                            "d=json.load(open(sys.argv[2],encoding='utf-8'));"
                            "o=[];fanqie_cli.collect_book_ids(d,o,set());print(len(o))")
            r_extract = run([PY, "-X", "utf8", "-c", extract_code,
                             str(skill / "scripts"), str(out_search)], cwd=tmp_path, env=env)
            self.assertEqual(r_extract.returncode, 0, r_extract.stderr)
            self.assertGreaterEqual(int(r_extract.stdout.strip()),
                                    len(search.get("books") or []),
                                    "多页搜索 JSON 的书号没有被 --input-json 提取器识别")
            # --input-json extraction + one short real chapter using the fixed fixture.
            fixture = {"books": [
                {"book_id": SHORT_BOOK, "title": "固定夹具"},
                {"bookId": BOOK_ID, "book_name": "另一个固定夹具"}]}
            fixture_path = tmp_path / "fixture.json"
            fixture_path.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
            dl_dir = tmp_path / "dl-out"
            r_dl = run([PY, "-X", "utf8", str(script), "download", "--input-json",
                        str(fixture_path), "--out", str(dl_dir), "--limit", "1",
                        "--start", "1", "--end", "1", "--delay", "0.2"],
                       cwd=tmp_path, env=env, timeout=240)
            self.assertEqual(r_dl.returncode, 0, r_dl.stdout[-1000:] + r_dl.stderr[-1000:])
            txts = list(dl_dir.glob("*" + SHORT_BOOK + "*.txt"))
            self.assertEqual(len(txts), 1, "input-json 书号提取未能下载短夹具书")
            self.assertIn("第1章", txts[0].read_text(encoding="utf-8", errors="replace"))
            self.assertIn("1/1", r_dl.stderr)
        print("[A10] 兼容包干净环境 --help/ranks、JSON+CSV 落盘、搜索 pages=2、--input-json 提取并下载 1 章成功")

    def test_A11_shared_bookshelf_cli_mcp_web_sequence(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_shared_") as tmp:
            tmp_path = Path(tmp)
            shared = tmp_path / "shared shelf 数据"
            downloads = tmp_path / "shared downloads"
            cwds = {name: tmp_path / ("cwd " + name) for name in ("cli", "mcp", "web")}
            for c in cwds.values():
                c.mkdir()
            env = clean_env({"FANQIE_BOOKSHELF_DIR": str(shared),
                             "FANQIE_DOWNLOAD_DIR": str(downloads)})
            # CLI adds (live anonymous detail snapshot).
            r_add = run([PY, "-X", "utf8", str(ROOT / "fanqie_cli.py"), "shelf", "add",
                         SHORT_BOOK, "--json"], cwd=cwds["cli"], env=env)
            self.assertEqual(r_add.returncode, 0, r_add.stdout + r_add.stderr)
            entry = json.loads(r_add.stdout)
            self.assertEqual(entry["book_id"], SHORT_BOOK)
            self.assertTrue(entry.get("title"))
            self.assertTrue((shared / "shelf.json").is_file())
            self.assertTrue((shared / "snapshots" / (SHORT_BOOK + ".json")).is_file())
            # MCP process from a different cwd sees it.
            proc = McpProc([PY, "-X", "utf8", str(ROOT / "fanqie_mcp.py")],
                           cwd=cwds["mcp"], env=env)
            try:
                proc.initialize()
                listed = proc.tool("local_bookshelf", {"action": "list"})
                self.assertEqual(listed["count"], 1)
                self.assertEqual(listed["books"][0]["book_id"], SHORT_BOOK)
                detail = proc.tool("local_bookshelf", {"action": "get", "book_id": SHORT_BOOK})
                self.assertEqual(detail["source"], "local_bookshelf_snapshot")
                self.assertEqual(detail["book"]["title"], entry["title"])
                # Mark an existing TXT as linked (fixture) to test retention on removal.
                store = BookshelfStore(shared)
                downloads.mkdir(parents=True, exist_ok=True)
                sentinel = downloads / ("保留 " + SHORT_BOOK + ".txt")
                sentinel.write_text("保留的离线 TXT 夹具", encoding="utf-8")
                store.mark_offline_done(SHORT_BOOK, str(sentinel), {"chapters": 1})
                # Web server from the third cwd, env only (no --bookshelf/--downloads).
                port = free_port()
                base = "http://127.0.0.1:%d" % port
                log_path = tmp_path / "web.log"
                with log_path.open("wb") as log:
                    web = subprocess.Popen(
                        [PY, "-X", "utf8", str(ROOT / "web_server.py"), "--port", str(port)],
                        cwd=cwds["web"], env=env, stdout=log, stderr=log)
                try:
                    wait_health(base, web)
                    _, listed_web = http_json(base, "/api/bookshelf")
                    self.assertEqual(listed_web["count"], 1)
                    self.assertEqual(listed_web["books"][0]["book_id"], SHORT_BOOK)
                    _, detail_web = http_json(base, "/api/bookshelf/" + SHORT_BOOK)
                    self.assertEqual(detail_web["book"]["title"], entry["title"])
                    self.assertEqual(detail_web["entry"]["offline"]["status"], "ready")
                    # CLI removes; index & snapshot cleaned, TXT kept.
                    r_remove = run([PY, "-X", "utf8", str(ROOT / "fanqie_cli.py"),
                                    "shelf", "remove", SHORT_BOOK], cwd=cwds["cli"], env=env)
                    self.assertEqual(r_remove.returncode, 0, r_remove.stdout + r_remove.stderr)
                    self.assertFalse((shared / "snapshots" / (SHORT_BOOK + ".json")).exists())
                    self.assertTrue(sentinel.is_file())
                    self.assertEqual(sentinel.read_text(encoding="utf-8"), "保留的离线 TXT 夹具")
                    _, after_web = http_json(base, "/api/bookshelf")
                    self.assertEqual(after_web["books"], [])
                    listed_after = proc.tool("local_bookshelf", {"action": "list"})
                    self.assertEqual(listed_after["count"], 0)
                    missing = proc.tool_result("local_bookshelf", {"action": "get", "book_id": SHORT_BOOK})
                    self.assertTrue(missing.get("isError"))
                finally:
                    web.terminate()
                    try:
                        web.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        web.kill()
                        web.wait(timeout=5)
            finally:
                proc.close()
            # Restart: new processes still see the shared empty shelf.
            proc2 = McpProc([PY, "-X", "utf8", str(ROOT / "fanqie_mcp.py")],
                            cwd=cwds["mcp"], env=env)
            try:
                proc2.initialize()
                self.assertEqual(proc2.tool("local_bookshelf", {"action": "list"})["count"], 0)
            finally:
                proc2.close()
            r_cli2 = run([PY, "-X", "utf8", str(ROOT / "fanqie_cli.py"), "shelf", "list",
                          "--json"], cwd=cwds["cli"], env=env)
            self.assertEqual(json.loads(r_cli2.stdout)["count"], 0)
            self.assertTrue(sentinel.is_file())
        print("[A11] CLI 加入 → MCP 读取 → Web 读取 → CLI 移出 → 三端/重启复查为空；快照删除、TXT 保留；共享目录跨 cwd 生效")

    def test_A11_priority_legacy_fixture_and_defaults(self):
        with tempfile.TemporaryDirectory(prefix="fanqie_dirs_") as tmp:
            tmp_path = Path(tmp)
            env_dir = tmp_path / "env_shelf"
            exp_dir = tmp_path / "explicit_shelf"
            mp, _ = make_store_fixture(env_dir, title="环境书架")
            mp2, _ = make_store_fixture(exp_dir, title="显式书架")
            # Legacy minimal index fixture (version 1, public summary only, no snapshot file).
            legacy = tmp_path / "legacy_shelf"
            (legacy / "snapshots").mkdir(parents=True)
            (legacy / "shelf.json").write_text(json.dumps({
                "version": 1,
                "books": {SHORT_BOOK: {"book_id": SHORT_BOOK, "title": "旧格式夹具",
                                       "author": "老作者", "added_at": 1}},
            }, ensure_ascii=False), encoding="utf-8")
            store = BookshelfStore(legacy)
            self.assertEqual(store.list_books()[0]["title"], "旧格式夹具")
            detail = store.get_detail(SHORT_BOOK)
            self.assertEqual(detail["book"]["book_id"], SHORT_BOOK)
            # Rule unit checks: explicit literal default beats env; env relative uses cwd.
            env_map = {FP.BOOKSHELF_ENV: "env_rel", FP.DOWNLOAD_ENV: "dl_rel"}
            self.assertEqual(FP.resolve_bookshelf_dir("bookshelf", default="bookshelf",
                                                      env=env_map, cwd=tmp_path),
                             (tmp_path / "bookshelf").resolve())
            self.assertEqual(FP.resolve_bookshelf_dir(None, default="bookshelf",
                                                      env=env_map, cwd=tmp_path),
                             (tmp_path / "env_rel").resolve())
            self.assertEqual(FP.resolve_download_dir("downloads", default="downloads",
                                                     env=env_map, cwd=tmp_path),
                             (tmp_path / "downloads").resolve())
            # CLI actual lists: explicit wins, then env.
            env = clean_env({"FANQIE_BOOKSHELF_DIR": str(env_dir)})
            r = run([PY, "-X", "utf8", str(ROOT / "fanqie_cli.py"), "shelf", "list",
                     "--shelf-dir", str(exp_dir), "--json"], cwd=tmp_path, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["books"][0]["title"], "显式书架")
            r = run([PY, "-X", "utf8", str(ROOT / "fanqie_cli.py"), "shelf", "list",
                     "--json"], cwd=tmp_path, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["books"][0]["title"], "环境书架")
            # Web helper: explicit > env > historical default next to web_server.py.
            dl, shelf = WEB.resolve_runtime_dirs(str(exp_dir), str(exp_dir),
                                                 env=env_map, cwd=tmp_path)
            self.assertEqual((dl, shelf), (exp_dir.resolve(), exp_dir.resolve()))
            dl, shelf = WEB.resolve_runtime_dirs(None, None, env=env_map, cwd=tmp_path)
            self.assertEqual(dl, (tmp_path / "dl_rel").resolve())
            self.assertEqual(shelf, (tmp_path / "env_rel").resolve())
            dl, shelf = WEB.resolve_runtime_dirs(None, None, env={}, cwd=tmp_path)
            self.assertEqual(dl, WEB.DEFAULT_DOWNLOADS.resolve())
            self.assertEqual(shelf, WEB.DEFAULT_BOOKSHELF.resolve())
        print("[A11] 显式>环境>默认；环境相对值按 cwd；旧版最小书架索引可读；Web/CLI 目录解析断言通过")

    def test_A12_directory_priority_overwrite_and_failure_branches(self):
        with tempfile.TemporaryDirectory(prefix="fanqie_dl_") as tmp:
            tmp_path = Path(tmp)
            env_dl = tmp_path / "env dl"
            explicit = tmp_path / "explicit dl"
            # MCP resolver: explicit relative -> server dir; env relative -> cwd; default -> server downloads.
            with env_ctx(FANQIE_DOWNLOAD_DIR="rel env"):
                old = os.getcwd()
                try:
                    os.chdir(tmp_path)
                    self.assertEqual(MCP._download_dir(None), (tmp_path / "rel env").resolve())
                finally:
                    os.chdir(old)
                self.assertEqual(MCP._download_dir("rel out"),
                                 (MCP.BASE_DIR / "rel out").resolve())
                self.assertEqual(MCP._download_dir(str(explicit)), explicit.resolve())
            with env_ctx(FANQIE_DOWNLOAD_DIR=None):
                self.assertEqual(MCP._download_dir(None), (MCP.BASE_DIR / "downloads").resolve())
            # CLI resolver.
            with env_ctx(FANQIE_DOWNLOAD_DIR=str(env_dl)):
                args = SimpleNamespace(download=None)
                self.assertEqual(fanqie_cli.resolve_cli_download_dir(args), env_dl.resolve())
                self.assertEqual(fanqie_cli.resolve_cli_download_dir(args, str(explicit)),
                                 explicit.resolve())
                self.assertEqual(fanqie_cli.resolve_cli_download_dir(args, "downloads"),
                                 (Path.cwd() / "downloads").resolve())
            # Production client overwrite branch (fake official fetcher only).
            out_dir = tmp_path / "real overwrite"
            out_dir.mkdir()
            client = production_download_client()
            book = client.official.book
            name = "%s__%s.txt" % (F.safe_filename(book.book_name), SHORT_BOOK)
            sentinel = out_dir / name
            sentinel.write_bytes(b"SENTINEL keep me")
            with self.assertRaises(F.FanqieError):
                client.download_book(SHORT_BOOK, out_dir, overwrite=False)
            self.assertEqual(sentinel.read_bytes(), b"SENTINEL keep me")
            # MCP download_book default overwrite=false, env directory, sentinel preserved.
            store, _ = make_store_fixture(tmp_path / "shelf")
            with env_ctx(FANQIE_DOWNLOAD_DIR=str(env_dl)):
                with mock.patch.object(MCP, "_SHELF_STORE", store), \
                        mock.patch.object(MCP, "get_client", lambda: client):
                    env_dl.mkdir(parents=True, exist_ok=True)
                    env_sentinel = env_dl / name
                    env_sentinel.write_bytes(b"SENTINEL env")
                    res = mcp_tool_result("download_book", {"book_id": SHORT_BOOK})
                    self.assertTrue(res.get("isError"), "download_book 默认应不覆盖同名文件")
                    self.assertEqual(env_sentinel.read_bytes(), b"SENTINEL env")
                    # save_offline explicit overwrite=false => tool error, sentinel intact, state failed.
                    res2 = mcp_tool_result("local_bookshelf", {
                        "action": "save_offline", "book_id": SHORT_BOOK, "overwrite": False})
                    self.assertTrue(res2.get("isError"), "save_offline overwrite=false 应失败")
                    self.assertEqual(env_sentinel.read_bytes(), b"SENTINEL env")
                    self.assertEqual(store.get_entry(SHORT_BOOK)["offline"]["status"], "failed")
                    # Explicit output_dir wins; save_offline default overwrite=true remains protocol default.
                    res3 = mcp_tool_result("download_book", {
                        "book_id": SHORT_BOOK, "output_dir": str(explicit)})
                    self.assertFalse(res3.get("isError"), res3)
                    target3 = explicit / name
                    self.assertTrue(target3.is_file())
                    self.assertIn("第1章", target3.read_text(encoding="utf-8"))
                    self.assertEqual(store.get_entry(SHORT_BOOK)["offline"]["status"], "failed")
                    # save_offline with no sentinel in explicit dir succeeds (default overwrite=true).
                    explicit.mkdir(exist_ok=True)
                    res4 = mcp_tool_result("local_bookshelf", {
                        "action": "save_offline", "book_id": SHORT_BOOK,
                        "output_dir": str(explicit)})
                    self.assertFalse(res4.get("isError"), res4)
                    self.assertEqual(store.get_entry(SHORT_BOOK)["offline"]["status"], "ready")
            # CLI download_ids: env directory; false overwrite preserves sentinel; explicit out wins.
            args = SimpleNamespace(start=None, end=None, no_indent=False, overwrite=False,
                                   download=None)
            with env_ctx(FANQIE_DOWNLOAD_DIR=str(env_dl)):
                env_dl.mkdir(exist_ok=True)
                self.assertEqual(fanqie_cli.download_ids(client, [SHORT_BOOK], args), 1)
                self.assertEqual((env_dl / name).read_bytes(), b"SENTINEL env")
                if (explicit / name).exists():
                    (explicit / name).unlink()
                self.assertEqual(fanqie_cli.download_ids(client, [SHORT_BOOK], args,
                                                         outdir=str(explicit)), 0)
            # Web DownloadManager with real production client + fake fetcher.
            web_out = tmp_path / "web out"
            manager = WEB.DownloadManager(web_out)
            with mock.patch.object(F, "FanqieClient", lambda **kwargs: client):
                sentinel_web = web_out / name
                sentinel_web.write_bytes(b"SENTINEL web")
                job = manager.submit([SHORT_BOOK], overwrite=False, delay=0)
                deadline = time.time() + 20
                while time.time() < deadline:
                    now = manager.public(job["id"])
                    if now["status"] not in ("queued", "running"):
                        break
                    time.sleep(0.05)
                self.assertIn(now["status"], ("failed", "partial"), now)
                self.assertEqual(now["items"][0]["status"], "failed")
                self.assertEqual(sentinel_web.read_bytes(), b"SENTINEL web")
                self.assertIn("文件已存在", now["items"][0].get("error", ""))
                job2 = manager.submit([SHORT_BOOK], overwrite=True, delay=0)
                deadline = time.time() + 20
                while time.time() < deadline:
                    now2 = manager.public(job2["id"])
                    if now2["status"] not in ("queued", "running"):
                        break
                    time.sleep(0.05)
                self.assertEqual(now2["status"], "done", now2)
                path, _ = manager.get_file(job2["id"], 0)
                self.assertEqual(path.parent, web_out.resolve())
                self.assertIn("第1章", path.read_text(encoding="utf-8"))
                # Failing fetcher -> failed job, never done.
                fail_client = production_download_client(error=RuntimeError("stub failure"))
                with mock.patch.object(F, "FanqieClient", lambda **kwargs: fail_client):
                    job3 = manager.submit([SHORT_BOOK], overwrite=True, delay=0)
                    deadline = time.time() + 20
                    while time.time() < deadline:
                        now3 = manager.public(job3["id"])
                        if now3["status"] not in ("queued", "running"):
                            break
                        time.sleep(0.05)
                    self.assertEqual(now3["status"], "failed")
                    self.assertEqual(now3["items"][0]["status"], "failed")
                    self.assertIn("stub failure", now3["items"][0].get("error", ""))
            manager._pool.shutdown(wait=True)
            # Analysis-only CLI runs do not create files in an injected download dir.
            read_only_dir = tmp_path / "must stay empty"
            with env_ctx(FANQIE_DOWNLOAD_DIR=str(read_only_dir)):
                r = run([PY, "-X", "utf8", str(ROOT / "fanqie_cli.py"), "ranks"], cwd=tmp_path,
                        env=clean_env())
                self.assertEqual(r.returncode, 0)
                self.assertFalse(read_only_dir.exists() and any(read_only_dir.iterdir()))
        print("[A12] 参数>环境>默认(相对环境按cwd/显式相对按入口)；两种 MCP 保存入口/CLI/Web 用真实 overwrite 逻辑验证哨兵未被覆盖；失败状态真实；只读命令未写目录")

    def test_A14_migration_rollback_isolated(self):
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_migrate_") as tmp:
            tmp_path = Path(tmp)
            skills = tmp_path / "host skills"
            skills.mkdir()
            comp = compat_package(tmp_path / "compat extract")
            shutil.copytree(comp / "fanqie-novel-api", skills / "fanqie-novel-api")
            data_dir = tmp_path / "old data"
            store, entry = make_store_fixture(data_dir, title="迁移保留书")
            data_dir.mkdir(parents=True, exist_ok=True)
            old_txt = data_dir / ("保留 " + SHORT_BOOK + ".txt")
            old_txt.write_text("迁移前已下载的 TXT 哨兵", encoding="utf-8")
            store.mark_offline_done(SHORT_BOOK, str(old_txt), {"chapters": 1})
            data_hashes = {p.name: sha256(p) for p in data_dir.rglob("*") if p.is_file()}
            # Backup old CLI Skill outside discovery, install standard Skill (only SKILL.md),
            # and copy the compatibility folder back only on rollback.
            backup = tmp_path / "backup" / "fanqie-novel-api"
            backup.parent.mkdir()
            shutil.copytree(skills / "fanqie-novel-api", backup)
            shutil.rmtree(skills / "fanqie-novel-api")
            std = standard_package(tmp_path / "standard extract") / "skills" / "fanqie-novel"
            shutil.copytree(std, skills / "fanqie-novel")
            found = sorted(p.name for p in skills.iterdir() if p.is_dir())
            self.assertEqual(found, ["fanqie-novel"])
            with zipfile.ZipFile(DIST / STANDARD_ZIP) as zf:
                cfg = json.loads(zf.read("fanqie-agent/.mcp.json").decode("utf-8"))
            self.assertEqual(list(cfg["mcpServers"]), ["fanqie"])
            self.assertTrue(all(n == "fanqie" for n in cfg["mcpServers"]))
            self.assertEqual({p.name: sha256(p) for p in data_dir.rglob("*") if p.is_file()},
                             data_hashes)
            # Rollback: remove standard, restore old CLI Skill; old CLI reads old data + TXT intact.
            shutil.rmtree(skills / "fanqie-novel")
            shutil.copytree(backup, skills / "fanqie-novel-api")
            old_script = skills / "fanqie-novel-api" / "scripts" / "fanqie.py"
            env = clean_env({"FANQIE_BOOKSHELF_DIR": str(data_dir)})
            r_help = run([PY, "-X", "utf8", str(old_script), "--help"], cwd=tmp_path, env=env)
            self.assertEqual(r_help.returncode, 0, r_help.stderr)
            r_list = run([PY, "-X", "utf8", str(old_script), "shelf", "list", "--json"],
                         cwd=tmp_path, env=env)
            self.assertEqual(r_list.returncode, 0, r_list.stderr)
            self.assertEqual(json.loads(r_list.stdout)["books"][0]["title"], "迁移保留书")
            self.assertEqual(old_txt.read_text(encoding="utf-8"), "迁移前已下载的 TXT 哨兵")
            self.assertEqual({p.name: sha256(p) for p in data_dir.rglob("*") if p.is_file()},
                             data_hashes)
        print("[A14] 隔离宿主模拟：旧 Skill 备份→启用唯一标准 Skill→回滚旧 CLI；旧书架/TXT 字节不变且可读；无重复服务")

    def test_R1_offline_retry_preserves_last_success(self):
        """Acceptance R1: a failed retry must keep the verified TXT usable.

        Covers first failure, same-name overwrite=false conflict, upstream
        exception, restart, public redaction of ``_path`` and the explicit
        overwrite=true success branch, using a shared custom shelf/TXT dir and
        real HTTP loopback GET /api/bookshelf/<id>/file.
        """
        bid = "1234567898765432100"
        with tempfile.TemporaryDirectory(prefix="fanqie_r1_") as tmp:
            tmp_path = Path(tmp)
            shelf_dir = tmp_path / "custom_shelf"
            dl = tmp_path / "custom_txt"
            old_store = MCP._SHELF_STORE
            MCP._SHELF_STORE = None
            try:
                with env_ctx(FANQIE_BOOKSHELF_DIR=str(shelf_dir),
                             FANQIE_DOWNLOAD_DIR=str(dl)):
                    store = MCP.get_shelf_store()
                    store.snapshot_book({"book_id": bid, "title": "fixture",
                                         "author": "tester"}, raw={}, source="fixture")
                    client = F.FanqieClient.__new__(F.FanqieClient)
                    client.device = lambda: {}
                    client.delay = 0
                    state = {"fail": False, "book": None, "seen": []}

                    def make_book(paragraph):
                        book = OA.Book(bid, "fixture", "tester")
                        book.chapters = [(1, "Test", [paragraph])]
                        book.missing = []
                        return book

                    def fetch_book(*args, **kwargs):
                        current = store.get_entry(bid)["offline"]
                        state["seen"].append((current.get("status"),
                                              isinstance(current.get("last_success"), dict)))
                        if state["fail"]:
                            raise OA.OfficialError("synthetic upstream failure")
                        return state["book"]

                    client.official = SimpleNamespace(fetch_book=fetch_book)

                    def save(overwrite):
                        with mock.patch.object(MCP, "get_client", return_value=client):
                            result = MCP._handle_tools_call({
                                "name": "local_bookshelf",
                                "arguments": {"action": "save_offline", "book_id": bid,
                                              "overwrite": overwrite},
                            })
                        text = result["content"][0]["text"]
                        return result, (json.loads(text) if not result.get("isError") else text)

                    def fresh_public():
                        fresh = BookshelfStore(shelf_dir)
                        return fresh, fresh.get_entry(bid)

                    def http_file():
                        web_store = BookshelfStore(shelf_dir)
                        handler = WEB.make_handler(
                            None, SimpleNamespace(output_dir=dl), web_store, verbose=False)
                        with WEB.AppHTTPServer(("127.0.0.1", 0), handler) as srv:
                            thread = threading.Thread(target=srv.serve_forever, daemon=True)
                            thread.start()
                            try:
                                with urllib.request.urlopen(
                                        "http://127.0.0.1:%s/api/bookshelf/%s/file" %
                                        (srv.server_port, bid), timeout=5) as resp:
                                    return resp.status, resp.read()
                            except urllib.error.HTTPError as exc:
                                code = exc.code
                                exc.close()
                                return code, None
                            finally:
                                srv.shutdown()
                                thread.join(3)

                    def assert_public_redacted(public):
                        serialized = json.dumps(public, ensure_ascii=False)
                        self.assertNotIn('"_path"', serialized, "public result leaked _path")
                        self.assertNotIn('"_path"', json.dumps(public.get("offline", {}),
                                                                 ensure_ascii=False))

                    # (a) first-ever failure: failed, no fake last_success, Web 404.
                    state["fail"] = True
                    result, text = save(False)
                    self.assertTrue(result.get("isError"), text)
                    self.assertIn("synthetic upstream failure", text)
                    _, public = fresh_public()
                    offline = public["offline"]
                    self.assertEqual(offline["status"], "failed")
                    self.assertEqual(offline["attempt"]["status"], "failed")
                    self.assertNotIn("last_success", offline)
                    self.assertNotIn("file", offline)
                    self.assertIsNone(store.offline_path(bid, (dl, store.root))[0])
                    self.assertEqual(http_file(), (404, None))
                    self.assertEqual(state["seen"][-1], ("saving", False))
                    assert_public_redacted(public)

                    # (b) verified success in the shared TXT dir + Web download.
                    state["fail"] = False
                    state["book"] = make_book("first edition synthetic body")
                    result, payload = save(False)
                    self.assertFalse(result.get("isError"), payload)
                    self.assertTrue(payload["ok"])
                    _, public = fresh_public()
                    offline = public["offline"]
                    self.assertEqual(offline["status"], "ready")
                    self.assertEqual(offline["attempt"]["status"], "ready")
                    self.assertEqual(offline["last_success"]["chapters"], 1)
                    assert_public_redacted(public)
                    assert_public_redacted(payload["entry"])
                    path, private_entry = store.offline_path(bid, (dl, store.root))
                    self.assertIsNotNone(path, "successful save must expose its shared TXT")
                    self.assertEqual(path.parent.resolve(), dl.resolve())
                    initial = path.read_bytes()
                    self.assertIn(b"first edition synthetic body", initial)
                    self.assertEqual(private_entry["offline"]["last_success"]["_path"],
                                     str(path.resolve()))
                    before = http_file()
                    self.assertEqual(before, (200, initial))

                    # (c) same-name conflict with overwrite=false: no overwrite,
                    # previous success association and Web bytes stay intact.
                    state["book"] = make_book("replacement that must not be written")
                    result, text = save(False)
                    self.assertTrue(result.get("isError"), text)
                    self.assertIn("文件已存在", text)
                    self.assertEqual(state["seen"][-1], ("saving", True))
                    _, public = fresh_public()
                    offline = public["offline"]
                    self.assertEqual(offline["status"], "failed")
                    self.assertEqual(offline["attempt"]["status"], "failed")
                    self.assertIn("文件已存在", offline["error"])
                    self.assertEqual(offline["last_success"]["file"], path.name)
                    self.assertEqual(offline["last_success"]["bytes"], len(initial))
                    self.assertEqual(offline["last_success"]["chapters"], 1)
                    assert_public_redacted(public)
                    private = store.get_private_entry(bid)["offline"]
                    self.assertEqual(private["last_success"]["_path"], str(path.resolve()))
                    self.assertEqual(store.offline_path(bid, (dl, store.root))[0], path)
                    self.assertEqual(path.read_bytes(), initial)
                    self.assertEqual(http_file(), before)

                    # (d) restart: new store instance/MCP global reads disk again.
                    MCP._SHELF_STORE = None
                    store = MCP.get_shelf_store()
                    restarted = BookshelfStore(shelf_dir)
                    self.assertIsNot(restarted, store)
                    public_restarted = restarted.get_entry(bid)
                    self.assertEqual(public_restarted["offline"]["status"], "failed")
                    self.assertEqual(public_restarted["offline"]["last_success"]["file"], path.name)
                    assert_public_redacted(public_restarted)
                    self.assertEqual(restarted.offline_path(bid, (dl, restarted.root))[0], path)
                    self.assertEqual(http_file(), before)
                    with mock.patch.object(MCP, "get_client", return_value=client):
                        listed = MCP._handle_tools_call({"name": "local_bookshelf",
                                                         "arguments": {"action": "list"}})
                    listed_payload = json.loads(listed["content"][0]["text"])
                    assert_public_redacted(listed_payload)
                    self.assertEqual(listed_payload["count"], 1)
                    self.assertEqual(listed_payload["books"][0]["offline"]["last_success"]["file"],
                                     path.name)

                    # (e) upstream exception on retry: same preservation guarantee.
                    state["fail"] = True
                    result, text = save(False)
                    self.assertTrue(result.get("isError"), text)
                    self.assertIn("synthetic upstream failure", text)
                    self.assertEqual(state["seen"][-1], ("saving", True))
                    _, public = fresh_public()
                    offline = public["offline"]
                    self.assertEqual(offline["status"], "failed")
                    self.assertIn("synthetic upstream failure", offline["error"])
                    self.assertEqual(offline["last_success"], public_restarted["offline"]["last_success"])
                    assert_public_redacted(public)
                    self.assertEqual(path.read_bytes(), initial)
                    self.assertEqual(http_file(), before)
                    restarted_again = BookshelfStore(shelf_dir)
                    self.assertEqual(restarted_again.offline_path(bid, (dl, restarted_again.root))[0],
                                     path)
                    self.assertEqual(restarted_again.get_entry(bid)["offline"]["status"], "failed")

                    # (f) explicit overwrite=true success atomically replaces the
                    # last-success TXT and clears the attempt error.
                    state["fail"] = False
                    state["book"] = make_book("second edition overwrite allowed")
                    result, payload = save(True)
                    self.assertFalse(result.get("isError"), payload)
                    self.assertEqual(payload["entry"]["offline"]["status"], "ready")
                    updated = path.read_bytes()
                    self.assertNotEqual(updated, initial)
                    self.assertIn(b"second edition overwrite allowed", updated)
                    self.assertNotIn(b"first edition synthetic body", updated)
                    _, public = fresh_public()
                    offline = public["offline"]
                    self.assertEqual(offline["status"], "ready")
                    self.assertEqual(offline["attempt"]["status"], "ready")
                    self.assertNotIn("error", offline)
                    self.assertEqual(offline["last_success"]["bytes"], len(updated))
                    self.assertEqual(offline["last_success"]["chapters"], 1)
                    assert_public_redacted(public)
                    self.assertEqual(http_file(), (200, updated))
                    private = store.get_private_entry(bid)["offline"]
                    self.assertEqual(private["last_success"]["_path"], str(path.resolve()))
                    self.assertEqual(store.offline_path(bid, (dl, store.root))[0], path)
            finally:
                MCP._SHELF_STORE = old_store
        print("[R1] 首次失败/同名冲突/上游异常/重启后旧 TXT 字节不变且 HTTP 200；_path 不公开；overwrite=true 成功替换")

    def test_R1_appendix_reproduction_against_release(self):
        """Run the verbatim acceptance appendix against the final standard ZIP."""
        ensure_dist()
        wrapper = (
            "import pathlib,re,sys;"
            "s=pathlib.Path('docs/FANQIE_AGENT_ACCEPTANCE.md').read_text(encoding='utf-8');"
            "m=re.search(r'## 附录.*?```python\\n(.*?)\\n```',s,re.S);"
            "exec(compile(m.group(1),'<acceptance-appendix>','exec'),{'__name__':'__main__'})"
        )
        result = run([PY, "-B", "-X", "utf8", "-c", wrapper], cwd=ROOT, timeout=90)
        self.assertEqual(result.returncode, 0, "附录复现失败：%s %s" %
                         (result.stdout[-1000:], result.stderr[-2000:]))
        self.assertIn("before 200 retry_error True unchanged True after 200", result.stdout)
        print("[R1附录] 正式标准 ZIP + 直接 MCP 工具处理/真实 HTTP 回环：before 200 → 重试失败 → after 200，字节不变")

    def test_A12_atomic_txt_write_preserves_previous_success(self):
        """Second-round A12: interrupted writes/commits never damage old TXT."""
        bid = "1234567898765432100"
        with tempfile.TemporaryDirectory(prefix="fanqie_atomic_") as tmp:
            tmp_path = Path(tmp)
            shelf_dir = tmp_path / "custom_shelf"
            dl = tmp_path / "custom_txt"
            path = dl / ("fixture__%s.txt" % bid)
            old_store = MCP._SHELF_STORE
            MCP._SHELF_STORE = None
            try:
                with env_ctx(FANQIE_BOOKSHELF_DIR=str(shelf_dir),
                             FANQIE_DOWNLOAD_DIR=str(dl)):
                    store = MCP.get_shelf_store()
                    store.snapshot_book({"book_id": bid, "title": "fixture",
                                         "author": "tester"}, raw={}, source="fixture")
                    client = F.FanqieClient.__new__(F.FanqieClient)
                    client.device = lambda: {}
                    client.delay = 0
                    state = {"book": None}
                    client.official = SimpleNamespace(
                        fetch_book=lambda *args, **kwargs: state["book"])

                    def make_book(paragraph):
                        book = OA.Book(bid, "fixture", "tester")
                        book.chapters = [(1, "Test", [paragraph])]
                        book.missing = []
                        return book

                    def save(overwrite):
                        with mock.patch.object(MCP, "get_client", return_value=client):
                            result = MCP._handle_tools_call({
                                "name": "local_bookshelf",
                                "arguments": {"action": "save_offline", "book_id": bid,
                                              "overwrite": overwrite},
                            })
                        text = result["content"][0]["text"]
                        return result, (json.loads(text) if not result.get("isError") else text)

                    def current_offline():
                        return BookshelfStore(shelf_dir).get_entry(bid)["offline"]

                    def http_file():
                        web_store = BookshelfStore(shelf_dir)
                        handler = WEB.make_handler(
                            None, SimpleNamespace(output_dir=dl), web_store, verbose=False)
                        with WEB.AppHTTPServer(("127.0.0.1", 0), handler) as srv:
                            thread = threading.Thread(target=srv.serve_forever, daemon=True)
                            thread.start()
                            try:
                                with urllib.request.urlopen(
                                        "http://127.0.0.1:%s/api/bookshelf/%s/file" %
                                        (srv.server_port, bid), timeout=5) as resp:
                                    return resp.status, resp.read()
                            except urllib.error.HTTPError as exc:
                                code = exc.code
                                exc.close()
                                return code, None
                            finally:
                                srv.shutdown()
                                thread.join(3)

                    def assert_no_temp_files():
                        leftovers = [p.name for p in dl.iterdir()
                                     if p.name.startswith(".") and p.name.endswith(".tmp")]
                        self.assertEqual(leftovers, [], "failed write left a temporary fragment")

                    real_open = open
                    injections = {"write": 0}

                    class BrokenWriter:
                        def __init__(self, stream):
                            self.stream = stream

                        def __enter__(self):
                            return self

                        def write(self, text):
                            self.stream.write(text[:4])
                            raise OSError(errno.ENOSPC, "synthetic disk full")

                        def __exit__(self, *args):
                            self.stream.close()

                    def failing_open(file, mode="r", *args, **kwargs):
                        stream = real_open(file, mode, *args, **kwargs)
                        if mode == "w" and Path(file).parent.resolve() == dl.resolve():
                            injections["write"] += 1
                            return BrokenWriter(stream)
                        return stream

                    # (a) first-ever write failure: no target and no residue.
                    state["book"] = make_book("first edition synthetic body")
                    with mock.patch.object(OA, "open", failing_open, create=True):
                        result, text = save(True)
                    self.assertTrue(result.get("isError"), text)
                    self.assertEqual(injections["write"], 1, "write fault was not triggered")
                    self.assertFalse(path.exists())
                    self.assertEqual(list(dl.iterdir()), [])
                    first_failed = current_offline()
                    self.assertEqual(first_failed["status"], "failed")
                    self.assertNotIn("last_success", first_failed)
                    self.assertEqual(http_file(), (404, None))
                    assert_no_temp_files()

                    # (b) verified initial success through the no-clobber commit.
                    result, payload = save(False)
                    self.assertFalse(result.get("isError"), payload)
                    result_path = Path(payload["download"]["path"])
                    self.assertTrue(result_path.is_absolute(), "explicit download result path changed")
                    self.assertEqual(result_path, path)
                    initial = path.read_bytes()
                    initial_sha256 = hashlib.sha256(initial).hexdigest()
                    self.assertIn(b"first edition synthetic body", initial)
                    self.assertEqual(current_offline()["last_success"]["bytes"], len(initial))
                    self.assertEqual(http_file(), (200, initial))
                    assert_no_temp_files()

                    # (c) overwrite=true, writer fails after four characters.
                    injections["write"] = 0
                    state["book"] = make_book("replacement that must not damage the old file")
                    with mock.patch.object(OA, "open", failing_open, create=True):
                        result, text = save(True)
                    self.assertTrue(result.get("isError"), text)
                    self.assertEqual(injections["write"], 1, "mid-write fault was not triggered")
                    self.assertEqual(path.read_bytes(), initial)
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), initial_sha256)
                    self.assertEqual(http_file(), (200, initial))
                    failed = current_offline()
                    self.assertEqual(failed["status"], "failed")
                    self.assertEqual(failed["last_success"]["bytes"], len(initial))
                    assert_no_temp_files()

                    # (d) overwrite=true, complete temp file fails at commit.
                    real_replace = os.replace
                    commit_calls = []

                    def failing_replace(src, dst):
                        if Path(dst).resolve() == path.resolve():
                            commit_calls.append((Path(src).name, Path(dst).name))
                            raise OSError(errno.EIO, "synthetic commit failure")
                        return real_replace(src, dst)

                    with mock.patch.object(OA.os, "replace", side_effect=failing_replace):
                        result, text = save(True)
                    self.assertTrue(result.get("isError"), text)
                    self.assertEqual(len(commit_calls), 1, "commit fault was not triggered")
                    self.assertEqual(path.read_bytes(), initial)
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), initial_sha256)
                    self.assertEqual(http_file(), (200, initial))
                    failed = current_offline()
                    self.assertEqual(failed["status"], "failed")
                    self.assertEqual(failed["last_success"]["bytes"], len(initial))
                    assert_no_temp_files()

                    # (e) successful replacement updates bytes and metadata only now.
                    state["book"] = make_book("second edition overwrite allowed")
                    result, payload = save(True)
                    self.assertFalse(result.get("isError"), payload)
                    updated = path.read_bytes()
                    updated_sha256 = hashlib.sha256(updated).hexdigest()
                    self.assertNotEqual(updated, initial)
                    self.assertNotEqual(updated_sha256, initial_sha256)
                    self.assertIn(b"second edition overwrite allowed", updated)
                    self.assertNotIn(b"first edition synthetic body", updated)
                    ready = current_offline()
                    self.assertEqual(ready["status"], "ready")
                    self.assertEqual(ready["last_success"]["bytes"], len(updated))
                    self.assertEqual(http_file(), (200, updated))
                    assert_no_temp_files()
            finally:
                MCP._SHELF_STORE = old_store
        print("[A12原子写] 首次失败/写入中断/提交失败均保留旧字节/SHA-256与HTTP200；临时文件清理；成功替换才更新元数据")

    def test_A16_public_errors_redact_absolute_paths_recursively(self):
        """Second/third-round A16: diagnostics hide paths; business fields stay exact."""
        bid = "1234567898765432100"
        with tempfile.TemporaryDirectory(prefix="fanqie_redact_") as tmp:
            tmp_path = Path(tmp)
            marker = "marker-" + hashlib.sha256(str(tmp_path).encode("utf-8")).hexdigest()[:12]
            shelf_dir = tmp_path / "custom_shelf"
            dl = tmp_path / ("custom_txt_" + marker)
            old_store = MCP._SHELF_STORE
            MCP._SHELF_STORE = None
            try:
                with env_ctx(FANQIE_BOOKSHELF_DIR=str(shelf_dir),
                             FANQIE_DOWNLOAD_DIR=str(dl)):
                    store = MCP.get_shelf_store()
                    business = {
                        "book_id": bid, "title": "白天/黑夜", "author": "测试作者",
                        "category": "悬疑/推理",
                        "abstract": "双视角 / 慢热，故事发生在夏天。",
                        "tags": ["/api/data.txt", "悬疑/推理"],
                        "first_chapter_title": "第一章/出发",
                    }
                    store.snapshot_book(business, raw={}, source="fixture")
                    client = F.FanqieClient.__new__(F.FanqieClient)
                    client.device = lambda: {}
                    client.delay = 0
                    book = OA.Book(bid, "fixture", "tester")
                    book.chapters = [(1, "Test", ["synthetic body"])]
                    book.missing = []
                    client.official = SimpleNamespace(fetch_book=lambda *args, **kwargs: book)

                    def save(overwrite):
                        with mock.patch.object(MCP, "get_client", return_value=client):
                            return MCP._handle_tools_call({
                                "name": "local_bookshelf",
                                "arguments": {"action": "save_offline", "book_id": bid,
                                              "overwrite": overwrite},
                            })

                    def mcp(action):
                        with mock.patch.object(MCP, "get_client", return_value=client):
                            result = MCP._handle_tools_call({
                                "name": "local_bookshelf",
                                "arguments": {"action": action, "book_id": bid},
                            })
                        self.assertFalse(result.get("isError"), result)
                        return json.loads(result["content"][0]["text"])

                    def http_json(suffix):
                        web_store = BookshelfStore(shelf_dir)
                        handler = WEB.make_handler(
                            None, SimpleNamespace(output_dir=dl), web_store, verbose=False)
                        with WEB.AppHTTPServer(("127.0.0.1", 0), handler) as srv:
                            thread = threading.Thread(target=srv.serve_forever, daemon=True)
                            thread.start()
                            try:
                                url = "http://127.0.0.1:%s/api/bookshelf%s" % (srv.server_port, suffix)
                                with urllib.request.urlopen(url, timeout=5) as resp:
                                    self.assertEqual(resp.status, 200)
                                    return json.loads(resp.read().decode("utf-8"))
                            finally:
                                srv.shutdown()
                                thread.join(3)

                    def strings(value):
                        if isinstance(value, str):
                            yield value
                        elif isinstance(value, dict):
                            for item in value.values():
                                yield from strings(item)
                        elif isinstance(value, list):
                            for item in value:
                                yield from strings(item)

                    def assert_public_safe(response):
                        serialized = json.dumps(response, ensure_ascii=False)
                        self.assertNotIn('"_path"', serialized)
                        for forbidden in (str(dl), marker, "PRIVATE_EXAMPLE",
                                          "合集 (测试)", "/etc/passwd",
                                          "/workspace/file.txt", "/data/file.txt",
                                          "//server/share/file.txt",
                                          "file:///home/alice/file.txt",
                                          "路径/home/alice/file.txt"):
                            self.assertNotIn(forbidden, serialized)

                    self.assertFalse(save(False).get("isError"))
                    path = dl / ("fixture__%s.txt" % bid)
                    initial = path.read_bytes()
                    self.assertTrue(save(False).get("isError"), "same-name conflict was not triggered")
                    fresh = BookshelfStore(shelf_dir)
                    preserved = fresh.get_entry(bid)
                    for key, value in business.items():
                        self.assertEqual(preserved.get(key), value, key)
                    responses = [mcp("list"), mcp("get"), http_json(""), http_json("/" + bid)]
                    for response in responses:
                        assert_public_safe(response)
                    offline = mcp("list")["books"][0]["offline"]
                    self.assertIn("文件已存在", offline["error"])
                    self.assertIn(path.name, offline["error"])
                    self.assertEqual(offline["error"], offline["attempt"]["error"])
                    private = fresh.get_private_entry(bid)["offline"]
                    self.assertNotIn(str(dl), private["error"])
                    self.assertNotIn(str(dl), private["attempt"]["error"])
                    self.assertEqual(private["last_success"]["_path"], str(path.resolve()))

                    # Legacy history: raw index keeps old text, every public view scrubs it.
                    legacy_path = dl / "合集 (测试)" / "PRIVATE_EXAMPLE" / "sample.txt"
                    legacy_error = "历史失败：%s /etc/passwd /workspace/file.txt /data/file.txt //server/share/file.txt（保留原文可读性）" % legacy_path
                    fresh.set_offline(bid, {
                        "status": "failed",
                        "error": legacy_error,
                        "attempt": {
                            "status": "failed",
                            "error": "嵌套历史：" + str(legacy_path),
                            "history": [{"message": "列表历史：file:///home/alice/file.txt 路径/home/alice/file.txt"}],
                        },
                        "last_success": {
                            "file": path.name, "bytes": len(initial), "_path": str(path.resolve()),
                        },
                    })
                    legacy_responses = [
                        fresh.list_books()[0], fresh.get_entry(bid), fresh.get_detail(bid),
                        mcp("list"), mcp("get"), http_json(""), http_json("/" + bid),
                    ]
                    for response in legacy_responses:
                        assert_public_safe(response)
                        self.assertNotIn(str(legacy_path), json.dumps(response, ensure_ascii=False))
                    legacy_public = fresh.get_entry(bid)["offline"]
                    self.assertIn("<local-path>", legacy_public["error"])
                    self.assertIn("<local-path>", legacy_public["attempt"]["error"])
                    self.assertIn("<local-path>", legacy_public["attempt"]["history"][0]["message"])
                    self.assertEqual(
                        FP.redact_absolute_paths("https://example.com/api /api/bookshelf"),
                        "https://example.com/api <local-path>")
                    self.assertEqual(FP.redact_absolute_paths("/api/data.txt"),
                                     "<local-path>")
                    self.assertEqual(FP.redact_absolute_paths("/static/app.js"),
                                     "<local-path>")
                    self.assertEqual(FP.redact_absolute_paths("http://example.com/api/data.txt"),
                                     "http://example.com/api/data.txt")
                    self.assertEqual(FP.redact_absolute_paths(r"path:/tmp/PRIVATE_EXAMPLE/file.txt"),
                                     "path:<local-path>")
                    self.assertEqual(FP.redact_absolute_paths(r"file:/tmp/PRIVATE_EXAMPLE/file.txt"),
                                     "file:<local-path>")
                    for raw_path in (r"C:\合集, private\PRIVATE_EXAMPLE\sample.txt",
                                     r"/srv/合集. private/PRIVATE_EXAMPLE/sample.txt",
                                     r"\\server\share! private\PRIVATE_EXAMPLE\sample.txt",
                                     r"file:///srv/合集? private/PRIVATE_EXAMPLE/sample.txt"):
                        self.assertEqual(FP.redact_absolute_paths(raw_path), "<local-path>")
                    for raw_path in ("/etc/passwd", "/workspace/file.txt",
                                     "/data/file.txt", "//server/share/file.txt",
                                     "file:///home/alice/file.txt",
                                     r"D:\合集 (测试)\PRIVATE_EXAMPLE\sample.txt"):
                        self.assertEqual(FP.redact_absolute_paths(raw_path), "<local-path>")
                    self.assertEqual(FP.redact_absolute_paths("路径/home/alice/file.txt"),
                                     "路径<local-path>")
                    self.assertEqual(FP.redact_absolute_paths(r"失败（C:\tmp\file.txt）"),
                                     "失败（<local-path>）")
                    structured = FP.public_diagnostic_text(
                        FileNotFoundError(2, "missing", str(legacy_path)), "保存失败")
                    self.assertIn("文件不存在", structured)
                    self.assertIn("<local-path>", structured)
                    self.assertNotIn("PRIVATE_EXAMPLE", structured)
                    degraded = FP.public_diagnostic_text(
                        "保存失败：" + str(legacy_path), "保存失败")
                    self.assertIn("<local-path>", degraded)
                    self.assertNotIn("PRIVATE_EXAMPLE", degraded)
                    for raw, expected in (
                        (r"失败(C:\tmp\file.txt), 请重试", "失败(<local-path>), 请重试"),
                        (r"失败[C:\tmp\file.txt], 请重试", "失败[<local-path>], 请重试"),
                        (r"失败{C:\tmp\file.txt}, 请重试", "失败{<local-path>}, 请重试"),
                        (r"失败：C:\tmp\file.txt, 请重试", "失败：<local-path>, 请重试"),
                        (r"失败：C:\tmp\file.txt. 请重试", "失败：<local-path>. 请重试"),
                        (r"失败：C:\tmp\file.txt! 请重试", "失败：<local-path>! 请重试"),
                        (r"失败：C:\tmp\file.txt? 请重试", "失败：<local-path>? 请重试"),
                    ):
                        self.assertEqual(FP.redact_absolute_paths(raw), expected)

                    # The immediate MCP error response is public too, not only
                    # the persisted bookshelf record.
                    def fail_fetch(*args, **kwargs):
                        raise OSError("synthetic public failure at %s" % legacy_path)
                    client.official.fetch_book = fail_fetch
                    failed_tool = save(True)
                    self.assertTrue(failed_tool.get("isError"))
                    failed_text = failed_tool["content"][0]["text"]
                    self.assertNotIn(str(legacy_path), failed_text)
                    self.assertIn("<local-path>", failed_text)

                    # Web download-job errors use a separate public boundary.
                    class FailingWebClient:
                        def __init__(self, *args, **kwargs):
                            pass
                        def download_book(self, *args, **kwargs):
                            raise OSError("synthetic web failure at %s" % legacy_path)
                    manager = WEB.DownloadManager(dl, workers=1)
                    try:
                        with mock.patch.object(WEB.F, "FanqieClient", FailingWebClient):
                            job = manager.submit([bid], overwrite=True, delay=0)
                        deadline = time.time() + 10
                        while time.time() < deadline:
                            current = manager.public(job["id"])
                            item = current["items"][0]
                            if item.get("status") == "failed":
                                break
                            time.sleep(0.02)
                        else:
                            self.fail("Web download failure was not triggered")
                        self.assertNotIn(str(legacy_path), item["error"])
                        self.assertIn("<local-path>", item["error"])
                    finally:
                        manager._pool.shutdown(wait=True)
            finally:
                MCP._SHELF_STORE = old_store
        print("[A16错误脱敏] 新异常结构化转译；历史诊断整条安全降级；业务字段保真；MCP/Web即时错误安全")

    def test_A16_recheck_appendix_against_release(self):
        """Run the third-round metadata-fidelity appendix against the final ZIP."""
        ensure_dist()
        wrapper = (
            "import pathlib,re,sys;"
            "s=pathlib.Path('docs/FANQIE_AGENT_RECHECK_1.0.2.md').read_text(encoding='utf-8');"
            "m=re.search(r'## 附录.*?```python\\n(.*?)\\n```',s,re.S);"
            "assert m, 'recheck appendix not found';"
            "exec(compile(m.group(1),'<recheck-102-appendix>','exec'),{'__name__':'__main__'})"
        )
        result = run([PY, "-B", "-X", "utf8", "-c", wrapper], cwd=ROOT, timeout=90)
        self.assertEqual(result.returncode, 0, "第三轮复验附录失败：%s %s" %
                         (result.stdout[-1600:], result.stderr[-2400:]))
        self.assertIn("list/get titles ['白天/黑夜', '白天/黑夜', '白天/黑夜', '白天/黑夜']",
                      result.stdout)
        self.assertIn("abstract,category 双视角 / 慢热，故事发生在夏天。 悬疑/推理",
                      result.stdout)
        self.assertIn("unmodified private record True", result.stdout)
        self.assertIn("No private path component left: True", result.stdout)
        print("[A16复验附录] 正式ZIP业务字段逐字保真；括号目录历史错误无私有路径残留")

    def test_A16_recheck_103_appendix_against_release(self):
        """Run the fourth-round 8-folder/72-marker appendix on the final ZIP."""
        ensure_dist()
        wrapper = (
            "import pathlib,re,sys;"
            "s=pathlib.Path('docs/FANQIE_AGENT_RECHECK_1.0.3.md').read_text(encoding='utf-8');"
            "m=re.search(r'## 附录.*?```python\\n(.*?)\\n```',s,re.S);"
            "assert m, 'recheck appendix not found';"
            "exec(compile(m.group(1),'<recheck-103-appendix>','exec'),{'__name__':'__main__'})"
        )
        result = run([PY, "-B", "-X", "utf8", "-c", wrapper], cwd=ROOT, timeout=120)
        self.assertEqual(result.returncode, 0, "第四轮复验附录失败：%s %s" %
                         (result.stdout[-1600:], result.stderr[-2400:]))
        folders = ["合集 (测试)", "合集（测试）", "合集[测试]", "合集【测试】",
                   "合集 甲", "合集，乙", "O'Neil", "整理；归档"]
        lines = [line for line in result.stdout.splitlines()
                 if any(line.startswith(folder + " ") for folder in folders)]
        self.assertEqual(len(lines), 8, result.stdout)
        expected = "[True, True, True, True, True, True, True, True, True]"
        for line in lines:
            self.assertTrue(line.endswith(expected), line)
        print("[A16复验103附录] 8组目录×9次标记检查=72/72通过；历史/即时/新记录均无残留")

    def test_A12_recheck_appendix_against_release(self):
        """Run the second-round acceptance appendix against the final standard ZIP."""
        ensure_dist()
        wrapper = (
            "import pathlib,re,sys;"
            "s=pathlib.Path('docs/FANQIE_AGENT_RECHECK_1.0.1.md').read_text(encoding='utf-8');"
            "m=re.search(r'## 附录.*?```python\\n(.*?)\\n```',s,re.S);"
            "assert m, 'recheck appendix not found';"
            "exec(compile(m.group(1),'<recheck-101-appendix>','exec'),{'__name__':'__main__'})"
        )
        result = run([PY, "-B", "-X", "utf8", "-c", wrapper], cwd=ROOT, timeout=90)
        self.assertEqual(result.returncode, 0, "复验附录失败：%s %s" %
                         (result.stdout[-1200:], result.stderr[-2000:]))
        self.assertIn("[False, False, False, False]", result.stdout)
        self.assertIn("status: failed", result.stdout)
        print("[A12复验附录] 正式ZIP故障注入实际触发；旧字节/HTTP200逐字节一致，四路错误无绝对路径")

    def test_R2_directory_hints_docs_and_redaction(self):
        """Acceptance R2: configured locations and public hints stay accurate."""
        ensure_dist()
        with tempfile.TemporaryDirectory(prefix="fanqie_r2_") as tmp:
            tmp_path = Path(tmp)
            shelf_dir = tmp_path / "my_shelves"
            dl = tmp_path / "my_txts"
            old_store = MCP._SHELF_STORE
            MCP._SHELF_STORE = None
            try:
                with env_ctx(FANQIE_BOOKSHELF_DIR=str(shelf_dir),
                             FANQIE_DOWNLOAD_DIR=str(dl)):
                    store = MCP.get_shelf_store()
                    store.snapshot_book({"book_id": SHORT_BOOK, "title": "目录提示夹具",
                                         "author": "tester"}, raw={}, source="fixture")
                    self.assertTrue((shelf_dir / "shelf.json").is_file())

                    def mcp(action, **extra):
                        args = {"action": action, **extra}
                        with mock.patch.object(MCP, "get_client") as getter:
                            res = MCP._handle_tools_call({"name": "local_bookshelf",
                                                          "arguments": args})
                        self.assertFalse(res.get("isError"), res)
                        return json.loads(res["content"][0]["text"]), getter

                    listed, _ = mcp("list")
                    expected_root = FP.public_location(store.root)
                    self.assertEqual(listed["storage"], expected_root + "/shelf.json")
                    self.assertTrue(listed["storage"].endswith("my_shelves/shelf.json"))
                    self.assertNotEqual(listed["storage"], "bookshelf/shelf.json")
                    self.assertEqual(listed["storage_id"], "local_bookshelf.index")
                    self.assertNotIn('"_path"', json.dumps(listed, ensure_ascii=False))

                    added, getter = mcp("add", book_id=SHORT_BOOK)
                    getter.assert_not_called()  # pre-existing snapshot, no live call
                    self.assertEqual(added["storage"],
                                     expected_root + "/snapshots/%s.json" % SHORT_BOOK)
                    self.assertEqual(added["storage_id"], "local_bookshelf.snapshot")
                    self.assertNotIn("bookshelf/snapshots/<book_id>.json", added["storage"])
                    self.assertEqual(added["entry"]["title"], "目录提示夹具")
                    self.assertNotIn('"_path"', json.dumps(added, ensure_ascii=False))

                    removed, _ = mcp("remove", book_id=SHORT_BOOK)
                    self.assertEqual(removed["note"],
                                     "已移除索引与元数据快照；已下载的离线 TXT 仍保留在原位置。")
                    self.assertNotIn("downloads/", removed["note"])
                    self.assertNotIn("bookshelf", removed["note"])
                    self.assertNotIn('"_path"', json.dumps(removed, ensure_ascii=False))

                    # Web has the same configured-location semantics and hints.
                    web_store = BookshelfStore(shelf_dir)
                    web_store.snapshot_book({"book_id": SHORT_BOOK, "title": "Web目录提示夹具",
                                             "author": "tester"}, raw={}, source="fixture")
                    web_list = WEB.api_bookshelf_list(web_store, {})
                    self.assertEqual(web_list["store"], expected_root + "/shelf.json")
                    self.assertTrue(web_list["store"].endswith("my_shelves/shelf.json"))
                    self.assertEqual(web_list["storage_id"], "local_bookshelf.index")
                    self.assertNotIn('"_path"', json.dumps(web_list, ensure_ascii=False))
                    web_remove = WEB.api_bookshelf_remove(web_store, SHORT_BOOK)
                    self.assertIn("原位置", web_remove["note"])
                    self.assertNotIn("downloads/", web_remove["note"])
                    self.assertNotIn("bookshelf", web_remove["note"])
                    self.assertNotIn('"_path"', json.dumps(web_remove, ensure_ascii=False))
            finally:
                MCP._SHELF_STORE = old_store

        # UI/docs static guards for the corrected directory wording and
        # old-success-affordance (browser behavior is separately re-verified).
        app_js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        for needle in ("previousOfflineSuccess", "offlineFileAvailable",
                       "下载已保存 TXT", "仍保留在原位置", "本次重存失败 · 旧 TXT 可用",
                       "位置由启动配置决定"):
            self.assertIn(needle, app_js, "app.js missing R1/R2 wording: %s" % needle)
        for stale in ("bookshelf/shelf.json · snapshots/", "保留在 downloads/",
                      "保存到本地 bookshelf/", "本地路径 bookshelf/ 与 downloads/"):
            self.assertNotIn(stale, app_js, "app.js still claims fixed path: %s" % stale)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("--port 8766", readme)
        self.assertIn("默认值仍为 8765", readme)
        self.assertIn("移出书架", readme)
        mcp_doc = (ROOT / "MCP_AND_SKILL.md").read_text(encoding="utf-8")
        self.assertIn("list/get 不写入", mcp_doc.replace("`", ""))
        self.assertIn("不会删除已下载 TXT", mcp_doc)
        for action in ("add", "remove", "save_offline"):
            self.assertIn(action, mcp_doc)
        self.assertNotIn("除下载工具外只读", mcp_doc.replace("`", ""))
        print("[R2] 自定义目录 list/add/remove/Web 提示准确且不泄露 _path；UI/README/MCP 边界文字已同步")

    def test_A16_docs_and_versions_consistent(self):
        ensure_dist()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ("FANQIE_BOOKSHELF_DIR", "FANQIE_DOWNLOAD_DIR",
                       "build_agent_packages.py", "--check", "docs/AGENT_DELIVERY_REPORT.md",
                       "fanqie-agent.zip", "fanqie-cli-skill.zip", "fanqie-novel"):
            self.assertIn(needle, readme, "README 缺少交付说明：%s" % needle)
        report = ROOT / "docs" / "AGENT_P1_P2_DELIVERY_REPORT.md"
        self.assertTrue(report.is_file(), "缺少改造报告")
        report_text = report.read_text(encoding="utf-8")
        for i in range(1, 17):
            self.assertRegex(report_text, r"A%02d" % i, "报告缺少 A%02d" % i)
        self.assertIn("1.2.0", report_text)
        self.assertIn("0.5.0", report_text)
        rework_report = ROOT / "docs" / "AGENT_P1_P2_REWORK_1.2.1.md"
        self.assertTrue(rework_report.is_file(), "缺少 1.2.1 返工报告")
        rework_text = rework_report.read_text(encoding="utf-8")
        self.assertIn("1.2.1", rework_text)
        self.assertIn("0.5.1", rework_text)
        rework_matrix_rows = re.findall(
            r"(?m)^\| ((?:B|C|R)\d{2}) \|", rework_text)
        self.assertEqual(rework_matrix_rows,
                         ["B%02d" % i for i in range(1, 13)]
                         + ["C%02d" % i for i in range(1, 6)]
                         + ["R%02d" % i for i in range(1, 6)],
                         "1.2.1 返工报告必须逐行包含 22 项验收矩阵")
        expected_matrix = (["B%02d" % i for i in range(1, 13)]
                           + ["C%02d" % i for i in range(1, 6)]
                           + ["R%02d" % i for i in range(1, 6)])
        matrix_rows = re.findall(r"(?m)^\| ((?:B|C|R)\d{2}) \|", report_text)
        self.assertEqual(matrix_rows, expected_matrix,
                         "P1/P2 报告必须逐行包含 SPEC 的 B01-B12/C01-C05/R01-R05")
        for line in report_text.splitlines():
            match = re.match(r"^\| ((?:B|C|R)\d{2}) \|", line)
            if not match:
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            self.assertGreaterEqual(len(cells), 7, "验收矩阵列不足：%s" % match.group(1))
            self.assertIn(cells[4], ("通过", "失败", "受阻", "未执行"),
                          "验收矩阵状态不符合 SPEC：%s=%s" % (match.group(1), cells[4]))
        manifest = json.loads((DIST / STANDARD_MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(manifest["release_version"], "1.3.0")
        self.assertEqual(manifest["mcp_version"], "0.6.0")
        self.assertEqual(manifest["artifact_type"], "agent-standard")
        zips = {p.name for p in DIST.glob("*.zip")}
        self.assertEqual(zips, {STANDARD_ZIP, COMPAT_ZIP})
        print("[A16] README 与交付报告含 A01–A16/版本/命令；dist 仅两个最终 ZIP；清单版本一致")


if __name__ == "__main__":
    unittest.main(verbosity=2)
