#!/usr/bin/env python3
"""Finite, serial, privacy-preserving live audit of the frozen fanqie-agent ZIP.

This runner launches only the stdio MCP server extracted from the frozen ZIP.
It never imports the source checkout or enables a DSH bundle. All writable
runtime state is redirected into an isolated temporary directory and removed
before the final evidence is written.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

AUDIT_ID = "supplement_formal_zip_live"
EXPECTED_SHA256 = "9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445"
EXPECTED_BYTES = 128137
EXPECTED_TOOLS = [
    "catalog", "app_rank", "web_rank", "categories", "app_category_books",
    "web_category_books", "recommend", "search", "book_detail",
    "batch_book_detail", "book_comments", "export_books", "local_bookshelf",
    "download_book", "download_job",
]
CHECK_IDS = [
    "package_identity", "isolated_launch", "stdio_initialize_and_tools",
    "catalog", "search_pages_2", "book_comments_pages_2",
    "book_detail_title_score", "book_detail_stats", "batch_book_detail_dedup",
    "export_json_csv_overwrite", "download_job_short_book", "final_ping",
    "clean_shutdown", "final_zip_unchanged", "privacy_scan",
]
INTER_TOOL_DELAY = 0.8
RETRY_DELAY = 1.5
MAX_NETWORK_ATTEMPTS = 2
DOWNLOAD_POLL_INTERVAL = 1.0
DOWNLOAD_POLL_LIMIT = 60
AUDIT_WALL_TIMEOUT = 600

EVIDENCE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = EVIDENCE_DIR.parents[3]
ZIP_PATH = PROJECT_DIR / "dist" / "fanqie-agent.zip"
MANIFEST_PATH = PROJECT_DIR / "dist" / "fanqie-agent.manifest.json"
SUMMARY_PATH = EVIDENCE_DIR / "live_p1_p2_summary.json"
REPORT_PATH = EVIDENCE_DIR / "live_p1_p2_report.md"
HISTORY_DIR = EVIDENCE_DIR / "history"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class AuditAssertionError(Exception):
    def __init__(self, category: str):
        super().__init__(category)
        self.category = category


class PrerequisiteError(Exception):
    def __init__(self, category: str):
        super().__init__(category)
        self.category = category


class ToolFailure(Exception):
    def __init__(self, tool: str, category: str, attempts: int):
        super().__init__(category)
        self.tool = tool
        self.category = category
        self.attempts = attempts


def require(condition: bool, category: str) -> None:
    if not condition:
        raise AuditAssertionError(category)


def finite_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def finite_score_value(value: Any) -> float | int | None:
    """Accept finite numbers and the package's normalized decimal strings."""
    if finite_number(value):
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", value.strip()):
        try:
            parsed = float(value.strip())
        except (OverflowError, ValueError):
            return None
        return parsed if math.isfinite(parsed) else None
    return None


def score_category(value: Any) -> str:
    numeric = finite_score_value(value)
    if numeric is None:
        return "invalid"
    if numeric == 0:
        return "zero"
    return "positive" if numeric > 0 else "negative"


def safe_error_code(value: Any) -> str:
    """Return only a bounded stable code, never raw error text."""
    if isinstance(value, dict):
        for key in ("code", "error_code", "category", "error"):
            item = value.get(key)
            if isinstance(item, str):
                match = re.search(r"[a-z][a-z0-9_]{2,63}", item.lower())
                if match:
                    return match.group(0)
        return "tool_error"
    text = str(value or "")
    for code in (
        "target_exists", "snapshot_not_found", "snapshot_expired",
        "partial_not_allowed", "upstream_error", "http_error", "timeout",
        "invalid_response", "manager_closed", "directory_busy",
        "duplicate_conflict", "queue_full", "unknown_job",
    ):
        if code in text.lower():
            return code
    match = re.search(r"[a-z][a-z0-9_]{2,63}", text.lower())
    return match.group(0) if match else "tool_error"


class MCPProcess:
    def __init__(self, command: str, args: list[str], cwd: Path, env: dict[str, str],
                 wall_timeout: int = AUDIT_WALL_TIMEOUT):
        self.command = command
        self.args = args
        self.cwd = cwd
        self.env = env
        self.deadline = time.monotonic() + wall_timeout
        self.proc = subprocess.Popen(
            [command, *args], cwd=str(cwd), env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8",
            errors="replace", bufsize=1,
        )
        self.lines: queue.Queue[str] = queue.Queue()
        self.stderr_lines: list[str] = []
        self.stdout_line_count = 0
        self.non_json_stdout_line_count = 0
        self.request_id = 0
        self.jsonrpc_request_count = 0
        self.tool_call_count = 0
        self.tool_calls_by_name: dict[str, int] = {}
        self.last_tool_finished = 0.0
        self._stdout_thread = threading.Thread(target=self._read_stdout, daemon=True)
        self._stderr_thread = threading.Thread(target=self._read_stderr, daemon=True)
        self._stdout_thread.start()
        self._stderr_thread.start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.stdout_line_count += 1
            self.lines.put(line.rstrip("\r\n"))

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self.stderr_lines.append(line.rstrip("\r\n"))

    def _send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _read_response(self, request_id: int, timeout: float) -> dict[str, Any]:
        deadline = min(time.monotonic() + timeout, self.deadline)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                category = "overall_timeout" if time.monotonic() >= self.deadline else "timeout"
                raise ToolFailure("stdio", category, 1)
            try:
                line = self.lines.get(timeout=remaining)
            except queue.Empty:
                raise ToolFailure("stdio", "timeout", 1) from None
            if not line.strip():
                self.non_json_stdout_line_count += 1
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                self.non_json_stdout_line_count += 1
                continue
            if not isinstance(message, dict):
                self.non_json_stdout_line_count += 1
                continue
            if message.get("id") == request_id:
                return message
            # Notifications and unrelated messages are ignored without retention.

    def rpc(self, method: str, params: dict[str, Any], timeout: float = 90.0) -> dict[str, Any]:
        self.request_id += 1
        request_id = self.request_id
        self.jsonrpc_request_count += 1
        self._send({
            "jsonrpc": "2.0", "id": request_id,
            "method": method, "params": params,
        })
        return self._read_response(request_id, timeout)

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    @staticmethod
    def _payload(result: dict[str, Any]) -> Any:
        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            return structured
        content = result.get("content")
        if isinstance(content, list):
            texts = [item.get("text") for item in content
                     if isinstance(item, dict) and item.get("type") == "text"
                     and isinstance(item.get("text"), str)]
            if len(texts) == 1:
                text = texts[0]
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return text
            if texts:
                return "\n".join(texts)
        return result

    def call_tool(
        self, name: str, arguments: dict[str, Any], *,
        timeout: float = 90.0, attempts: int = 1,
        allow_error: bool = False, poll: bool = False,
    ) -> tuple[Any, bool]:
        last_category = "tool_error"
        for attempt in range(1, attempts + 1):
            if not poll:
                delay = INTER_TOOL_DELAY - (time.monotonic() - self.last_tool_finished)
                if delay > 0:
                    time.sleep(delay)
            elif attempt > 1:
                time.sleep(RETRY_DELAY)
            self.tool_call_count += 1
            self.tool_calls_by_name[name] = self.tool_calls_by_name.get(name, 0) + 1
            try:
                response = self.rpc("tools/call", {"name": name, "arguments": arguments}, timeout)
            finally:
                self.last_tool_finished = time.monotonic()
            if "error" in response:
                last_category = safe_error_code(response.get("error"))
                if attempt < attempts:
                    time.sleep(RETRY_DELAY)
                    continue
                if allow_error:
                    return {"error": last_category}, True
                raise ToolFailure(name, last_category, attempts)
            result = response.get("result")
            if not isinstance(result, dict):
                last_category = "invalid_response"
                if attempt < attempts:
                    time.sleep(RETRY_DELAY)
                    continue
                if allow_error:
                    return {"error": last_category}, True
                raise ToolFailure(name, last_category, attempts)
            is_error = bool(result.get("isError"))
            payload = self._payload(result)
            if is_error:
                last_category = safe_error_code(payload)
                if allow_error:
                    return payload, True
                if attempt < attempts:
                    time.sleep(RETRY_DELAY)
                    continue
                raise ToolFailure(name, last_category, attempts)
            return payload, False
        raise ToolFailure(name, last_category, attempts)

    def shutdown(self) -> dict[str, Any]:
        if self.proc.stdin is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        try:
            returncode = self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                returncode = self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                returncode = self.proc.wait(timeout=10)
        self._stdout_thread.join(timeout=5)
        self._stderr_thread.join(timeout=5)
        return {
            "returncode": returncode,
            "stderr_empty": len(self.stderr_lines) == 0,
            "stderr_line_count": len(self.stderr_lines),
            "stdout_line_count": self.stdout_line_count,
            "non_json_stdout_line_count": self.non_json_stdout_line_count,
        }


