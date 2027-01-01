#!/usr/bin/env python3
"""Offline checks for the Antigravity plugin bundle (structure + stdio MCP)."""
from __future__ import annotations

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
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "antigravity-plugin" / "fanqie-novel"
EXPECTED_TOOLS = [
    "catalog", "app_rank", "web_rank", "categories",
    "app_category_books", "web_category_books", "recommend",
    "search", "book_detail", "batch_book_detail", "book_comments",
    "export_books", "local_bookshelf", "download_book", "download_job",
    "complete_rank", "author_works", "book_topics",
    "community_square", "book_circle",
]


def read_mcp_version() -> str:
    text = (ROOT / "fanqie_mcp.py").read_text(encoding="utf-8")
    match = re.search(r'^SERVER_VERSION = "([^"]+)"', text, re.MULTILINE)
    if not match:
        raise AssertionError("fanqie_mcp.py 缺少 SERVER_VERSION")
    return match.group(1)


def read_release_version() -> str:
    text = (ROOT / "tools" / "build_agent_packages.py").read_text(encoding="utf-8")
    match = re.search(r'^RELEASE_VERSION = "([^"]+)"', text, re.MULTILINE)
    if not match:
        raise AssertionError("build_agent_packages.py 缺少 RELEASE_VERSION")
    return match.group(1)


class PluginMcpProcess:
    def __init__(self, config: dict, plugin_root: Path, plugin_data: Path, cwd: Path):
        srv = config["mcpServers"]["fanqie"]
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("FANQIE_") and k != "PYTHONPATH"}
        for key, value in (srv.get("env") or {}).items():
            env[key] = str(value).replace("${PLUGIN_ROOT}", str(plugin_root)).replace(
                "${PLUGIN_DATA}", str(plugin_data))
        args = [str(arg).replace("${PLUGIN_ROOT}", str(plugin_root)).replace(
            "${PLUGIN_DATA}", str(plugin_data)) for arg in srv.get("args", [])]
        command = srv.get("command", "python")
        if command == "python":
            command = shutil.which("python") or sys.executable
        self.proc = subprocess.Popen(
            [command] + args, cwd=str(cwd), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", bufsize=1, env=env,
        )
        self._id = 0

    def close(self):
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
            if self.proc.poll() is None:
                try:
                    self.proc.wait(timeout=5)
                except Exception:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        finally:
            for stream in (self.proc.stdout, self.proc.stderr):
                try:
                    if stream and not stream.closed:
                        stream.close()
                except Exception:
                    pass

    def send(self, obj):
        self.proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None):
        self._id += 1
        rid = self._id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)
        line = self.proc.stdout.readline()
        if not line:
            err = self.proc.stderr.read()
            raise AssertionError("MCP 服务无响应（method=%s）：%s" % (method, err))
        resp = json.loads(line)
        if resp.get("id") != rid:
            raise AssertionError("响应 id 不匹配：%s (want %s)" % (resp, rid))
        return resp

    def call(self, name, arguments=None):
        resp = self.request("tools/call", {"name": name, "arguments": arguments or {}})
        result = resp.get("result")
        if result is None:
            raise AssertionError("tools/call 失败：%s" % resp)
        text = result["content"][0]["text"]
        if result.get("isError"):
            return result, None
        return result, json.loads(text)


