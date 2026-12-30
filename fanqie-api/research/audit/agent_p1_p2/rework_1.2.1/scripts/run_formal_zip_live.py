#!/usr/bin/env python3
"""Isolated extraction + small real-network smoke of the formal 1.2.1 ZIP.

Small sample only: one brief rank page, one 2-page prepared rank export,
suggest omitted/pages=1/invalid, two-page comments, one batch projection.
No downloads, no user bookshelf writes.  Output is sanitized (no absolute
paths, credentials, comment text or book abstracts).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
REWORK = Path(__file__).resolve().parents[1]
OUT = REWORK / "live"
ZIP = ROOT / "dist" / "fanqie-agent.zip"


class Mcp:
    def __init__(self, argv, cwd, env):
        self.proc = subprocess.Popen(
            argv, cwd=str(cwd), env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", bufsize=1)
        self.next_id = 0

    def request(self, method, params=None, timeout=90):
        self.next_id += 1
        rid = self.next_id
        self.proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": rid, "method": method,
            "params": params if params is not None else {},
        }, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise AssertionError("MCP closed early: " + self.stderr()[-1000:])
        payload = json.loads(line)
        if payload.get("id") != rid:
            raise AssertionError("response id mismatch")
        return payload

    def notify(self, method, params=None):
        self.proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "method": method,
            "params": params if params is not None else {},
        }) + "\n")
        self.proc.stdin.flush()

    def initialize(self):
        response = self.request("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "fanqie-rework-live", "version": "1.2.1"},
        })
        self.server = response["result"].get("serverInfo") or {}
        self.notify("notifications/initialized")
        return self.server

    def tools(self):
        return self.request("tools/list", {})["result"]["tools"]

    def call_raw(self, name, arguments=None):
        result = self.request("tools/call", {
            "name": name, "arguments": arguments or {}})["result"]
        content = result.get("content") or []
        text = content[0].get("text") if content else ""
        try:
            payload = json.loads(text) if text else None
        except ValueError:
            payload = None
        return result, payload, text

    def tool(self, name, arguments=None):
        result, payload, text = self.call_raw(name, arguments)
        if result.get("isError"):
            raise AssertionError("%s isError: %s" % (name, text[:500]))
        return payload

    def stderr(self):
        if self.proc.poll() is None:
            return ""
        try:
            return self.proc.stderr.read()
        except Exception:
            return ""

    def close(self):
        if self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        return self.stderr()


def clean_env(temp: Path) -> dict:
    allowed = ("SystemRoot", "WINDIR", "PATH", "PATHEXT", "TEMP", "TMP",
               "COMSPEC", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
               "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA",
               "SYSTEMDRIVE")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env.pop("PYTHONPATH", None)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["FANQIE_EXPORT_DIR"] = str(temp / "exports")
    env["FANQIE_DOWNLOAD_DIR"] = str(temp / "downloads")
    env["FANQIE_BOOKSHELF_DIR"] = str(temp / "bookshelf")
    env["FANQIE_JOB_DIR"] = str(temp / "jobs")
    return env


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    started = datetime.now().astimezone().isoformat(timespec="seconds")
    checks = []

    def check(name, condition, detail=""):
        checks.append({"check": name, "passed": bool(condition),
                       "detail": detail})
        if not condition:
            raise AssertionError("%s failed: %s" % (name, detail))

    zip_before = sha(ZIP)
    summary = {
        "schema": "fanqie-agent-rework-1.2.1-formal-zip-live-v1",
        "started_at": started,
        "zip": {"bytes": ZIP.stat().st_size, "sha256": zip_before},
        "network": "live anonymous upstream (small sample)",
    }
    with tempfile.TemporaryDirectory(prefix="fanqie_rework_live_") as tmp_name:
        temp = Path(tmp_name)
        with zipfile.ZipFile(ZIP) as zf:
            zf.extractall(temp)
        pkg = temp / "fanqie-agent"
        mcp_cfg = json.loads((pkg / ".mcp.json").read_text(encoding="utf-8"))
        server = mcp_cfg["mcpServers"]["fanqie"]
        argv = [sys.executable] + [str(a) for a in server["args"]]
        env = clean_env(temp)
        proc = Mcp(argv, pkg, env)
        try:
            info = proc.initialize()
            summary["server"] = info
            check("stdio_initialize_version_0.5.1",
                  info.get("version") == "0.5.1", str(info.get("version")))
            tools = proc.tools()
            summary["tool_count"] = len(tools)
            summary["tool_names"] = [t["name"] for t in tools]
            check("stdio_15_tools", len(tools) == 15, str(len(tools)))

            catalog = proc.tool("catalog")
            summary["catalog"] = {
                "server_version": catalog.get("server", {}).get("version"),
                "groups": len(catalog.get("app_rank_groups") or []),
                "rank_keys": len(catalog.get("app_ranks") or []),
                "counts_app_ranks": (catalog.get("counts") or {}).get("app_ranks"),
            }
            check("catalog_version_0_5_1",
                  catalog.get("server", {}).get("version") == "0.5.1")
            check("catalog_10_groups_65_keys",
                  len(catalog.get("app_rank_groups") or []) == 10
                  and len(catalog.get("app_ranks") or []) == 65)

            t0 = time.monotonic()
            single = proc.tool("app_rank", {
                "rank": "app_recommend", "limit": 2, "detail": "brief"})
            summary["app_rank_brief"] = {
                "count": single.get("count"),
                "book_ids": [b.get("book_id") for b in single.get("books", [])],
                "first_keys": sorted((single.get("books") or [{}])[0].keys()),
                "elapsed_seconds": round(time.monotonic() - t0, 3),
            }
            first_id = (single.get("books") or [{}])[0].get("book_id")
            check("app_rank_live_nonempty", bool(first_id),
                  str(summary["app_rank_brief"]["count"]))
            for key in ("word_count", "read_count"):
                check("app_rank_brief_hides_" + key,
                      all(key not in b for b in single.get("books", [])))

            t0 = time.monotonic()
            prepared = proc.tool("app_rank", {
                "rank": "app_recommend", "limit": 2, "pages": 2,
                "detail": "brief", "prepare_export": True})
            exported = prepared.get("export_snapshot") or {}
            returned_ids = [b.get("book_id") for b in prepared.get("books", [])]
            summary["app_rank_pages_2_export"] = {
                "stop_reason": (prepared.get("page_summary") or {}).get("stop_reason"),
                "fetched_pages": (prepared.get("page_summary") or {}).get("pages_fetched"),
                "returned_count": len(prepared.get("books", [])),
                "snapshot_rows": exported.get("rows"),
                "snapshot_source": exported.get("source"),
                "elapsed_seconds": round(time.monotonic() - t0, 3),
            }
            check("rank_pages_2_prepare_snapshot",
                  bool(exported.get("snapshot_id")) and exported.get("rows") == len(returned_ids),
                  str(exported.get("rows")) + "/" + str(len(returned_ids)))
            export_path = pkg / "exports"  # not used; export dir is in clean env
            receipt = proc.tool("export_books", {
                "snapshot_id": exported.get("snapshot_id"),
                "format": "json",
                "filename": "rework121-live-brief.json",
            })
            exported_file = temp / "exports" / "rework121-live-brief.json"
            rows = json.loads(exported_file.read_text(encoding="utf-8"))
            summary["export_brief_json"] = {
                "rows": len(rows),
                "bytes": exported_file.stat().st_size,
                "receipt_source": receipt.get("source"),
                "word_count_is_null": all(r.get("word_count") is None for r in rows),
                "read_count_is_null": all(r.get("read_count") is None for r in rows),
                "book_ids_match_returned": [r.get("book_id") for r in rows] == returned_ids,
            }
            check("live_brief_export_no_hidden_fields",
                  all(r.get("word_count") is None and r.get("read_count") is None
                      for r in rows),
                  "word_count/read_count must be null")
            check("live_brief_export_ids_match",
                  [r.get("book_id") for r in rows] == returned_ids)
            check("live_export_written_in_isolated_dir",
                  exported_file.exists() and exported_file.stat().st_size == receipt.get("bytes"))

            # suggest: omitted / explicit pages=1 / explicit false / invalid
            t0 = time.monotonic()
            s_omit = proc.tool("search", {"query": "合成", "mode": "suggest"})
            s_one = proc.tool("search", {"query": "合成", "mode": "suggest", "pages": 1})
            s_false = proc.tool("search", {
                "query": "合成", "mode": "suggest", "prepare_export": False})
            summary["suggest"] = {
                "omitted": {"keys": sorted(s_omit.keys()),
                            "count": s_omit.get("count"),
                            "types": {k: type(v).__name__ for k, v in s_omit.items()}},
                "pages_1": {"keys": sorted(s_one.keys()),
                            "count": s_one.get("count")},
                "prepare_export_false": {"keys": sorted(s_false.keys()),
                                         "count": s_false.get("count")},
                "omitted_equals_pages_1": s_omit == s_one,
                "omitted_equals_false": s_omit == s_false,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
            }
            check("suggest_omitted_and_pages_1_keys_match",
                  sorted(s_omit.keys()) == sorted(s_one.keys())
                  and isinstance(s_omit.get("suggestions"), list)
                  and isinstance(s_one.get("suggestions"), list)
                  and isinstance(s_one.get("count"), int),
                  str(s_omit.get("count")))
            check("suggest_omitted_equals_pages_1_payload",
                  s_omit == s_one, "live suggestion payload differs")
            check("suggest_explicit_prepare_false_accepted",
                  s_omit == s_false and "export_snapshot" not in s_false)
            bad_result, _, bad_text = proc.call_raw("search", {
                "query": "合成", "mode": "suggest", "pages": 2})
            summary["suggest_pages_2"] = {
                "isError": bool(bad_result.get("isError")),
                "mentions_pages": "pages" in bad_text,
            }
            check("suggest_pages_2_rejected", bool(bad_result.get("isError")))
            bad_result2, _, bad_text2 = proc.call_raw("search", {
                "query": "合成", "mode": "suggest", "prepare_export": True})
            summary["suggest_prepare_true"] = {
                "isError": bool(bad_result2.get("isError")),
                "mentions_prepare_export": "prepare_export" in bad_text2,
            }
            check("suggest_prepare_true_rejected", bool(bad_result2.get("isError")))

            # comments: two pages smart; real upstream cursor state
            t0 = time.monotonic()
            comments = proc.tool("book_comments", {
                "book_id": first_id, "sort": "smart", "count": 5,
                "cursor": 0, "pages": 2})
            csum = comments.get("page_summary") or {}
            ids = [c.get("comment_id") for c in comments.get("comments", [])]
            summary["book_comments_pages_2"] = {
                "stop_reason": csum.get("stop_reason"),
                "fetched_pages": csum.get("pages_fetched"),
                "received": csum.get("received"),
                "unique": csum.get("unique"),
                "returned_count": len(comments.get("comments", [])),
                "unique_comment_ids": len(set(ids)) == len(ids),
                "resume_present": csum.get("resume") is not None,
                "score_count": comments.get("score_count"),
                "comment_count": comments.get("comment_count"),
                "elapsed_seconds": round(time.monotonic() - t0, 3),
            }
            check("comments_live_two_pages_unique_ids",
                  len(set(ids)) == len(ids) and len(ids) == len(comments.get("comments", [])))
            check("comments_live_stop_reason_and_resume_consistent",
                  csum.get("stop_reason") in
                  ("exhausted", "page_limit", "stalled", "empty_page",
                   "no_new_items", "missing_state")
                  and ((csum.get("stop_reason") == "page_limit" and
                        csum.get("resume") is not None) or
                       (csum.get("stop_reason") == "exhausted" and
                        csum.get("resume") is None) or
                       (csum.get("stop_reason") == "stalled" and
                        csum.get("resume") is None)),
                  str(csum.get("stop_reason")))

            # batch projection: duplicate input, one synthetic unknown id
            t0 = time.monotonic()
            batch = proc.tool("batch_book_detail", {
                "book_ids": [first_id, first_id, "0000000000000000001"],
                "fields": ["title", "score"], "include_comments": False})
            items = batch.get("items") or []
            summary["batch_projection"] = {
                "requested_count": batch.get("requested_count"),
                "unique_count": batch.get("unique_count"),
                "statuses": [i.get("status") for i in items],
                "input_indices": [i.get("input_indices") for i in items],
                "first_item_keys": sorted((items[0].get("book") or {}).keys())
                if items else [],
                "elapsed_seconds": round(time.monotonic() - t0, 3),
            }
            check("batch_duplicate_input_indices_and_unique_2",
                  batch.get("requested_count") == 3
                  and batch.get("unique_count") == 2
                  and len(items) == 2
                  and items[0].get("input_indices") == [0, 1])
            first_book = (items[0].get("book") or {}) if items else {}
            check("batch_projection_only_selected_fields",
                  set(first_book.keys()) <= {"book_id", "title", "score"}
                  and "author" not in first_book
                  and "word_count" not in first_book,
                  str(sorted(first_book.keys())))

            summary["elapsed_seconds_total"] = None
        finally:
            stderr = proc.close()
            summary["stderr_bytes"] = len(stderr)
            summary["stderr_tail_redacted"] = re.sub(
                r"(?i)[A-Za-z]:[\\/][^\s\"'<>]+", "<local-path>",
                stderr[-500:])
        summary["zip_unchanged_sha256"] = sha(ZIP) == zip_before
        check("zip_bytes_unchanged_after_run", summary["zip_unchanged_sha256"])
        # no user shelf/download files created; export only in isolated temp dir
        summary["isolated_exports"] = sorted(
            p.name for p in (temp / "exports").glob("*") if p.is_file())
        summary["bookshelf_exists"] = (temp / "bookshelf").exists()
        summary["downloads_exists"] = (temp / "downloads").exists()
        check("no_user_bookshelf_or_download_writes",
              not any((temp / name).exists() for name in
                      ("bookshelf", "downloads", "jobs")))

    summary["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    summary["checks"] = checks
    summary["all_passed"] = all(c["passed"] for c in checks)
    out = OUT / "formal_zip_live.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(json.dumps({"all_passed": summary["all_passed"],
                      "checks": len(checks), "out": str(out.relative_to(ROOT))},
                     ensure_ascii=False))
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