def verify_package(temp_root: Path) -> tuple[dict[str, Any], Path, dict[str, str], list[str]]:
    actual_bytes = ZIP_PATH.stat().st_size
    actual_hash = sha256_file(ZIP_PATH)
    require(actual_bytes == EXPECTED_BYTES, "zip_size_mismatch")
    require(actual_hash == EXPECTED_SHA256, "zip_hash_mismatch")

    extract_root = temp_root / "extracted"
    extract_root.mkdir(parents=True, exist_ok=True)
    unsafe_entries: list[str] = []
    with zipfile.ZipFile(ZIP_PATH) as zf:
        infos = zf.infolist()
        for info in infos:
            name = info.filename
            normalized = name.replace("\\", "/")
            if (not normalized or normalized.startswith("/")
                    or re.match(r"^[A-Za-z]:", normalized)
                    or ".." in Path(normalized).parts
                    or "\\" in name):
                unsafe_entries.append(normalized)
                continue
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                unsafe_entries.append(normalized)
        require(not unsafe_entries, "unsafe_zip_entry")
        zf.extractall(extract_root)

    package_root = extract_root / "fanqie-agent"
    require(package_root.is_dir(), "package_root_missing")
    internal_manifest_bytes = (package_root / "manifest.json").read_bytes()
    external_manifest_bytes = MANIFEST_PATH.read_bytes()
    require(internal_manifest_bytes == external_manifest_bytes, "manifest_copy_mismatch")
    manifest = json.loads(internal_manifest_bytes.decode("utf-8"))
    require(manifest.get("root") == "fanqie-agent", "manifest_root_mismatch")
    require(manifest.get("release_version") == "1.2.0", "release_version_mismatch")
    require(manifest.get("mcp_version") == "0.5.0", "mcp_version_mismatch")

    verified = 0
    for entry in manifest.get("files", []):
        rel = entry["path"]
        path = package_root / rel
        require(path.is_file(), "manifest_file_missing")
        data = path.read_bytes()
        require(len(data) == entry["bytes"], "manifest_size_mismatch")
        require(sha256_bytes(data) == entry["sha256"], "manifest_hash_mismatch")
        verified += 1
    require(verified == manifest.get("file_count"), "manifest_count_mismatch")

    mcp_config = json.loads((package_root / ".mcp.json").read_text(encoding="utf-8"))
    server = mcp_config["mcpServers"]["fanqie"]
    require(server.get("type") == "stdio", "mcp_transport_mismatch")
    command = server.get("command")
    args = server.get("args")
    require(isinstance(command, str) and command, "mcp_command_missing")
    require(isinstance(args, list) and all(isinstance(x, str) for x in args),
            "mcp_args_invalid")

    regular_files = [p for p in package_root.rglob("*") if p.is_file()]
    package = {
        "artifact": "fanqie-agent.zip",
        "bytes": actual_bytes,
        "sha256": actual_hash,
        "root": "fanqie-agent",
        "zip_entry_count": len(infos),
        "extracted_regular_file_count": len(regular_files),
        "unsafe_zip_entry_count": 0,
        "manifest_file_count": manifest.get("file_count"),
        "manifest_entries_verified": verified,
        "all_manifest_hashes_match": True,
        "internal_manifest_matches_dist_manifest": True,
        "release_version": manifest.get("release_version"),
        "mcp_version": manifest.get("mcp_version"),
    }
    return package, package_root, {"command": command, "args": args}, [str(p.relative_to(package_root)) for p in regular_files]


def sanitized_environment(temp_root: Path) -> tuple[dict[str, str], dict[str, Any]]:
    env = os.environ.copy()
    inherited_fanqie = sorted(k for k in env if k.upper().startswith("FANQIE_"))
    inherited_pythonpath = "PYTHONPATH" in env
    for key in list(env):
        if key.upper().startswith("FANQIE_") or key.upper() == "PYTHONPATH":
            env.pop(key, None)
    state = temp_root / "state"
    home = temp_root / "home"
    tmp = temp_root / "tmp"
    for path in (state, home, tmp, state / "downloads", state / "exports", state / "jobs"):
        path.mkdir(parents=True, exist_ok=True)
    env.update({
        "FANQIE_DEVICE_CACHE": str(state / "device.json"),
        "FANQIE_BOOKSHELF_DIR": str(state / "bookshelf"),
        "FANQIE_DOWNLOAD_DIR": str(state / "downloads"),
        "FANQIE_EXPORT_DIR": str(state / "exports"),
        "FANQIE_JOB_DIR": str(state / "jobs"),
        "HOME": str(home),
        "USERPROFILE": str(home),
        "TMP": str(tmp),
        "TEMP": str(tmp),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "PYTHONNOUSERSITE": "1",
    })
    facts = {
        "sanitization_applied": True,
        "inherited_fanqie_prefix_present": bool(inherited_fanqie),
        "inherited_pythonpath_present": inherited_pythonpath,
        "fanqie_prefix_removed_count": len(inherited_fanqie),
        "pythonpath_removed": inherited_pythonpath,
        "inherited_fanqie_prefix_remaining_count": 0,
        "audit_injected_fanqie_prefix_count": sum(1 for k in env if k.upper().startswith("FANQIE_")),
        "pythonpath_remaining": "PYTHONPATH" in env,
        "pythonioencoding": env.get("PYTHONIOENCODING"),
        "pythonnousersite": env.get("PYTHONNOUSERSITE"),
        "runtime_state_isolated": True,
        "dsh_bundle_enabled": False,
    }
    return env, facts


def preserve_history() -> dict[str, Any]:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    preserved: list[str] = []
    for source, target_name in (
        (SUMMARY_PATH, "live_p1_p2_summary.pre_9bb3c75d.json"),
        (REPORT_PATH, "live_p1_p2_report.pre_9bb3c75d.md"),
    ):
        target = HISTORY_DIR / target_name
        if source.exists() and not target.exists():
            shutil.copy2(source, target)
        if target.exists():
            preserved.append(target.name)
    note = (
        "# 审计历史\n\n"
        "- 124825 bytes / SHA-256 919d91bf29523a883c2807aa80b8a736206de1f752c323213d7e15e3f5492cd2：旧正式包样本，已被后续冻结包取代。\n"
        "- 127282 bytes / SHA-256 b6e2ce90158e6e8c2a8a71095ef4d286001a3d8f328cc0361cef129e5f8abe7f：发现 download_jobs close/submit 跨进程竞态后暂停，未形成最终 live 结论。\n"
        "- 128137 bytes / SHA-256 9bb3c75df80b902ea164ea9e26d9ef235bf52189b95b87b5ba168f674a763445：当前冻结包；本目录外的 summary/report 为唯一当前结论。\n"
    )
    note_path = HISTORY_DIR / "README.md"
    note_path.write_text(note, encoding="utf-8")
    return {"preserved_files": preserved, "note": "history/README.md"}