class AntigravityPluginTests(unittest.TestCase):
    def test_structure_and_metadata(self):
        plugin = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["name"], "fanqie-novel")
        self.assertEqual(plugin["version"], read_release_version())
        self.assertTrue(plugin.get("displayName"))
        self.assertTrue(plugin.get("description"))

        cfg = json.loads((PLUGIN / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertEqual(list(cfg["mcpServers"]), ["fanqie"])
        srv = cfg["mcpServers"]["fanqie"]
        self.assertEqual(srv["command"], "python")
        self.assertEqual(srv["args"], ["-B", "-X", "utf8", "${PLUGIN_ROOT}/fanqie_mcp.py"])
        env = srv["env"]
        for key in ("FANQIE_BOOKSHELF_DIR", "FANQIE_DOWNLOAD_DIR",
                    "FANQIE_EXPORT_DIR", "FANQIE_JOB_DIR", "FANQIE_DEVICE_CACHE"):
            self.assertTrue(env[key].startswith("${PLUGIN_DATA}/"), key)
        for value in env.values():
            self.assertNotRegex(value, r"(?:[A-Za-z]:[\\/]|^/)")

        for rel in ("fanqie_mcp.py", "fanqie_api.py", "official_api.py",
                    "bookshelf_store.py", "fanqie_paths.py", "agent_exports.py",
                    "download_jobs.py", "detail_projection.py", "pua_tables.json",
                    "THIRD_PARTY_NOTICES.md", "licenses/GPL-3.0.txt",
                    "skills/fanqie-novel/SKILL.md", "assets/logo.svg"):
            self.assertTrue((PLUGIN / rel).is_file(), rel)
        for forbidden in ("bookshelf", "downloads", "exports", "jobs", ".cache", "__pycache__"):
            self.assertFalse((PLUGIN / forbidden).exists(), forbidden)

        sidecar = PLUGIN / "sidecars" / "status"
        for rel in ("sidecar.json", "main.mjs", "status-reader.mjs",
                    "index.html", "app.js", "styles.css"):
            self.assertTrue((sidecar / rel).is_file(), rel)
        sidecar_cfg = json.loads((sidecar / "sidecar.json").read_text(encoding="utf-8"))
        self.assertEqual(sidecar_cfg["command"], "node")
        self.assertEqual(sidecar_cfg["args"], ["main.mjs"])
        self.assertTrue(sidecar_cfg["has_web_ui"])
        entrypoints = [v.get("entrypoint") for v in sidecar_cfg["ui_config"]["views"]]
        self.assertIn("SIDECAR_UI_ENTRYPOINT_AUX_PANE", entrypoints)

    def test_mcp_stdio_from_plugin_isolated_dirs(self):
        cfg = json.loads((PLUGIN / "mcp_config.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="fanqie_ag_plugin_") as tmp:
            tmp_path = Path(tmp)
            data_dir = tmp_path / "plugin-data"
            cwd = tmp_path / "unrelated-cwd"
            cwd.mkdir()
            mcp = PluginMcpProcess(cfg, PLUGIN, data_dir, cwd)
            try:
                resp = mcp.request("initialize", {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "antigravity-plugin-test", "version": "0.1"},
                })
                self.assertEqual(resp["result"]["protocolVersion"], "2025-11-25")
                self.assertIn("tools", resp["result"]["capabilities"])
                mcp.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

                resp = mcp.request("tools/list", {})
                names = [tool["name"] for tool in resp["result"]["tools"]]
                self.assertEqual(names, EXPECTED_TOOLS)

                result, catalog = mcp.call("catalog")
                self.assertFalse(result["isError"])
                self.assertEqual(catalog["server"]["version"], read_mcp_version())
                self.assertEqual(catalog["counts"]["app_ranks"], 65)
                self.assertEqual(catalog["counts"]["groups"], 10)

                result, shelf = mcp.call("local_bookshelf", {"action": "list"})
                self.assertFalse(result["isError"])
                self.assertEqual(shelf.get("count"), 0)
                self.assertTrue((data_dir / "bookshelf").is_dir())
                self.assertFalse((PLUGIN / "bookshelf").exists())
                self.assertFalse((PLUGIN / ".cache").exists())
                self.assertFalse((PLUGIN / "__pycache__").exists())
            finally:
                mcp.close()

    def test_build_check_passes(self):
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8",
             str(ROOT / "tools" / "build_agent_packages.py"), "--check"],
            cwd=str(ROOT), capture_output=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_sidecar_http_api_with_isolated_data(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")

        class FakeWebHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/api/health":
                    body = json.dumps({"ok": True, "service": "fanqie-web", "version": "2.1"}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, *args):
                pass

        web_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeWebHandler)
        web_port = web_server.server_address[1]
        web_thread = threading.Thread(target=web_server.serve_forever, daemon=True)
        web_thread.start()

        with tempfile.TemporaryDirectory(prefix="fanqie_ag_sidecar_") as tmp:
            tmp_path = Path(tmp)
            plugin_data = tmp_path / "plugin_data"
            (plugin_data / "bookshelf").mkdir(parents=True)
            (plugin_data / "jobs").mkdir(parents=True)
            (plugin_data / "downloads").mkdir(parents=True)
            (plugin_data / "cache").mkdir(parents=True)
            (plugin_data / "bookshelf" / "shelf.json").write_text(json.dumps({
                "version": 1,
                "updated_at": 1798104407,
                "books": {
                    "7297316760233970688": {
                        "book_id": "7297316760233970688",
                        "title": "十日终焉",
                        "author": "杀虫队队员",
                        "category": "悬疑脑洞",
                        "score": 9.8,
                        "word_count_text": "300万字",
                        "added_at": 1798104400,
                        "offline": {
                            "status": "ready",
                            "last_success": {
                                "file": "十日终焉__7297316760233970688.txt",
                                "bytes": 12345,
                                "chapters": 100,
                                "_path": "C:\\secret\\private.txt",
                            },
                        },
                    },
                },
            }, ensure_ascii=False), encoding="utf-8")
            (plugin_data / "jobs" / "job-test-ok.json").write_text(json.dumps({
                "job_id": "job-test-ok",
                "book_id": "7297316760233970688",
                "status": "succeeded",
                "created_at": "2026-12-30T10:00:00Z",
                "finished_at": "2026-12-30T10:01:00Z",
                "progress": {"processed": 10, "total": 10},
                "result": {"filename": "十日终焉__7297316760233970688.txt", "chapters": 10, "missing": 0, "bytes": 12345},
                "error": None,
            }, ensure_ascii=False), encoding="utf-8")
            (plugin_data / "jobs" / "job-test-run.json").write_text(json.dumps({
                "job_id": "job-test-run",
                "book_id": "7350599113370520638",
                "status": "running",
                "created_at": "2026-12-30T10:02:00Z",
                "progress": {"processed": 2, "total": 8},
                "result": None,
                "error": None,
            }, ensure_ascii=False), encoding="utf-8")
            (plugin_data / "downloads" / "十日终焉__7297316760233970688.txt").write_text("synthetic", encoding="utf-8")
            (plugin_data / "cache" / "device.json").write_text("{\"device_id\":\"x\"}", encoding="utf-8")

            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            sidecar_port = sock.getsockname()[1]
            sock.close()

            env = {k: v for k, v in os.environ.items()
                   if not k.startswith("FANQIE_") and k != "PYTHONPATH"}
            env.update({
                "ANTIGRAVITY_LS_ADDRESS": "127.0.0.1:1",
                "ANTIGRAVITY_CSRF_TOKEN": "test-csrf",
                "ANTIGRAVITY_SIDECAR_WEB_PORT": str(sidecar_port),
                "ANTIGRAVITY_SIDECAR_UI_TOKEN": "test-token",
                "ANTIGRAVITY_EXECUTABLE_DATA_DIR": str(
                    tmp_path / "app_data" / "sidecar_data" / "fanqie-novel" / "status" / "data"
                ),
                "FANQIE_PLUGIN_DATA_DIR": str(plugin_data),
                "FANQIE_WEB_PORT": str(web_port),
            })
            sidecar_dir = PLUGIN / "sidecars" / "status"
            proc = subprocess.Popen(
                [node, str(sidecar_dir / "main.mjs")], cwd=str(sidecar_dir),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", env=env,
            )
            try:
                base = f"http://127.0.0.1:{sidecar_port}"
                status_data = None
                deadline = time.time() + 10
                last_err = None
                while time.time() < deadline:
                    if proc.poll() is not None:
                        out, err = proc.communicate(timeout=2)
                        raise AssertionError(f"sidecar exited early: {out}\n{err}")
                    try:
                        with urllib.request.urlopen(base + "/api/status", timeout=2) as resp:
                            if resp.status == 200:
                                status_data = json.loads(resp.read().decode("utf-8"))
                                break
                    except Exception as exc:  # noqa: BLE001
                        last_err = exc
                        time.sleep(0.2)
                self.assertIsNotNone(status_data, f"sidecar did not start: {last_err}")
                self.assertTrue(status_data["ok"])
                self.assertEqual(status_data["plugin"]["pluginVersion"], read_release_version())
                self.assertEqual(status_data["plugin"]["mcpVersion"], read_mcp_version())
                self.assertEqual(status_data["plugin"]["toolCount"], 20)
                self.assertEqual(len(status_data["plugin"]["tools"]), 20)
                self.assertTrue(status_data["mcp"]["configured"])
                self.assertEqual(Path(status_data["paths"]["bookshelf"]["path"]).resolve(),
                                 (plugin_data / "bookshelf").resolve())
                self.assertEqual(status_data["bookshelf"]["count"], 1)
                self.assertEqual(status_data["bookshelf"]["books"][0]["title"], "十日终焉")
                self.assertEqual(status_data["bookshelf"]["books"][0]["offline_status"], "ready")
                self.assertNotIn("_path", json.dumps(status_data, ensure_ascii=False))
                self.assertEqual(status_data["jobs"]["counts"]["total"], 2)
                self.assertEqual(status_data["jobs"]["counts"]["succeeded"], 1)
                self.assertEqual(status_data["jobs"]["counts"]["running"], 1)
                self.assertEqual(status_data["downloads"]["count"], 1)
                self.assertGreater(status_data["downloads"]["totalBytes"], 0)
                self.assertTrue(status_data["web"]["running"])
                self.assertEqual(status_data["web"]["version"], "2.1")

                with urllib.request.urlopen(base + "/", timeout=2) as resp:
                    html = resp.read().decode("utf-8")
                    self.assertIn("番茄小说", html)
                with urllib.request.urlopen(base + "/app.js", timeout=2) as resp:
                    app_js = resp.read().decode("utf-8")
                    self.assertIn("/api/status", app_js)
                with urllib.request.urlopen(base + "/styles.css", timeout=2) as resp:
                    css = resp.read().decode("utf-8")
                    self.assertIn("--accent", css)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                for stream in (proc.stdout, proc.stderr):
                    try:
                        if stream:
                            stream.close()
                    except Exception:
                        pass
        web_server.shutdown()
        web_server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