def field_set(rows: list[Any]) -> list[list[str]]:
    result: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
    for row in rows:
        if isinstance(row, dict):
            key = tuple(sorted(row.keys()))
            if key not in seen:
                seen.add(key)
                result.append(list(key))
    return result


def privacy_scan(texts: dict[str, str]) -> dict[str, Any]:
    joined = "\n".join(texts.values())
    sensitive_kv = re.findall(
        r"(?i)(?:token|cookie|authorization|passback|search_id|session_id|snapshot_id|job_id|device_id|install_id)"
        r"\s*[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{8,}",
        joined,
    )
    windows_paths = re.findall(r"(?i)[A-Za-z]:[\\/][^\s\"'<>]+", joined)
    unc_paths = re.findall(r"\\\\[^\s\"'<>]+", joined)
    private_fragments = re.findall(r"(?i)(?:\\\\Users\\\\|/Users/|开发目录|lenovo)", joined)
    long_numeric_ids = re.findall(r"(?<![A-Za-z0-9])\d{12,}(?![A-Za-z0-9])", joined)

    def walk(value: Any) -> int:
        if isinstance(value, dict):
            hits = 0
            for key, item in value.items():
                if key in {"text", "abstract", "content", "body", "raw", "preview",
                           "chapter_text", "review_text"} and item not in (None, "", [], {}):
                    hits += 1
                hits += walk(item)
            return hits
        if isinstance(value, list):
            return sum(walk(item) for item in value)
        return 0

    # The generated summary is scanned structurally after it is built. This
    # text-level pass covers both JSON and Markdown without retaining matches.
    raw_text_fields = 0
    return {
        "scanned_file_count": len(texts),
        "sensitive_key_value_hits": len(sensitive_kv),
        "absolute_path_hits": len(windows_paths) + len(unc_paths),
        "private_path_fragment_hits": len(private_fragments),
        "long_numeric_id_hits": len(long_numeric_ids),
        "raw_text_field_hits": raw_text_fields,
        "all_zero": not (sensitive_kv or windows_paths or unc_paths
                         or private_fragments or long_numeric_ids or raw_text_fields),
    }


def structural_raw_text_hits(value: Any) -> int:
    if isinstance(value, dict):
        total = 0
        for key, item in value.items():
            if key in {"text", "abstract", "content", "body", "raw", "preview",
                       "chapter_text", "review_text"} and item not in (None, "", [], {}):
                total += 1
            total += structural_raw_text_hits(item)
        return total
    if isinstance(value, list):
        return sum(structural_raw_text_hits(item) for item in value)
    return 0


class AuditRun:
    def __init__(self, temp_root: Path, package: dict[str, Any], launch: dict[str, str], env_facts: dict[str, Any]):
        self.temp_root = temp_root
        self.package = package
        self.launch = launch
        self.env_facts = env_facts
        self.checks: list[dict[str, Any]] = []
        self.mcp: MCPProcess | None = None
        self.fixture_ids: list[str] = []
        self.reference_stats: dict[str, Any] = {}
        self.detail_stats_record: dict[str, int] = {}
        self.reference_detail_score: float | int | None = None
        self.search_snapshot_id: str | None = None
        self.export_records: list[dict[str, Any]] = []
        self.download_record: dict[str, Any] = {}
        self.shutdown_record: dict[str, Any] = {}
        self.catalog_record: dict[str, Any] = {}

    def add(self, check_id: str, status: str, headline: dict[str, Any] | None = None,
            error_category: str | None = None, error_type: str | None = None) -> None:
        item: dict[str, Any] = {"id": check_id, "status": status}
        if headline is not None:
            item["headline"] = headline
        if error_category:
            item["error_category"] = error_category
        if error_type:
            item["error_type"] = error_type
        self.checks.append(item)

    def run_check(self, check_id: str, fn: Callable[[], dict[str, Any]]) -> None:
        try:
            headline = fn()
            self.add(check_id, "pass", headline)
        except PrerequisiteError as exc:
            self.add(check_id, "blocked", error_category=exc.category)
        except ToolFailure as exc:
            self.add(check_id, "blocked", {
                "tool": exc.tool, "attempts": exc.attempts,
            }, exc.category)
        except AuditAssertionError as exc:
            self.add(check_id, "fail", error_category=exc.category)
        except Exception as exc:
            self.add(check_id, "fail", error_type=type(exc).__name__,
                     error_category="audit_harness_error")

    def prerequisite(self, condition: bool, category: str = "prerequisite_unavailable") -> None:
        if not condition:
            raise PrerequisiteError(category)

    def initialize(self) -> None:
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        response = self.mcp.rpc("initialize", {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "fanqie-final-live-audit", "version": "1.0"},
        }, timeout=30)
        require("error" not in response, "initialize_error")
        result = response.get("result", {})
        require(result.get("serverInfo", {}).get("name") == "fanqie-api", "server_name_mismatch")
        require(result.get("serverInfo", {}).get("version") == "0.5.0", "server_version_mismatch")
        self.mcp.notify("notifications/initialized")
        self.catalog_record = {
            "protocol_version": result.get("protocolVersion"),
            "server_name": result.get("serverInfo", {}).get("name"),
            "server_version": result.get("serverInfo", {}).get("version"),
            "capabilities": result.get("capabilities"),
            "instructions_present": bool(result.get("instructions")),
        }

    def tools(self) -> dict[str, Any]:
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        response = self.mcp.rpc("tools/list", {}, timeout=30)
        require("error" not in response, "tools_list_error")
        tools = response.get("result", {}).get("tools", [])
        names = [tool.get("name") for tool in tools if isinstance(tool, dict)]
        require(names == EXPECTED_TOOLS, "tool_names_mismatch")
        schemas_ok = all(
            isinstance(tool.get("inputSchema"), dict)
            and tool["inputSchema"].get("additionalProperties") is False
            for tool in tools
        )
        require(schemas_ok, "tool_schema_additional_properties_mismatch")
        return {
            **self.catalog_record,
            "tool_count": len(tools),
            "tool_names": names,
            "all_tool_schemas_additional_properties_false": schemas_ok,
        }

    def catalog(self) -> dict[str, Any]:
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        payload, is_error = self.mcp.call_tool("catalog", {}, timeout=30)
        require(not is_error and isinstance(payload, dict), "catalog_tool_error")
        counts = payload.get("counts", {})
        require(counts.get("app_ranks") == 65, "catalog_app_rank_count_mismatch")
        require(counts.get("groups") == 10, "catalog_group_count_mismatch")
        require(counts.get("search_tabs") == 10, "catalog_search_tab_count_mismatch")
        require(payload.get("server", {}).get("version") == "0.5.0", "catalog_version_mismatch")
        return {
            "server": payload.get("server"),
            "counts": counts,
            "app_rank_group_count": len(payload.get("app_rank_groups", [])),
            "app_rank_count": len(payload.get("app_ranks", [])),
            "unique_app_rank_key_count": len({x.get("key") for x in payload.get("app_ranks", []) if isinstance(x, dict)}),
        }

    def search(self) -> dict[str, Any]:
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        args = {
            "query": "修仙", "mode": "books", "tab_type": 3,
            "offset": 0, "pages": 2, "prepare_export": True, "detail": "brief",
        }
        payload, is_error = self.mcp.call_tool("search", args, timeout=90, attempts=MAX_NETWORK_ATTEMPTS)
        require(not is_error and isinstance(payload, dict), "search_tool_error")
        books = payload.get("books", [])
        require(isinstance(books, list) and len(books) == 20, "search_count_mismatch")
        ids = [str(book.get("book_id")) for book in books if isinstance(book, dict)]
        require(len(ids) == 20 and all(re.fullmatch(r"\d{6,}", x) for x in ids), "search_identity_invalid")
        require(len(set(ids)) == 20, "search_duplicate_ids")
        self.fixture_ids = ids[:2]
        summary = payload.get("page_summary", {})
        require(summary.get("pages_requested") == 2, "search_pages_requested_mismatch")
        require(summary.get("pages_fetched") == 2, "search_pages_fetched_mismatch")
        require(summary.get("received") == 20 and summary.get("unique") == 20,
                "search_page_summary_count_mismatch")
        require(summary.get("duplicates") == 0, "search_page_summary_duplicates")
        require(summary.get("partial") is False, "search_partial")
        require(summary.get("stop_reason") == "page_limit", "search_stop_reason_mismatch")
        resume = summary.get("resume") or {}
        require({"offset", "search_id", "passback", "query", "tab_type"}.issubset(resume),
                "search_resume_contract_mismatch")
        snapshot = payload.get("export_snapshot") or {}
        require(isinstance(snapshot.get("snapshot_id"), str) and snapshot["snapshot_id"],
                "search_snapshot_missing")
        require(snapshot.get("row_count") == 20 and snapshot.get("partial") is False,
                "search_snapshot_invalid")
        self.search_snapshot_id = snapshot["snapshot_id"]
        return {
            "parameters": {
                "query_present": True, "query_character_count": len(args["query"]),
                "mode": "books", "tab_type": 3, "offset": 0, "pages": 2,
                "prepare_export": True, "detail": "brief",
            },
            "source": payload.get("source"),
            "state_presence": {
                "search_id_present": bool(payload.get("search_id")),
                "passback_present": bool(payload.get("passback")),
                "next_offset_present": payload.get("next_offset") is not None,
                "has_more": payload.get("has_more"),
            },
            "page_summary": {
                "pages_requested": summary.get("pages_requested"),
                "pages_fetched": summary.get("pages_fetched"),
                "received": summary.get("received"),
                "duplicates": summary.get("duplicates"),
                "unique": summary.get("unique"),
                "stop_reason": summary.get("stop_reason"),
                "partial": summary.get("partial"),
                "failed_page": summary.get("failed_page"),
                "resume_present": bool(resume),
                "resume_field_set": sorted(resume.keys()),
            },
            "resume_contract_ok": True,
            "books": {
                "count": len(books),
                "book_id_present_count": len(ids),
                "unique_book_id_count": len(set(ids)),
                "duplicate_book_id_count": len(ids) - len(set(ids)),
                "book_field_sets": field_set(books),
            },
            "export_snapshot": {
                "present": True,
                "source": snapshot.get("source"),
                "rows": snapshot.get("row_count"),
                "row_count": snapshot.get("row_count"),
                "partial": snapshot.get("partial"),
                "failed_pages": len(snapshot.get("failed_pages", []) or []),
                "failed_items": len(snapshot.get("failed_items", []) or []),
            },
        }

    def comments(self) -> dict[str, Any]:
        self.prerequisite(bool(self.fixture_ids), "search_fixture_unavailable")
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        payload, is_error = self.mcp.call_tool("book_comments", {
            "book_id": self.fixture_ids[0], "sort": "smart", "count": 10,
            "pages": 2, "include_raw": False,
        }, timeout=90, attempts=MAX_NETWORK_ATTEMPTS)
        require(not is_error and isinstance(payload, dict), "comments_tool_error")
        comments = payload.get("comments", [])
        require(isinstance(comments, list) and len(comments) == 20, "comments_count_mismatch")
        ids = [str(item.get("comment_id")) for item in comments if isinstance(item, dict)]
        require(len(ids) == 20 and all(ids), "comments_identity_invalid")
        require(len(set(ids)) == 20, "comments_duplicate_ids")
        require(payload.get("stats_available") is True, "comments_stats_unavailable")
        require(isinstance(payload.get("score_count"), int), "comments_score_count_missing")
        require(isinstance(payload.get("comment_count"), int), "comments_comment_count_missing")
        summary = payload.get("page_summary", {})
        require(summary.get("pages_fetched") == 2 and summary.get("pages_requested") == 2,
                "comments_pages_mismatch")
        require(summary.get("received") == 20 and summary.get("unique") == 20,
                "comments_page_summary_count_mismatch")
        require(summary.get("duplicates") == 0 and summary.get("partial") is False,
                "comments_page_summary_invalid")
        require(summary.get("stop_reason") == "page_limit", "comments_stop_reason_mismatch")
        resume = summary.get("resume") or {}
        require({"book_id", "count", "cursor", "sort"}.issubset(resume),
                "comments_resume_contract_mismatch")
        self.reference_stats = {
            "score_count": payload.get("score_count"),
            "comment_count": payload.get("comment_count"),
        }
        return {
            "parameters": {
                "book_id_category": "search_fixture", "sort": "smart",
                "count": 10, "pages": 2, "include_raw": False,
            },
            "source": payload.get("source"),
            "channel": payload.get("channel"),
            "stats_available": payload.get("stats_available"),
            "score_count": payload.get("score_count"),
            "comment_count": payload.get("comment_count"),
            "total": payload.get("total"),
            "has_more": payload.get("has_more"),
            "next_cursor_present": bool(payload.get("next_cursor")),
            "page_summary": {
                "pages_requested": summary.get("pages_requested"),
                "pages_fetched": summary.get("pages_fetched"),
                "received": summary.get("received"),
                "duplicates": summary.get("duplicates"),
                "unique": summary.get("unique"),
                "stop_reason": summary.get("stop_reason"),
                "partial": summary.get("partial"),
                "failed_page": summary.get("failed_page"),
                "resume_present": bool(resume),
                "resume_field_set": sorted(resume.keys()),
            },
            "resume_contract_ok": True,
            "comments": {
                "count": len(comments),
                "comment_id_present_count": len(ids),
                "unique_comment_id_count": len(set(ids)),
                "duplicate_comment_id_count": len(ids) - len(set(ids)),
            },
        }

    def detail_title_score(self) -> dict[str, Any]:
        self.prerequisite(bool(self.fixture_ids), "search_fixture_unavailable")
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        payload, is_error = self.mcp.call_tool("book_detail", {
            "book_id": self.fixture_ids[0], "fields": ["title", "score"],
            "include_comments": False,
        }, timeout=90, attempts=MAX_NETWORK_ATTEMPTS)
        require(not is_error and isinstance(payload, dict), "detail_tool_error")
        book = payload.get("book", {})
        require(set(book.keys()) == {"book_id", "title", "score"}, "detail_projection_field_mismatch")
        require(all(book.get(k) not in (None, "") for k in ("book_id", "title", "score")),
                "detail_projection_value_missing")
        detail_score = finite_score_value(book.get("score"))
        require(detail_score is not None, "detail_score_invalid")
        self.reference_detail_score = detail_score
        category = score_category(detail_score)
        return {
            "parameters": {"book_id_category": "search_fixture", "fields": ["title", "score"]},
            "top_level_field_set": sorted(payload.keys()),
            "book_field_set": sorted(book.keys()),
            "nonnull_field_set": sorted(k for k, v in book.items() if v not in (None, "")),
            "field_type_names": sorted({type(v).__name__ for v in book.values()}),
            "score_type": type(book.get("score")).__name__,
            "score_category": category,
            "zero_semantics_self_check": {
                "zero_string_category": score_category("0"),
                "zero_number_category": score_category(0),
                "nan_category": score_category(float("nan")),
            },
            "score_positive": category == "positive",
            "score_zero": category == "zero",
            "score_negative": category == "negative",
            "score_count_present": "score_count" in book,
            "comment_count_present": "comment_count" in book,
            "warnings_present": bool(payload.get("warnings")),
        }

    def detail_stats(self) -> dict[str, Any]:
        self.prerequisite(bool(self.fixture_ids), "search_fixture_unavailable")
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        payload, is_error = self.mcp.call_tool("book_detail", {
            "book_id": self.fixture_ids[0], "fields": ["score_count", "comment_count"],
            "include_comments": True,
        }, timeout=90, attempts=MAX_NETWORK_ATTEMPTS)
        require(not is_error and isinstance(payload, dict), "detail_stats_tool_error")
        book = payload.get("book", {})
        require(set(book.keys()) == {"book_id", "score_count", "comment_count"},
                "detail_stats_projection_field_mismatch")
        require(isinstance(book.get("score_count"), int) and isinstance(book.get("comment_count"), int),
                "detail_stats_value_missing")
        self.detail_stats_record = {
            "score_count": book["score_count"],
            "comment_count": book["comment_count"],
        }
        score_count_match = book["score_count"] == self.reference_stats.get("score_count")
        comment_count_match = book["comment_count"] == self.reference_stats.get("comment_count")
        return {
            "parameters": {
                "book_id_category": "search_fixture",
                "fields": ["score_count", "comment_count"],
            },
            "top_level_field_set": sorted(payload.keys()),
            "book_field_set": sorted(book.keys()),
            "nonnull_field_set": sorted(k for k, v in book.items() if v is not None),
            "field_type_names": sorted({type(v).__name__ for v in book.values()}),
            "score_count": book.get("score_count"),
            "comment_count": book.get("comment_count"),
            "reference_score_count_match": score_count_match,
            "reference_comment_count_match": comment_count_match,
            "reference_score_count_delta": book["score_count"] - self.reference_stats.get("score_count", book["score_count"]),
            "reference_comment_count_delta": book["comment_count"] - self.reference_stats.get("comment_count", book["comment_count"]),
            "reference_stats_match": score_count_match and comment_count_match,
            "dynamic_stats_note": "Cross-request count changes are recorded, not treated as implementation failures.",
            "warnings_present": bool(payload.get("warnings")),
        }

    def batch_detail(self) -> dict[str, Any]:
        self.prerequisite(len(self.fixture_ids) == 2, "search_fixture_unavailable")
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        payload, is_error = self.mcp.call_tool("batch_book_detail", {
            "book_ids": [self.fixture_ids[0], self.fixture_ids[1], self.fixture_ids[0]],
            "fields": ["title", "score", "score_count", "comment_count"],
            "prepare_export": True,
        }, timeout=120, attempts=MAX_NETWORK_ATTEMPTS)
        require(not is_error and isinstance(payload, dict), "batch_tool_error")
        counts = {
            "requested_count": payload.get("requested_count"),
            "unique_count": payload.get("unique_count"),
            "ok_count": payload.get("ok_count"),
            "partial_count": payload.get("partial_count"),
            "failed_count": payload.get("failed_count"),
            "partial": payload.get("partial"),
        }
        require(counts == {
            "requested_count": 3, "unique_count": 2, "ok_count": 2,
            "partial_count": 0, "failed_count": 0, "partial": False,
        }, "batch_counts_mismatch")
        items = payload.get("items", [])
        require(len(items) == 2, "batch_item_count_mismatch")
        require(items[0].get("input_indices") == [0, 2] and items[1].get("input_indices") == [1],
                "batch_input_indices_mismatch")
        require([item.get("book_id") for item in items] == self.fixture_ids,
                "batch_identity_order_mismatch")
        expected_fields = {"book_id", "title", "score", "score_count", "comment_count"}
        for item in items:
            require(item.get("status") == "ok", "batch_item_status_mismatch")
            book = item.get("book", {})
            require(set(book.keys()) == expected_fields, "batch_projection_field_mismatch")
            require(all(book.get(k) not in (None, "") for k in expected_fields),
                    "batch_projection_value_missing")
            require(finite_score_value(book.get("score")) is not None, "batch_score_invalid")
        require(finite_score_value(items[0]["book"]["score"]) == self.reference_detail_score,
                "batch_reference_detail_score_mismatch")
        snapshot = payload.get("export_snapshot") or {}
        require(snapshot.get("row_count") == 2 and snapshot.get("partial") is False,
                "batch_snapshot_invalid")
        detail_comparison = []
        for index, item in enumerate(items):
            if index == 0:
                book = item["book"]
                detail_comparison.append({
                    "ordinal": 1,
                    "score_count_match": book["score_count"] == self.detail_stats_record.get("score_count"),
                    "comment_count_match": book["comment_count"] == self.detail_stats_record.get("comment_count"),
                    "score_count_delta": book["score_count"] - self.detail_stats_record.get("score_count", book["score_count"]),
                    "comment_count_delta": book["comment_count"] - self.detail_stats_record.get("comment_count", book["comment_count"]),
                })
            else:
                detail_comparison.append({
                    "ordinal": index + 1,
                    "comparison_scope": "not_applicable_different_book",
                })
        return {
            "parameters": {
                "book_id_input_count": 3, "unique_book_id_count": 2,
                "duplicate_input_indices": [0, 2],
                "fields": ["title", "score", "score_count", "comment_count"],
                "prepare_export": True,
            },
            "source": payload.get("source"),
            "counts": counts,
            "items": [{
                "ordinal": index + 1,
                "input_indices": item.get("input_indices"),
                "status": item.get("status"),
                "book_field_set": sorted(item.get("book", {}).keys()),
                "nonnull_field_set": sorted(k for k, v in item.get("book", {}).items()
                                            if v not in (None, "")),
                "score_type": type(item.get("book", {}).get("score")).__name__,
                "score_category": score_category(item.get("book", {}).get("score")),
                "score_positive": score_category(item.get("book", {}).get("score")) == "positive",
                "score_zero": score_category(item.get("book", {}).get("score")) == "zero",
                "score_negative": score_category(item.get("book", {}).get("score")) == "negative",
                "score_count_nonnull": item.get("book", {}).get("score_count") is not None,
                "comment_count_nonnull": item.get("book", {}).get("comment_count") is not None,
                "error_code": None,
            } for index, item in enumerate(items)],
            "ordered_identity_match": True,
            "input_indices_contract_ok": True,
            "detail_stats_comparison": detail_comparison,
            "reference_stats_match": (
                detail_comparison[0]["score_count_match"]
                and detail_comparison[0]["comment_count_match"]
            ),
            "dynamic_stats_note": "Cross-request count changes are recorded, not treated as implementation failures.",
            "export_snapshot": {
                "present": True, "rows": snapshot.get("row_count"),
                "row_count": snapshot.get("row_count"), "partial": snapshot.get("partial"),
            },
        }

    def exports(self) -> dict[str, Any]:
        self.prerequisite(bool(self.search_snapshot_id), "search_snapshot_unavailable")
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        export_dir = self.temp_root / "state" / "exports"
        json_name = "supplement_formal_zip_live_search.json"
        csv_name = "supplement_formal_zip_live_search.csv"
        json_path = export_dir / json_name
        csv_path = export_dir / csv_name

        initial, is_error = self.mcp.call_tool("export_books", {
            "snapshot_id": self.search_snapshot_id, "format": "json",
            "filename": json_name, "overwrite": False, "allow_partial": False,
        }, timeout=30)
        require(not is_error and isinstance(initial, dict), "json_export_tool_error")
        require(initial.get("rows_written") == 20 and initial.get("partial") is False,
                "json_export_receipt_mismatch")
        require(json_path.is_file(), "json_export_file_missing")
        json_bytes = json_path.read_bytes()
        json_hash = sha256_bytes(json_bytes)
        rows = json.loads(json_bytes.decode("utf-8"))
        require(isinstance(rows, list) and len(rows) == 20, "json_export_row_count_mismatch")
        columns = sorted(rows[0].keys()) if rows and isinstance(rows[0], dict) else []
        require(len(columns) == 19, "json_export_column_count_mismatch")
        require(all(isinstance(row, dict) and sorted(row.keys()) == columns for row in rows),
                "json_export_columns_mismatch")
        require(len(json_bytes) == initial.get("bytes"), "json_export_bytes_mismatch")
        self.export_records.append({
            "kind": "json_initial", "filename": json_name, "format": "json",
            "rows_written": initial.get("rows_written"), "bytes": len(json_bytes),
            "sha256": json_hash, "source": initial.get("source"),
            "partial": initial.get("partial"), "columns": columns,
            "all_rows_same_columns": True,
        })

        sentinel = b"fanqie-audit-sentinel\n"
        sentinel_hash = sha256_bytes(sentinel)
        json_path.write_bytes(sentinel)
        _, refused = self.mcp.call_tool("export_books", {
            "snapshot_id": self.search_snapshot_id, "format": "json",
            "filename": json_name, "overwrite": False, "allow_partial": False,
        }, timeout=30, allow_error=True)
        require(refused, "json_default_overwrite_not_refused")
        require(json_path.read_bytes() == sentinel, "json_sentinel_not_preserved")

        restored, is_error = self.mcp.call_tool("export_books", {
            "snapshot_id": self.search_snapshot_id, "format": "json",
            "filename": json_name, "overwrite": True, "allow_partial": False,
        }, timeout=30)
        require(not is_error and isinstance(restored, dict), "json_overwrite_tool_error")
        require(sha256_bytes(json_path.read_bytes()) == json_hash,
                "json_explicit_overwrite_not_restored")
        self.export_records.append({
            "kind": "json_explicit_overwrite", "filename": json_name, "format": "json",
            "rows_written": restored.get("rows_written"), "bytes": restored.get("bytes"),
            "sha256": sha256_bytes(json_path.read_bytes()), "source": restored.get("source"),
            "partial": restored.get("partial"),
        })

        csv_receipt, is_error = self.mcp.call_tool("export_books", {
            "snapshot_id": self.search_snapshot_id, "format": "csv",
            "filename": csv_name, "overwrite": False, "allow_partial": False,
        }, timeout=30)
        require(not is_error and isinstance(csv_receipt, dict), "csv_export_tool_error")
        require(csv_receipt.get("rows_written") == 20 and csv_receipt.get("partial") is False,
                "csv_export_receipt_mismatch")
        require(csv_path.is_file(), "csv_export_file_missing")
        csv_bytes = csv_path.read_bytes()
        require(csv_bytes.startswith(b"\xef\xbb\xbf"), "csv_utf8_bom_missing")
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            csv_rows = list(csv.reader(fh))
        require(len(csv_rows) == 21, "csv_export_row_count_mismatch")
        csv_columns = csv_rows[0]
        require(len(csv_columns) == 19, "csv_export_column_count_mismatch")
        require(all(len(row) == len(csv_columns) for row in csv_rows),
                "csv_export_column_shape_mismatch")
        require(len(csv_bytes) == csv_receipt.get("bytes"), "csv_export_bytes_mismatch")
        self.export_records.append({
            "kind": "csv_initial", "filename": csv_name, "format": "csv",
            "rows_written": csv_receipt.get("rows_written"), "bytes": len(csv_bytes),
            "sha256": sha256_bytes(csv_bytes), "source": csv_receipt.get("source"),
            "partial": csv_receipt.get("partial"), "utf8_bom_present": True,
            "columns": csv_columns, "row_count_parsed": len(csv_rows) - 1,
            "all_rows_column_count_match": True,
            "escaped_cells": csv_receipt.get("escaped_cells"),
        })
        return {
            "snapshot_source": "app_search", "snapshot_partial": False,
            "json_rows": len(rows), "json_column_count": len(columns),
            "json_bytes": len(json_bytes), "json_sha256": json_hash,
            "default_overwrite_refused": refused,
            "sentinel_preserved": True, "sentinel_sha256": sentinel_hash,
            "explicit_overwrite_succeeded": True,
            "explicit_overwrite_restored_original": True,
            "csv_rows": len(csv_rows) - 1, "csv_column_count": len(csv_columns),
            "csv_bytes": len(csv_bytes), "csv_sha256": sha256_bytes(csv_bytes),
            "csv_utf8_bom_present": True,
            "filenames_use_required_label": json_name.startswith(AUDIT_ID)
                                              and csv_name.startswith(AUDIT_ID),
        }

    def download_job(self) -> dict[str, Any]:
        self.prerequisite(bool(self.fixture_ids), "search_fixture_unavailable")
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        output_dir = self.temp_root / "state" / "downloads"
        submit, is_error = self.mcp.call_tool("download_job", {
            "action": "submit", "book_id": self.fixture_ids[0],
            "start_chapter": 1, "end_chapter": 2, "indent": True,
            "output_dir": str(output_dir), "overwrite": False,
        }, timeout=30)
        require(not is_error and isinstance(submit, dict), "download_submit_tool_error")
        job_id = submit.get("job_id")
        require(isinstance(job_id, str) and job_id, "download_job_id_missing")
        statuses = [submit.get("status")]
        record = submit
        poll_count = 0
        for _ in range(DOWNLOAD_POLL_LIMIT):
            poll_count += 1
            time.sleep(DOWNLOAD_POLL_INTERVAL)
            record, is_error = self.mcp.call_tool("download_job", {
                "action": "get", "job_id": job_id,
            }, timeout=30, poll=True)
            require(not is_error and isinstance(record, dict), "download_get_tool_error")
            status = record.get("status")
            if status not in statuses:
                statuses.append(status)
            if status in {"succeeded", "partial", "failed", "cancelled", "interrupted"}:
                break
        else:
            raise AuditAssertionError("download_poll_limit_exceeded")
        require(record.get("status") == "succeeded", "download_terminal_status_not_succeeded")
        result = record.get("result") or {}
        require(result.get("chapters") == 2, "download_chapter_count_mismatch")
        require(result.get("missing") in (0, [], None), "download_missing_chapters")
        progress = record.get("progress") or {}
        require(progress.get("processed") == 2 and progress.get("total") == 2,
                "download_progress_mismatch")
        txt_files = list(output_dir.glob("*.txt"))
        require(len(txt_files) == 1, "download_txt_file_count_mismatch")
        txt_path = txt_files[0]
        data = txt_path.read_bytes()
        require(len(data) == result.get("bytes"), "download_bytes_mismatch")
        text = data.decode("utf-8")
        marker_1 = ("第1章" in text or "第一章" in text)
        marker_2 = ("第2章" in text or "第二章" in text)
        require(marker_1 and marker_2, "download_chapter_markers_missing")
        error = record.get("error")
        error_code = safe_error_code(error) if error else None
        self.download_record = {
            "submit_status": submit.get("status"),
            "job_id_present": True,
            "statuses_observed": statuses,
            "terminal_status": record.get("status"),
            "poll_count": poll_count,
            "progress": {"processed": progress.get("processed"), "total": progress.get("total")},
            "result_field_set": sorted(result.keys()),
            "error_code": error_code,
            "filename_present": bool(txt_path.name),
            "filename_sha256": sha256_bytes(txt_path.name.encode("utf-8")),
            "filename_extension": txt_path.suffix,
            "requested_range": {"start": 1, "end": 2},
            "chapters": result.get("chapters"),
            "missing": 0,
            "bytes": len(data),
            "bytes_match_receipt": True,
            "sha256": sha256_bytes(data),
            "utf8_valid": True,
            "chapter_1_marker_present": marker_1,
            "chapter_2_marker_present": marker_2,
            "txt_file_count": len(txt_files),
        }
        return {
            "parameters": {
                "book_id_category": "search_fixture", "start_chapter": 1,
                "end_chapter": 2, "indent": True,
                "output_dir_category": "isolated_temporary_directory", "overwrite": False,
            },
            **self.download_record,
        }

    def ping(self) -> dict[str, Any]:
        self.prerequisite(self.mcp is not None, "mcp_not_started")
        assert self.mcp is not None
        response = self.mcp.rpc("ping", {}, timeout=30)
        require("error" not in response, "ping_error")
        return {"result_empty_object": response.get("result") == {}}


def build_report(summary: dict[str, Any]) -> str:
    lines = [
        "# 正式 ZIP 匿名联网补充审计（脱敏摘要）",
        "",
        f"- 审计标签：`{summary['audit_id']}`",
        f"- 审计对象：`dist/fanqie-agent.zip`（{summary['package']['release_version']} / MCP {summary['package']['mcp_version']}）",
        f"- 最终 ZIP：**{summary['package']['bytes']} bytes**，SHA-256 `{summary['package']['sha256']}`",
        f"- 查询时间：{summary['started_at']} 至 {summary['finished_at']}（UTC；本地时区 UTC+08:00）",
        "- 启动方式：干净临时解压，按包内 `.mcp.json` 以包根为 cwd 启动 stdio JSON-RPC；未启用 DSH bundle。",
        f"- 请求策略：串行、有限页数、工具间延迟 {summary['method']['inter_tool_delay_seconds']}s、网络工具最多 {summary['method']['max_attempts_per_network_tool']} 次尝试、下载轮询间隔 {summary['method']['download_poll_interval_seconds']}s、整体审计上限 {summary['method']['audit_wall_timeout_seconds']}s；未并发访问上游。",
        f"- 总体结论：**{summary['overall']}**",
        "- 明细证据：`live_p1_p2_summary.json`",
        "",
        "## 逐项结果",
        "",
        "| 检查项 | 状态 | 关键证据 |",
        "|---|---|---|",
    ]
    for check in summary.get("checks", []):
        headline = check.get("headline", {})
        if check.get("error_category"):
            headline = {**headline, "error_category": check["error_category"]}
        if check.get("error_type"):
            headline = {**headline, "error_type": check["error_type"]}
        evidence = compact_json(headline) if headline else "—"
        lines.append(f"| {check['id']} | {check['status']} | {evidence} |")
    lines.extend([
        "",
        "## 制品哈希/字节数",
        "",
        f"- 正式 ZIP：{summary['package']['bytes']} bytes，SHA-256 `{summary['package']['sha256']}`。",
    ])
    for record in summary.get("artifacts", {}).get("exports", []):
        lines.append(
            f"- 导出 {record['kind']}：{record['bytes']} bytes，SHA-256 `{record['sha256']}`，{record['rows_written']} 行。"
        )
    download = summary.get("artifacts", {}).get("download")
    if download:
        lines.append(
            f"- 下载 TXT：{download.get('terminal_status')}，{download.get('bytes')} bytes，SHA-256 `{download.get('sha256')}`，{download.get('chapters')} 章，缺失 {download.get('missing')}。"
        )
    scan = summary.get("privacy_scan", {})
    lines.extend([
        "",
        "## 隐私扫描",
        "",
        f"- 扫描文件数：{scan.get('scanned_file_count', 0)}。",
        f"- 敏感键值、绝对路径、私人路径片段、长数字 ID、原始正文字段均无命中：{scan.get('all_zero', False)}。",
        "- 未记录 search_id/passback/cursor/session_id/snapshot_id/job_id 的值，未记录书评正文、小说正文、Cookie、设备数据或私人路径。",
        "- 导出文件与下载 TXT 仅在隔离临时目录用于核验，哈希后随临时目录清理；本目录只保留脱敏摘要与审计器。",
        "",
        "## 历史说明",
        "",
        "- 旧正式包 124825 bytes / `919d91bf29523a883c2807aa80b8a736206de1f752c323213d7e15e3f5492cd2` 的 summary/report 已保存在 `history/`，结论 superseded。",
        "- 中间候选 127282 bytes / `b6e2ce90158e6e8c2a8a71095ef4d286001a3d8f328cc0361cef129e5f8abe7f` 因 download_jobs close/submit 跨进程竞态暂停，未形成最终 live 结论。",
        f"- 当前冻结包 {summary['package']['bytes']} bytes / `{summary['package']['sha256']}` 为本报告唯一审计对象。",
        "",
        "## 限制",
        "",
        "- 单次有限匿名联网样本；动态数值不是 App UI 真值，也不代表永久可用性。",
        "- 仅验证包内 stdio MCP 入口，未启用 DSH bundle，未测试第三方宿主自然语言集成。",
        "- 下载仅核验第 1–2 章且不保留正文；仅用于个人学习、研究与备份。",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    started_at = utc_now()
    temp_root = Path(tempfile.mkdtemp(prefix="fanqie-final-live-"))
    run: AuditRun | None = None
    fatal_category: str | None = None
    fatal_status = "fail"
    try:
        package, package_root, launch, _files = verify_package(temp_root)
        run = AuditRun(temp_root, package, launch, {})
        run.add("package_identity", "pass", {
            "release_version": package["release_version"],
            "mcp_version": package["mcp_version"],
            "manifest_entries_verified": package["manifest_entries_verified"],
            "all_manifest_hashes_match": package["all_manifest_hashes_match"],
            "internal_manifest_matches_dist_manifest": package["internal_manifest_matches_dist_manifest"],
            "unsafe_zip_entry_count": package["unsafe_zip_entry_count"],
        })
        env, env_facts = sanitized_environment(temp_root)
        run.env_facts = env_facts
        run.mcp = MCPProcess(launch["command"], launch["args"], package_root, env)
        run.add("isolated_launch", "pass", {
            "cwd_is_package_root": True,
            "launch_config_source": "zip/.mcp.json",
            "launch_command": launch["command"],
            "launch_args": launch["args"],
            **env_facts,
        })
        run.run_check("stdio_initialize_and_tools", lambda: (
            run.initialize(), run.tools()
        )[1])
        run.run_check("catalog", run.catalog)
        run.run_check("search_pages_2", run.search)
        run.run_check("book_comments_pages_2", run.comments)
        run.run_check("book_detail_title_score", run.detail_title_score)
        run.run_check("book_detail_stats", run.detail_stats)
        run.run_check("batch_book_detail_dedup", run.batch_detail)
        run.run_check("export_json_csv_overwrite", run.exports)
        run.run_check("download_job_short_book", run.download_job)
        run.run_check("final_ping", run.ping)
    except AuditAssertionError as exc:
        fatal_category = exc.category
        if run is not None and not any(c["id"] == "package_identity" for c in run.checks):
            run.add("package_identity", "fail", error_category=exc.category)
    except ToolFailure as exc:
        fatal_category = exc.category
        fatal_status = "blocked"
    except Exception as exc:
        fatal_category = "audit_harness_error"
        if run is not None:
            run.add("fatal", "fail", error_type=type(exc).__name__, error_category=fatal_category)
    finally:
        if run is not None and run.mcp is not None:
            try:
                run.shutdown_record = run.mcp.shutdown()
                shutdown_ok = (
                    run.shutdown_record.get("returncode") == 0
                    and run.shutdown_record.get("non_json_stdout_line_count") == 0
                    and run.shutdown_record.get("stderr_line_count") == 0
                )
                run.add("clean_shutdown", "pass" if shutdown_ok else "fail", run.shutdown_record,
                        None if shutdown_ok else "unexpected_process_output")
            except Exception as exc:
                run.add("clean_shutdown", "fail", error_type=type(exc).__name__,
                        error_category="shutdown_error")
        shutil.rmtree(temp_root, ignore_errors=True)

    if run is None:
        summary = {
            "audit_id": AUDIT_ID, "started_at": started_at, "finished_at": utc_now(),
            "overall": fatal_status, "package": {
                "artifact": "fanqie-agent.zip", "bytes": EXPECTED_BYTES,
                "sha256": EXPECTED_SHA256,
            },
            "method": {}, "checks": [{
                "id": "package_identity", "status": fatal_status,
                "error_category": fatal_category or "audit_harness_error",
            }], "artifacts": {}, "privacy_scan": {},
        }
        SUMMARY_PATH.write_text(json_text(summary), encoding="utf-8")
        REPORT_PATH.write_text(build_report(summary), encoding="utf-8")
        return 1

    final_hash = sha256_file(ZIP_PATH)
    final_bytes = ZIP_PATH.stat().st_size
    unchanged = final_hash == EXPECTED_SHA256 and final_bytes == EXPECTED_BYTES
    run.add("final_zip_unchanged", "pass" if unchanged else "fail", {
        "bytes": final_bytes, "sha256": final_hash, "matches_frozen_identity": unchanged,
    })

    statuses = {check["id"]: check["status"] for check in run.checks}
    for check_id in CHECK_IDS:
        if check_id not in statuses and check_id != "privacy_scan":
            run.add(check_id, "blocked", error_category="not_run_after_fatal_error")
    if fatal_category:
        statuses = {check["id"]: check["status"] for check in run.checks}

    summary = {
        "audit_id": AUDIT_ID,
        "started_at": started_at,
        "finished_at": utc_now(),
        "overall": "pass",
        "package": run.package,
        "method": {
            "transport": "stdio JSON-RPC 2.0",
            "launch": "clean temporary extraction; package .mcp.json; package root cwd",
            "dsh_bundle_enabled": False,
            "inter_tool_delay_seconds": INTER_TOOL_DELAY,
            "retry_delay_seconds": RETRY_DELAY,
            "max_attempts_per_network_tool": MAX_NETWORK_ATTEMPTS,
            "download_poll_interval_seconds": DOWNLOAD_POLL_INTERVAL,
            "download_poll_limit": DOWNLOAD_POLL_LIMIT,
            "audit_wall_timeout_seconds": AUDIT_WALL_TIMEOUT,
            "stdio_request_timeout_seconds": {
                "default": 90, "initialize": 30, "tools_list": 30,
                "catalog": 30, "ping": 30, "export": 30,
                "download_submit_get": 30, "search_comments_detail": 90,
                "batch_book_detail": 120,
            },
            "parallel_network_calls": False,
            "tool_call_count": run.mcp.tool_call_count if run.mcp else 0,
            "jsonrpc_request_count": run.mcp.jsonrpc_request_count if run.mcp else 0,
            "tool_calls_by_name": run.mcp.tool_calls_by_name if run.mcp else {},
            "environment": run.env_facts,
            "shutdown": run.shutdown_record,
            "temporary_runtime_state_cleaned": not temp_root.exists(),
        },
        "checks": run.checks,
        "artifacts": {"exports": run.export_records, "download": run.download_record},
        "history": preserve_history(),
        "limitations": [
            "Single finite anonymous live sample; dynamic values are not App UI ground truth.",
            "No review text, novel text, cookies, device data, tokens, or private paths retained.",
            "Only the ZIP-contained stdio MCP entry was audited; no DSH bundle was enabled.",
        ],
    }
    if any(check["status"] == "fail" for check in run.checks):
        summary["overall"] = "fail"
    elif any(check["status"] == "blocked" for check in run.checks):
        summary["overall"] = "blocked"

    # Structural scan of the summary plus text scan of summary/report. Matches
    # are counted only; no matched value is ever written to evidence.
    summary["privacy_scan"] = {}
    report = build_report(summary)
    scan = privacy_scan({
        "live_p1_p2_summary.json": json_text(summary),
        "live_p1_p2_report.md": report,
    })
    scan["raw_text_field_hits"] = structural_raw_text_hits(summary)
    scan["all_zero"] = not any(scan[key] for key in (
        "sensitive_key_value_hits", "absolute_path_hits", "private_path_fragment_hits",
        "long_numeric_id_hits", "raw_text_field_hits",
    ))
    summary["privacy_scan"] = scan
    run.add("privacy_scan", "pass" if scan["all_zero"] else "fail", scan)
    summary["checks"] = run.checks
    if any(check["status"] == "fail" for check in run.checks):
        summary["overall"] = "fail"
    elif summary["overall"] == "pass" and any(check["status"] == "blocked" for check in run.checks):
        summary["overall"] = "blocked"
    summary["finished_at"] = utc_now()
    report = build_report(summary)

    final_scan = privacy_scan({
        "live_p1_p2_summary.json": json_text(summary),
        "live_p1_p2_report.md": report,
    })
    final_scan["raw_text_field_hits"] = structural_raw_text_hits(summary)
    final_scan["all_zero"] = not any(final_scan[key] for key in (
        "sensitive_key_value_hits", "absolute_path_hits", "private_path_fragment_hits",
        "long_numeric_id_hits", "raw_text_field_hits",
    ))
    if not final_scan["all_zero"]:
        summary["overall"] = "fail"
        summary["privacy_scan"] = final_scan
        for check in summary["checks"]:
            if check["id"] == "privacy_scan":
                check["status"] = "fail"
                check["headline"] = final_scan
        report = build_report(summary)

    SUMMARY_PATH.write_text(json_text(summary), encoding="utf-8")
    REPORT_PATH.write_text(report, encoding="utf-8")

    # Read back the actual evidence and repeat the privacy gate.
    readback = privacy_scan({
        SUMMARY_PATH.name: SUMMARY_PATH.read_text(encoding="utf-8"),
        REPORT_PATH.name: REPORT_PATH.read_text(encoding="utf-8"),
    })
    readback["raw_text_field_hits"] = structural_raw_text_hits(
        json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    )
    readback["all_zero"] = not any(readback[key] for key in (
        "sensitive_key_value_hits", "absolute_path_hits", "private_path_fragment_hits",
        "long_numeric_id_hits", "raw_text_field_hits",
    ))
    if not readback["all_zero"]:
        summary["overall"] = "fail"
        summary["privacy_scan"] = readback
        for check in summary["checks"]:
            if check["id"] == "privacy_scan":
                check["status"] = "fail"
                check["headline"] = readback
        SUMMARY_PATH.write_text(json_text(summary), encoding="utf-8")
        REPORT_PATH.write_text(build_report(summary), encoding="utf-8")
        return 1

    print(compact_json({
        "audit_id": AUDIT_ID,
        "overall": summary["overall"],
        "zip_bytes": summary["package"]["bytes"],
        "zip_sha256": summary["package"]["sha256"],
        "checks": {check["id"]: check["status"] for check in summary["checks"]},
        "tool_call_count": summary["method"]["tool_call_count"],
        "jsonrpc_request_count": summary["method"]["jsonrpc_request_count"],
        "privacy_scan_all_zero": summary["privacy_scan"]["all_zero"],
        "temporary_runtime_state_cleaned": summary["method"]["temporary_runtime_state_cleaned"],
        "summary": SUMMARY_PATH.name,
        "report": REPORT_PATH.name,
    }))
    return 0 if summary["overall"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
