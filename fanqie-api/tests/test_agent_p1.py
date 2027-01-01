#!/usr/bin/env python3
"""Deterministic offline MCP contract tests for FQ-AGENT-002 P1.

Run from the project root:
    python -B -X utf8 tests/test_agent_p1.py

The suite exercises the MCP boundary (``_handle_tools_call`` and ``tools/list``)
with synthetic clients, an isolated in-memory export store, and temporary job
directories.  It never contacts Fanqie, never writes project evidence, and
never performs a real novel download.  Internal export/job implementation
checks live in test_agent_exports_unit.py and test_download_jobs_unit.py; this
file concentrates on parameter validation, response contracts, side effects,
and the composition of those modules at the MCP boundary.
"""
from __future__ import annotations

import copy
import csv
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent_exports as AE  # noqa: E402
import download_jobs as DJ  # noqa: E402
import fanqie_api as F  # noqa: E402
import fanqie_mcp as M  # noqa: E402


BOOK_A = "7297316760233970688"
BOOK_B = "7350599113370520638"
BOOK_C = "0001234567890123456"
BOOK_D = "7000000000000000004"
BOOK_E = "7000000000000000005"
BOOK_F = "7000000000000000006"
BOOK_G = "7000000000000000007"
COMMENT_A = "000900719925474099312345"
COMMENT_B = "000900719925474099312346"
COMMENT_C = "000900719925474099312347"
OBSERVED_AT = "2026-12-25T12:34:56+08:00"
CREATED_AT = "2026-12-25T12:00:00+08:00"
STARTED_AT = "2026-12-25T12:00:01+08:00"
FINISHED_AT = "2026-12-25T12:00:02+08:00"

SEARCH_LEGACY_KEYS = {
    "source", "query", "tab_type", "tab_title", "books", "count",
    "has_more", "next_offset", "search_id", "passback", "tabs",
    # 1.3.0 search filters / category-board fields (always present, empty/None when unused)
    "selected_items", "search_source_id", "clicked_content",
    "selector_rows", "selectors",
}
SEARCH_CALL_OPTIONAL = {
    "selected_items": None, "search_source_id": None, "clicked_content": None,
}
PAGE_SUMMARY_KEYS = {
    "pages_requested", "pages_fetched", "received", "duplicates", "unique",
    "stop_reason", "partial", "failed_page", "error", "resume", "source",
    "observed_at",
}
JOB_PUBLIC_KEYS = {
    "job_id", "book_id", "status", "created_at", "started_at",
    "finished_at", "progress", "result", "error",
}
JOB_RESULT_KEYS = {
    "filename", "requested_range", "chapters", "missing", "bytes",
}
PREPARE_EXPORT_SOURCES = {
    "app_rank", "web_rank", "app_category_books", "web_category_books",
    "search", "recommend",
}


def make_book(book_id: str, **values):
    item = {
        "book_id": str(book_id),
        "title": "合成书名-" + str(book_id),
        "author": "合成作者",
        "category": "合成分类",
        "status": "连载中",
        "score": 0,
        "word_count_text": "0",
        "read_count_text": "0",
        "rank": 0,
    }
    item.update(values)
    return item


def make_comment(comment_id: str, **values):
    item = {
        "comment_id": str(comment_id),
        "text": "合成书评-" + str(comment_id),
        "user_name": "合成用户",
        "score": 5,
        "created_at": OBSERVED_AT,
        "digg_count": 0,
        "reply_count": 0,
    }
    item.update(values)
    return item


def search_page(ids, *, offset=0, next_offset=30, search_id="sid-1",
                passback="passback-1", has_more=True, actual_tab_type=3,
                query="合成搜索", books=None):
    if books is None:
        books = [make_book(book_id) for book_id in ids]
    return {
        "source": "app_search",
        "query": query,
        "tab_type": 3,
        "tab_title": "书籍" if actual_tab_type == 3 else "其他 Tab",
        "books": books,
        "has_more": has_more,
        "next_offset": next_offset,
        "search_id": search_id,
        "passback": passback,
        "tabs": [
            {"tab_type": actual_tab_type, "title": "上游实际 Tab",
             "has_more": has_more, "next_offset": next_offset,
             "search_id": search_id},
        ],
        # Consumed only by the fake client's strict-tab check.  It is removed
        # before the normalized page reaches the MCP layer.
        "_actual_tab_type": actual_tab_type,
    }


def comments_page(ids, *, book_id=BOOK_A, sort="smart", count=10,
                  cursor="0", next_cursor="cursor-1", has_more=True,
                  total=100, score_count=10, comments=None,
                  response_book_id=None, response_sort=None):
    if comments is None:
        comments = [make_comment(comment_id) for comment_id in ids]
    smart = sort == "smart"
    page = {
        "source": "app_book_comments",
        "channel": "anonymous_app_post",
        "book_id": book_id,
        "book_name": "合成书名",
        "score": "9.0",
        "sort": sort,
        "sort_value": 1 if smart else 3,
        "count": len(comments),
        "total": total if smart else None,
        "comment_count": total if smart else None,
        "score_count": score_count if smart else None,
        "score_text": "10人点评" if smart else "",
        "stats_available": smart,
        "has_more": has_more,
        "next_cursor": next_cursor if has_more else "",
        "cursor": next_cursor if has_more else "",
        "comments": comments,
        "fetched_at": 0,
    }
    if not smart:
        page["stats_note"] = "latest 排序接口不返回点评人数/书评总数，请用 sort=smart 获取"
    if response_book_id is not None:
        page["_response_book_id"] = response_book_id
    if response_sort is not None:
        page["_response_sort"] = response_sort
    return page


def rank_page(ids, *, books=None, has_more=False, next_offset=None,
              session_id="rank-session"):
    return {
        "rank": {"key": "app_recommend", "group": "male"},
        "category_id": None,
        "books": [make_book(book_id) for book_id in ids] if books is None else books,
        "has_more": has_more,
        "next_offset": next_offset,
        "session_id": session_id,
        "offset": 0,
        "limit": 30,
        "warning": None,
        "categories": [],
    }


def web_rank_page(ids, *, has_more=False, next_offset=None):
    return {
        "books": [make_book(book_id) for book_id in ids],
        "total": 2,
        "rank_name": "合成阅读榜",
        "rank_version": "v1",
        "has_more": has_more,
        "next_offset": next_offset,
        "offset": 0,
        "limit": 20,
    }


def app_category_page(ids, *, has_more=False, next_offset=None):
    return {
        "mode": "legacy",
        "category": {"category_id": 1140, "name": "合成分类"},
        "books": [make_book(book_id) for book_id in ids],
        "has_more": has_more,
        "next_offset": next_offset,
        "session_id": "category-session",
        "offset": 0,
        "limit": 20,
        "query": None,
        "selector": None,
        "order": None,
        "rule": None,
    }


def web_library_page(ids, *, has_more=False):
    return {
        "books": [make_book(book_id) for book_id in ids],
        "has_more": has_more,
        "total_count": 2,
        "page_index": 0,
        "page_count": 18,
    }


def recommend_page(ids, *, has_more=False, next_offset=None):
    return {
        "books": [make_book(book_id) for book_id in ids],
        "has_more": has_more,
        "next_offset": next_offset,
        "session_id": "recommend-session",
        "offset": 0,
        "limit": 10,
    }


class FakeClient:
    """Small deterministic client double used at the MCP trust boundary."""

    def __init__(self):
        self.search_results = []
        self.suggest_results = []
        self.comment_results = []
        self.app_rank_results = []
        self.app_rank_pages_results = []
        self.web_rank_results = []
        self.app_category_results = []
        self.web_library_results = []
        self.recommend_results = []
        self.search_calls = []
        self.suggest_calls = []
        self.comment_calls = []
        self.app_rank_calls = []
        self.app_rank_pages_calls = []
        self.web_rank_calls = []
        self.app_category_calls = []
        self.web_library_calls = []
        self.recommend_calls = []

    def total_calls(self):
        return sum(len(value) for value in (
            self.search_calls, self.suggest_calls, self.comment_calls,
            self.app_rank_calls, self.app_rank_pages_calls,
            self.web_rank_calls, self.app_category_calls,
            self.web_library_calls, self.recommend_calls,
        ))

    @staticmethod
    def _take(queue, calls, kwargs):
        calls.append(copy.deepcopy(kwargs))
        if not queue:
            raise AssertionError("unexpected upstream call: %r" % (kwargs,))
        value = queue.pop(0)
        if isinstance(value, BaseException):
            raise value
        if callable(value):
            value = value(**copy.deepcopy(kwargs))
        return copy.deepcopy(value)

    def search_books(self, query, **kwargs):
        page = self._take(self.search_results, self.search_calls, {
            "query": query, **kwargs,
        })
        actual = page.pop("_actual_tab_type", kwargs.get("tab_type"))
        if kwargs.get("strict_tab"):
            try:
                matches = int(actual) == int(kwargs.get("tab_type"))
            except (TypeError, ValueError):
                matches = False
            if not matches:
                raise F.IdentityMismatchError("搜索响应未命中目标 Tab")
            page["actual_tab_type"] = actual
        return page

    def search_suggest(self, query):
        return self._take(self.suggest_results, self.suggest_calls, {"query": query})

    def book_comments(self, book_id, **kwargs):
        page = self._take(self.comment_results, self.comment_calls, {
            "book_id": book_id, **kwargs,
        })
        response_book_id = page.pop("_response_book_id", None)
        response_sort = page.pop("_response_sort", None)
        if kwargs.get("strict_identity"):
            if response_book_id is not None and str(response_book_id) != str(book_id):
                raise F.IdentityMismatchError("书评响应书号与请求不一致")
            if response_sort is not None:
                requested_sort = kwargs.get("sort")
                requested_value = 1 if requested_sort == "smart" else 3
                try:
                    matches = int(response_sort) == requested_value
                except (TypeError, ValueError):
                    matches = str(response_sort).lower() in {
                        requested_sort, str(requested_value),
                    }
                if not matches:
                    raise F.IdentityMismatchError("书评响应排序与请求不一致")
        return page

    def app_rank_books(self, rank, **kwargs):
        return self._take(self.app_rank_results, self.app_rank_calls, {
            "rank": rank, **kwargs,
        })

    def app_rank_pages(self, rank, **kwargs):
        return self._take(self.app_rank_pages_results, self.app_rank_pages_calls, {
            "rank": rank, **kwargs,
        })

    def web_rank_books(self, category, **kwargs):
        return self._take(self.web_rank_results, self.web_rank_calls, {
            "category": category, **kwargs,
        })

    def category_books(self, category, **kwargs):
        return self._take(self.app_category_results, self.app_category_calls, {
            "category": category, **kwargs,
        })

    def web_library_books(self, category, **kwargs):
        return self._take(self.web_library_results, self.web_library_calls, {
            "category": category, **kwargs,
        })

    def book_recommendations(self, book_id, **kwargs):
        return self._take(self.recommend_results, self.recommend_calls, {
            "book_id": book_id, **kwargs,
        })


class FakeJobManager:
    """MCP-facing job double; persistence/worker semantics are tested separately."""

    def __init__(self):
        self.records = {}
        self.calls = []
        self.submit_error = None

    def submit(self, book_id, start=None, end=None, indent=True,
               output_dir=None, overwrite=False):
        self.calls.append({
            "action": "submit", "book_id": book_id, "start": start, "end": end,
            "indent": indent, "output_dir": output_dir, "overwrite": overwrite,
        })
        if self.submit_error is not None:
            raise self.submit_error
        job_id = "job-fake-000000000000000000000001"
        record = {
            "job_id": job_id,
            "book_id": book_id,
            "status": "queued",
            "created_at": CREATED_AT,
            "started_at": None,
            "finished_at": None,
            "progress": None,
            "result": None,
            "error": None,
        }
        self.records[job_id] = record
        return copy.deepcopy(record)

    def get(self, job_id):
        self.calls.append({"action": "get", "job_id": job_id})
        if job_id not in self.records:
            raise DJ.JobError("unknown_job", "任务不存在")
        return copy.deepcopy(self.records[job_id])

    def list(self, limit=10):
        self.calls.append({"action": "list", "limit": limit})
        records = sorted(
            self.records.values(),
            key=lambda item: (item["created_at"], item["job_id"]),
            reverse=True,
        )
        return copy.deepcopy(records[:limit])

    def cancel(self, job_id):
        self.calls.append({"action": "cancel", "job_id": job_id})
        if job_id not in self.records:
            raise DJ.JobError("unknown_job", "任务不存在")
        record = self.records[job_id]
        if record["status"] not in {"succeeded", "partial", "cancelled", "failed", "interrupted"}:
            record["status"] = "cancelled"
            record["finished_at"] = FINISHED_AT
            record["error"] = {"code": "cancelled", "message": "任务已取消"}
        return copy.deepcopy(record)


class JobClient:
    def __init__(self, handler):
        self.handler = handler

    def download_book(self, book_id, output_dir, start=None, end=None,
                      indent=True, overwrite=False, on_progress=None,
                      should_cancel=None, commit_lock=None):
        return self.handler(
            book_id, Path(output_dir), start=start, end=end, indent=indent,
            overwrite=overwrite, on_progress=on_progress,
            should_cancel=should_cancel, commit_lock=commit_lock,
        )


class JobFactory:
    def __init__(self, handler):
        self.handler = handler
        self.created = 0
        self.lock = threading.Lock()

    def __call__(self):
        with self.lock:
            self.created += 1
        return JobClient(self.handler)


def wait_until(predicate, timeout=5.0, message="condition was not met"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.005)
    raise AssertionError(message)


def wait_status(manager, job_id, expected, timeout=5.0):
    def ready():
        return manager.get(job_id)["status"] == expected

    wait_until(ready, timeout=timeout,
               message="job %s did not reach %s: %r" % (
                   job_id, expected, manager.get(job_id)))


def synthetic_success(book_id, output_dir, chapters=2, missing=None,
                      text="synthetic test data\n"):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / ("合成书__%s.txt" % book_id)
    if path.exists():
        raise FileExistsError("target already exists")
    path.write_text(text, encoding="utf-8")
    return {
        "path": str(path),
        "chapters": chapters,
        "missing": list(missing or []),
        "chars": len(text),
    }


def extract_job(payload):
    if isinstance(payload, dict) and isinstance(payload.get("job"), dict):
        return payload["job"]
    return payload


def extract_jobs(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("jobs", "items", "records"):
            if isinstance(payload.get(key), list):
                return payload[key]
    raise AssertionError("list response has no job array: %r" % (payload,))


class McpContractBase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fanqie_p1_mcp_")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.export_dir = self.tmp / "exports"
        self.clock = [1000.0]
        self.store = AE.ExportStore(
            self.export_dir, clock=lambda: self.clock[0])
        self.client = FakeClient()
        for patcher in (
            mock.patch.object(M, "get_client", return_value=self.client),
            mock.patch.object(M, "get_export_store", return_value=self.store),
            mock.patch.object(M, "_observed_at", return_value=OBSERVED_AT),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def call(self, name, arguments=None):
        result = M._handle_tools_call({
            "name": name, "arguments": {} if arguments is None else arguments,
        })
        text = result["content"][0]["text"]
        payload = None
        if not result.get("isError"):
            payload = json.loads(text)
        return result, payload, text

    def assert_tool_error(self, result, payload, text):
        self.assertTrue(result.get("isError"), text)
        self.assertIsNone(payload)
        return text

    def assert_aware_timestamp(self, value):
        self.assertIsInstance(value, str)
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        self.assertIsNotNone(parsed.tzinfo)
        self.assertIsNotNone(parsed.utcoffset())

    def assert_page_summary(self, summary, *, source, requested, fetched,
                            received, duplicates, unique, stop_reason,
                            partial, failed_page=None, error=None):
        self.assertTrue(PAGE_SUMMARY_KEYS.issubset(summary), summary)
        self.assertEqual(summary["pages_requested"], requested)
        self.assertEqual(summary["pages_fetched"], fetched)
        self.assertEqual(summary["received"], received)
        self.assertEqual(summary["duplicates"], duplicates)
        self.assertEqual(summary["unique"], unique)
        self.assertEqual(received, duplicates + unique)
        self.assertEqual(summary["stop_reason"], stop_reason)
        self.assertIs(summary["partial"], partial)
        self.assertEqual(summary["failed_page"], failed_page)
        self.assertEqual(summary["error"], error)
        self.assertEqual(summary["source"], source)
        self.assertEqual(summary["observed_at"], OBSERVED_AT)
        self.assert_aware_timestamp(summary["observed_at"])

    def use_fake_job_manager(self, manager):
        patcher = mock.patch.object(
            M, "get_job_manager", return_value=manager, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        return manager

    def use_real_job_manager(self, root, factory, closing_timeout=2.0):
        manager = DJ.JobManager(
            root, factory, closing_timeout=closing_timeout)
        self.addCleanup(manager.close)
        return manager


class SchemaAndLegacyContractTests(McpContractBase):
    def test_tool_specs_expose_exact_final_set_and_new_schemas(self):
        response = M._handle_request({"method": "tools/list", "params": {}})
        tools = response["tools"]
        names = [tool["name"] for tool in tools]
        self.assertEqual(len(names), 20)
        self.assertEqual(set(names), {
            "catalog", "app_rank", "web_rank", "categories",
            "app_category_books", "web_category_books", "recommend",
            "search", "book_detail", "batch_book_detail", "book_comments",
            "local_bookshelf", "download_book", "export_books", "download_job",
            "complete_rank", "author_works", "book_topics",
            "community_square", "book_circle",
        })
        self.assertEqual(names[:10], [
            "catalog", "app_rank", "web_rank", "categories",
            "app_category_books", "web_category_books", "recommend",
            "search", "book_detail", "batch_book_detail",
        ])
        by_name = {tool["name"]: tool for tool in tools}
        for name in PREPARE_EXPORT_SOURCES:
            prop = by_name[name]["inputSchema"]["properties"].get("prepare_export")
            self.assertIsNotNone(prop, name)
            self.assertEqual(prop["type"], "boolean")
            self.assertIs(prop["default"], False)
        for name in ("search", "book_comments"):
            prop = by_name[name]["inputSchema"]["properties"].get("pages")
            self.assertIsNotNone(prop, name)
            self.assertEqual(prop["type"], "integer")
            self.assertEqual(prop["minimum"], 1)
            self.assertEqual(prop["maximum"], 10)
            self.assertEqual(prop["default"], 1)
        self.assertNotIn(
            "prepare_export", by_name["book_comments"]["inputSchema"]["properties"])
        detail_fields = by_name["book_detail"]["inputSchema"]["properties"]["fields"]
        self.assertEqual(detail_fields["type"], "array")
        self.assertIs(detail_fields["minItems"], 1)
        self.assertIs(detail_fields["uniqueItems"], True)
        batch_schema = by_name["batch_book_detail"]["inputSchema"]
        self.assertEqual(batch_schema["required"], ["book_ids"])
        self.assertEqual(batch_schema["properties"]["book_ids"]["minItems"], 1)
        self.assertEqual(batch_schema["properties"]["book_ids"]["maxItems"], 20)
        self.assertEqual(batch_schema["properties"]["book_ids"]["items"]["type"], "string")
        self.assertIs(batch_schema["additionalProperties"], False)
        self.assertIs(batch_schema["properties"]["prepare_export"]["default"], False)

        export_schema = by_name["export_books"]["inputSchema"]
        self.assertEqual(set(export_schema["required"]),
                         {"snapshot_id", "format", "filename"})
        self.assertEqual(export_schema["properties"]["format"]["enum"],
                         ["json", "csv"])
        for name in ("overwrite", "allow_partial"):
            self.assertEqual(export_schema["properties"][name]["type"], "boolean")
            self.assertIs(export_schema["properties"][name]["default"], False)
        self.assertIs(export_schema["additionalProperties"], False)

        job_schema = by_name["download_job"]["inputSchema"]
        self.assertEqual(job_schema["properties"]["action"]["enum"],
                         ["submit", "get", "list", "cancel"])
        self.assertEqual(job_schema["required"], ["action"])
        self.assertIs(job_schema["additionalProperties"], False)
        self.assertEqual(job_schema["properties"]["book_id"]["type"], "string")
        self.assertEqual(job_schema["properties"]["job_id"]["type"], "string")
        self.assertEqual(job_schema["properties"]["output_dir"]["type"], "string")
        self.assertIs(job_schema["properties"]["indent"]["default"], True)
        self.assertIs(job_schema["properties"]["overwrite"]["default"], False)
        self.assertEqual(job_schema["properties"]["limit"]["default"], 10)
        self.assertEqual(job_schema["properties"]["limit"]["minimum"], 1)
        self.assertEqual(job_schema["properties"]["limit"]["maximum"], 50)
        for name in ("export_books", "download_job"):
            self.assertIs(by_name[name]["annotations"]["readOnlyHint"], False)
            self.assertIs(by_name[name]["annotations"]["destructiveHint"], True)

    def test_legacy_search_default_and_pages_one_keep_exact_keys_and_call_shape(self):
        expected = search_page([BOOK_A], has_more=True)
        for arguments in (
            {"query": "合成搜索"},
            {"query": "合成搜索", "pages": 1},
        ):
            with self.subTest(arguments=arguments):
                self.client.search_results = [copy.deepcopy(expected)]
                before = self.client.total_calls()
                result, payload, text = self.call("search", arguments)
                self.assertFalse(result.get("isError"), text)
                self.assertEqual(set(payload), SEARCH_LEGACY_KEYS)
                self.assertNotIn("page_summary", payload)
                self.assertNotIn("actual_tab_type", payload)
                self.assertNotIn("export_snapshot", payload)
                self.assertEqual(self.client.total_calls() - before, 1)
                self.assertEqual(self.client.search_calls[-1], {
                    "query": "合成搜索", "tab_type": 3, "offset": 0,
                    "search_id": None, "passback": None,
                    **SEARCH_CALL_OPTIONAL,
                })

    def test_legacy_suggest_default_keeps_exact_keys(self):
        self.client.suggest_results = [{
            "source": "app_search_suggest", "query": "合成搜索",
            "suggestions": [{"name": "合成词", "keyword": "合成词"}],
        }]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "mode": "suggest",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(set(payload), {
            "source", "query", "suggestions", "category_suggestions",
            "count", "hint",
        })
        self.assertEqual(payload["count"], 1)
        self.assertEqual(self.client.suggest_calls, [{"query": "合成搜索"}])

    def test_legacy_comments_default_pages_one_and_raw_keep_exact_result(self):
        base = comments_page([COMMENT_A], has_more=True)
        for arguments in (
            {"book_id": BOOK_A},
            {"book_id": BOOK_A, "pages": 1},
            {"book_id": BOOK_A, "pages": 1, "include_raw": True},
        ):
            with self.subTest(arguments=arguments):
                page = copy.deepcopy(base)
                if arguments.get("include_raw"):
                    page["raw"] = {"synthetic": "raw-marker"}
                self.client.comment_results = [page]
                before = self.client.total_calls()
                result, payload, text = self.call("book_comments", arguments)
                self.assertFalse(result.get("isError"), text)
                self.assertEqual(payload, page)
                self.assertNotIn("page_summary", payload)
                self.assertEqual(self.client.total_calls() - before, 1)
                self.assertEqual(self.client.comment_calls[-1], {
                    "book_id": BOOK_A, "count": 10,
                    "cursor": "0" if "cursor" not in arguments else arguments["cursor"],
                    "sort": "smart",
                    "include_raw": bool(arguments.get("include_raw")),
                })

    def test_legacy_other_single_page_queries_do_not_gain_export_keys(self):
        cases = [
            ("app_rank", {"rank": "app_recommend"}, "app_rank_results",
             rank_page([BOOK_A])),
            ("web_rank", {"category": 1140}, "web_rank_results",
             web_rank_page([BOOK_A])),
            ("app_category_books", {"category": 1140}, "app_category_results",
             app_category_page([BOOK_A])),
            ("web_category_books", {"category": 1140}, "web_library_results",
             web_library_page([BOOK_A])),
            ("recommend", {"source": "book", "book_id": BOOK_A},
             "recommend_results", recommend_page([BOOK_A])),
        ]
        for name, arguments, queue_name, page in cases:
            for prepare in (None, False):
                with self.subTest(tool=name, prepare=prepare):
                    setattr(self.client, queue_name, [copy.deepcopy(page)])
                    call_args = dict(arguments)
                    if prepare is not None:
                        call_args["prepare_export"] = prepare
                    result, payload, text = self.call(name, call_args)
                    self.assertFalse(result.get("isError"), text)
                    self.assertNotIn("export_snapshot", payload)
                    self.assertNotIn("export_snapshot_error", payload)
                    self.assertNotIn("page_summary", payload)
                    self.assertNotIn("resume", payload)
        self.assertFalse(self.export_dir.exists())

    def test_invalid_pages_are_rejected_before_upstream_and_server_recovers(self):
        invalid_values = [True, 1.5, "2", 0, 11]
        for tool, required in (
            ("search", {"query": "合成搜索"}),
            ("book_comments", {"book_id": BOOK_A}),
        ):
            for value in invalid_values:
                with self.subTest(tool=tool, pages=value):
                    before = self.client.total_calls()
                    result, payload, text = self.call(
                        tool, {**required, "pages": value})
                    self.assert_tool_error(result, payload, text)
                    self.assertIn("pages", text)
                    self.assertEqual(self.client.total_calls(), before)
        result, payload, text = self.call("catalog")
        self.assertFalse(result.get("isError"), text)
        self.assertIn("counts", payload)

    def test_suggest_omitted_and_explicit_pages_one_are_equivalent(self):
        """Explicit ``pages=1`` is the same single-page contract as omission.

        1.2.0 的旧用例把 ``suggest + pages=1`` 列入“应拒绝”列表，这是错误
        预期：FQ-AGENT-002 第 2.1 节明确“未传 pages 或传 1 仍走单页合同”，
        且 search.pages 的 Schema 范围为 1..10。联想只限制多页与导出；显式
        单页（以及显式 prepare_export=false）必须与省略形态返回同结构、同
        类型、同上游请求次数，且不产生任何快照或文件。
        """
        suggest = {
            "source": "app_search_suggest", "query": "合成搜索",
            "suggestions": [{"name": "合成词", "keyword": "合成词"}],
        }
        accepted = [
            {"query": "合成搜索", "mode": "suggest"},
            {"query": "合成搜索", "mode": "suggest", "pages": 1},
            {"query": "合成搜索", "mode": "suggest", "prepare_export": False},
            {"query": "合成搜索", "mode": "suggest", "pages": 1,
             "prepare_export": False},
        ]
        baseline = None
        for arguments in accepted:
            with self.subTest(arguments=arguments):
                self.client.suggest_results = [copy.deepcopy(suggest)]
                self.client.suggest_calls = []
                before = self.client.total_calls()
                result, payload, text = self.call("search", arguments)
                self.assertFalse(result.get("isError"), text)
                self.assertEqual(self.client.total_calls() - before, 1)
                self.assertEqual(self.client.suggest_calls,
                                 [{"query": "合成搜索"}])
                self.assertEqual(set(payload), {
                    "source", "query", "suggestions",
                    "category_suggestions", "count", "hint",
                })
                self.assertIsInstance(payload["source"], str)
                self.assertIsInstance(payload["query"], str)
                self.assertIsInstance(payload["suggestions"], list)
                self.assertIsInstance(payload["count"], int)
                if baseline is None:
                    baseline = payload
                else:
                    self.assertEqual(payload, baseline)
                self.assertNotIn("export_snapshot", payload)
                self.assertFalse(self.export_dir.exists())

    def test_suggest_and_book_comments_reject_unsupported_export_controls(self):
        """Unsupported controls must be rejected before any upstream call.

        原 1.2.0 用例把合法的 ``suggest + pages=1`` 也列为应拒绝项（见
        test_suggest_omitted_and_explicit_pages_one_are_equivalent 的说明）。
        此处只保留真正不支持的组合：联想多页、联想导出，以及 book_comments
        不存在的 prepare_export 参数（true 与显式 false 都是未知键）。
        """
        cases = [
            ("search", {"query": "合成搜索", "mode": "suggest", "pages": 2}),
            ("search", {"query": "合成搜索", "mode": "suggest", "pages": 3}),
            ("search", {"query": "合成搜索", "mode": "suggest", "pages": 10}),
            ("search", {"query": "合成搜索", "mode": "suggest",
                        "prepare_export": True}),
            ("book_comments", {"book_id": BOOK_A, "prepare_export": True}),
            ("book_comments", {"book_id": BOOK_A, "prepare_export": False}),
        ]
        for name, arguments in cases:
            with self.subTest(name=name, arguments=arguments):
                before = self.client.total_calls()
                result, payload, text = self.call(name, arguments)
                self.assert_tool_error(result, payload, text)
                self.assertEqual(self.client.total_calls(), before)

    def test_nonzero_search_offset_requires_complete_resume_tuple_before_request(self):
        cases = [
            {"offset": 30},
            {"offset": 30, "search_id": "sid-in"},
            {"offset": 30, "passback": "passback-in"},
            {"offset": 30, "search_id": "", "passback": "passback-in"},
            {"offset": 30, "search_id": "sid-in", "passback": ""},
        ]
        for extra in cases:
            with self.subTest(extra=extra):
                before = self.client.total_calls()
                result, payload, text = self.call(
                    "search", {"query": "合成搜索", "pages": 2, **extra})
                self.assert_tool_error(result, payload, text)
                self.assertTrue("search_id" in text or "passback" in text, text)
                self.assertEqual(self.client.total_calls(), before)


class SearchPaginationContractTests(McpContractBase):
    def test_target_tab_hit_dedupes_and_forwards_changing_tokens(self):
        self.client.search_results = [
            search_page([BOOK_A, BOOK_B], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_B, BOOK_C], offset=30, next_offset=60,
                        search_id="sid-2", passback="passback-2"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2, "detail": "full",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["book_id"] for item in payload["books"]],
                         [BOOK_A, BOOK_B, BOOK_C])
        self.assertEqual(payload["count"], 3)
        self.assertEqual(payload["actual_tab_type"], 3)
        self.assertEqual(payload["next_offset"], 60)
        self.assertEqual(payload["search_id"], "sid-2")
        self.assertEqual(payload["passback"], "passback-2")
        self.assertIs(payload["has_more"], True)
        self.assertEqual(self.client.search_calls, [
            {"query": "合成搜索", "tab_type": 3, "offset": 0,
             "search_id": None, "passback": None, "strict_tab": True,
             **SEARCH_CALL_OPTIONAL},
            {"query": "合成搜索", "tab_type": 3, "offset": 30,
             "search_id": "sid-1", "passback": "passback-1", "strict_tab": True,
             **SEARCH_CALL_OPTIONAL},
        ])
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=2, fetched=2,
            received=4, duplicates=1, unique=3, stop_reason="page_limit",
            partial=False)
        self.assertEqual(summary["resume"], {
            "query": "合成搜索", "mode": "books", "tab_type": 3,
            "detail": "full", "offset": 60,
            "search_id": "sid-2", "passback": "passback-2",
        })

    def test_ten_page_limit_fetches_exactly_ten_pages_with_resume(self):
        self.client.search_results = []
        for index in range(10):
            ids = [
                "7000000000000000%03d" % index,
                "7000000000000000%03d" % (index + 1),
            ]
            self.client.search_results.append(search_page(
                ids,
                offset=index * 10,
                next_offset=(index + 1) * 10,
                search_id="sid-%d" % (index + 1),
                passback="passback-%d" % (index + 1),
                has_more=True,
            ))
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 10,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(len(self.client.search_calls), 10)
        self.assertEqual(
            [call["offset"] for call in self.client.search_calls],
            list(range(0, 100, 10)),
        )
        self.assertEqual(payload["count"], 11)
        self.assertEqual(payload["next_offset"], 100)
        self.assertEqual(payload["search_id"], "sid-10")
        self.assertEqual(payload["passback"], "passback-10")
        self.assertIs(payload["has_more"], True)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=10, fetched=10,
            received=20, duplicates=9, unique=11, stop_reason="page_limit",
            partial=False)
        self.assertEqual(summary["resume"], {
            "query": "合成搜索", "mode": "books", "tab_type": 3,
            "detail": "brief", "offset": 100,
            "search_id": "sid-10", "passback": "passback-10",
        })

    def test_nonzero_offset_starts_at_supplied_resume_state(self):
        self.client.search_results = [
            search_page([BOOK_C], offset=30, next_offset=40,
                        search_id="sid-out", passback="passback-out",
                        has_more=False),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2, "offset": 30,
            "search_id": "sid-in", "passback": "passback-in",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(self.client.search_calls, [{
            "query": "合成搜索", "tab_type": 3, "offset": 30,
            "search_id": "sid-in", "passback": "passback-in",
            "strict_tab": True, **SEARCH_CALL_OPTIONAL,
        }])
        self.assertEqual(payload["page_summary"]["stop_reason"], "exhausted")
        self.assertIsNone(payload["page_summary"]["resume"])

    def test_missing_or_wrong_target_tab_is_first_page_tool_error(self):
        for actual in (None, 1, 19):
            with self.subTest(actual_tab_type=actual):
                self.client.search_results = [
                    search_page([BOOK_A], actual_tab_type=actual),
                ]
                before = self.client.total_calls()
                result, payload, text = self.call("search", {
                    "query": "合成搜索", "pages": 2, "tab_type": "书籍",
                })
                self.assert_tool_error(result, payload, text)
                self.assertIn("Tab", text)
                self.assertEqual(self.client.total_calls() - before, 1)

    def test_later_wrong_tab_preserves_prior_page_and_failed_request_state(self):
        self.client.search_results = [
            search_page([BOOK_A, BOOK_B], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_C], offset=30, next_offset=60,
                        search_id="sid-2", passback="passback-2",
                        actual_tab_type=1),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["book_id"] for item in payload["books"]],
                         [BOOK_A, BOOK_B])
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=3, fetched=1,
            received=2, duplicates=0, unique=2,
            stop_reason="identity_mismatch", partial=True, failed_page=2,
            error={"code": "identity_mismatch",
                   "message": summary["error"]["message"]})
        self.assertIn("目标 Tab", summary["error"]["message"])
        self.assertEqual(summary["resume"], {
            "query": "合成搜索", "mode": "books", "tab_type": 3,
            "detail": "brief", "offset": 30,
            "search_id": "sid-1", "passback": "passback-1",
        })
        self.assertEqual(payload["next_offset"], 30)
        self.assertEqual(payload["search_id"], "sid-1")
        self.assertEqual(payload["passback"], "passback-1")

    def test_exhausted_merges_dedupes_and_never_requests_extra_page(self):
        self.client.search_results = [
            search_page([BOOK_A, BOOK_B], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_B, BOOK_C], offset=30, next_offset=None,
                        search_id="sid-2", passback="passback-2",
                        has_more=False),
            search_page([BOOK_D], offset=60, next_offset=90,
                        search_id="sid-3", passback="passback-3"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["book_id"] for item in payload["books"]],
                         [BOOK_A, BOOK_B, BOOK_C])
        self.assertEqual(len(self.client.search_calls), 2)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=3, fetched=2,
            received=4, duplicates=1, unique=3, stop_reason="exhausted",
            partial=False)
        self.assertIsNone(summary["resume"])
        self.assertIs(payload["has_more"], False)
        self.assertEqual(payload["next_offset"], None)
        self.assertEqual(payload["search_id"], "sid-2")
        self.assertEqual(payload["passback"], "passback-2")

    def test_empty_page_is_partial_and_has_no_resume(self):
        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([], offset=30, next_offset=60,
                        search_id="sid-2", passback="passback-2"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["book_id"] for item in payload["books"]], [BOOK_A])
        self.assertEqual(len(self.client.search_calls), 2)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=3, fetched=2,
            received=1, duplicates=0, unique=1, stop_reason="empty_page",
            partial=True)
        self.assertIsNone(summary["resume"])

    def test_no_new_items_is_partial_and_has_no_resume(self):
        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_A], offset=30, next_offset=60,
                        search_id="sid-2", passback="passback-2"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=3, fetched=2,
            received=2, duplicates=1, unique=1, stop_reason="no_new_items",
            partial=True)
        self.assertIsNone(summary["resume"])
        self.assertEqual(len(self.client.search_calls), 2)

    def test_missing_search_state_is_partial_and_has_no_resume(self):
        cases = [
            {"next_offset": None},
            {"search_id": ""},
            {"passback": None},
            {"passback": ""},
        ]
        for missing in cases:
            with self.subTest(missing=missing):
                self.client.search_calls = []
                kwargs = {
                    "offset": 0, "next_offset": 30,
                    "search_id": "sid-1", "passback": "passback-1",
                }
                kwargs.update(missing)
                self.client.search_results = [search_page([BOOK_A], **kwargs)]
                result, payload, text = self.call("search", {
                    "query": "合成搜索", "pages": 2,
                })
                self.assertFalse(result.get("isError"), text)
                summary = payload["page_summary"]
                self.assert_page_summary(
                    summary, source="app_search", requested=2, fetched=1,
                    received=1, duplicates=0, unique=1,
                    stop_reason="missing_state", partial=True)
                self.assertIsNone(summary["resume"])
                self.assertEqual(len(self.client.search_calls), 1)

    def test_stalled_offset_and_state_cycle_are_partial_without_resume(self):
        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=0,
                        search_id="sid-1", passback="passback-1"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_page_summary(
            payload["page_summary"], source="app_search", requested=2,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="stalled", partial=True)
        self.assertIsNone(payload["page_summary"]["resume"])
        self.assertEqual(len(self.client.search_calls), 1)

        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_B], offset=30, next_offset=0,
                        search_id="sid-0", passback="passback-0"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_page_summary(
            payload["page_summary"], source="app_search", requested=3,
            fetched=2, received=2, duplicates=0, unique=2,
            stop_reason="stalled", partial=True)
        self.assertIsNone(payload["page_summary"]["resume"])
        self.assertEqual(len(self.client.search_calls), 3)

    def test_later_failures_keep_successful_pages_and_failed_request_resume(self):
        cases = [
            (TimeoutError("synthetic timeout at " + str(Path("private") / "secret")),
             "timeout"),
            (F.FanqieError("debug_info=SECRET_TOKEN device_id=SECRET_DEVICE"),
             "upstream_error"),
            (F.IdentityMismatchError("synthetic identity failure"),
             "identity_mismatch"),
        ]
        for failure, code in cases:
            with self.subTest(code=code):
                self.client.search_calls = []
                self.client.search_results = [
                    search_page([BOOK_A, BOOK_B], offset=0, next_offset=30,
                                search_id="sid-1", passback="passback-1"),
                    failure,
                ]
                result, payload, text = self.call("search", {
                    "query": "合成搜索", "pages": 3,
                })
                self.assertFalse(result.get("isError"), text)
                self.assertEqual([item["book_id"] for item in payload["books"]],
                                 [BOOK_A, BOOK_B])
                summary = payload["page_summary"]
                self.assert_page_summary(
                    summary, source="app_search", requested=3, fetched=1,
                    received=2, duplicates=0, unique=2, stop_reason=code,
                    partial=True, failed_page=2,
                    error={"code": code,
                           "message": summary["error"]["message"]})
                self.assertNotIn("private", text)
                self.assertNotIn("secret", text)
                self.assertNotIn("SECRET_TOKEN", text)
                self.assertNotIn("SECRET_DEVICE", text)
                self.assertEqual(summary["resume"], {
                    "query": "合成搜索", "mode": "books", "tab_type": 3,
                    "detail": "brief", "offset": 30,
                    "search_id": "sid-1", "passback": "passback-1",
                })
                self.assertEqual(len(self.client.search_calls), 2)

    def test_first_search_failure_is_tool_error(self):
        self.client.search_results = [
            F.FanqieError("debug_info=SECRET_TOKEN device_id=SECRET_DEVICE")]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2,
        })
        self.assert_tool_error(result, payload, text)
        self.assertNotIn("SECRET_TOKEN", text)
        self.assertNotIn("SECRET_DEVICE", text)
        self.assertEqual(len(self.client.search_calls), 1)

    def test_opaque_search_tokens_are_forwarded_without_trimming(self):
        self.client.search_results = [
            search_page([BOOK_A], offset=7, next_offset=None, has_more=False,
                        search_id="  sid with spaces  ", passback="  pass token  "),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "offset": 7,
            "search_id": "  sid with spaces  ", "passback": "  pass token  ",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(self.client.search_calls[-1]["search_id"], "  sid with spaces  ")
        self.assertEqual(self.client.search_calls[-1]["passback"], "  pass token  ")

    def test_total_deadline_stops_before_unaffordable_next_page(self):
        self.client.search_results = [
            search_page([BOOK_A, BOOK_B], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
        ]
        with mock.patch.object(M.time, "monotonic", side_effect=[0.0, 0.0, 539.0]):
            result, payload, text = self.call("search", {
                "query": "合成搜索", "pages": 3,
            })
        self.assertFalse(result.get("isError"), text)
        summary = payload["page_summary"]
        self.assertEqual(summary["stop_reason"], "upstream_error")
        self.assertEqual(summary["error"]["code"], "budget_exhausted")
        self.assertEqual(summary["failed_page"], 2)
        self.assertEqual(summary["resume"]["offset"], 30)
        self.assertEqual(len(self.client.search_calls), 1)

    def test_resume_continues_from_failed_page_without_replaying_first(self):
        self.client.search_results = [
            search_page([BOOK_A, BOOK_B], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            TimeoutError("synthetic timeout"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        resume = payload["page_summary"]["resume"]

        self.client.search_results = [
            search_page([BOOK_B, BOOK_C], offset=30, next_offset=None,
                        search_id="sid-2", passback="passback-2",
                        has_more=False),
        ]
        result, resumed, text = self.call("search", {"pages": 2, **resume})
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(self.client.search_calls[-1], {
            "query": "合成搜索", "tab_type": 3, "offset": 30,
            "search_id": "sid-1", "passback": "passback-1",
            "strict_tab": True, **SEARCH_CALL_OPTIONAL,
        })
        self.assertEqual([item["book_id"] for item in resumed["books"]],
                         [BOOK_B, BOOK_C])
        self.assertEqual(resumed["page_summary"]["stop_reason"], "exhausted")


class CommentsPaginationContractTests(McpContractBase):
    def test_latest_two_pages_keep_null_stats_and_dedupe_ids(self):
        self.client.comment_results = [
            comments_page([COMMENT_A, COMMENT_B], sort="latest", count=10,
                          cursor="0", next_cursor="cursor-1"),
            comments_page([COMMENT_B, COMMENT_C], sort="latest", count=10,
                          cursor="cursor-1", next_cursor="", has_more=False),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "sort": "latest", "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["comment_id"] for item in payload["comments"]],
                         [COMMENT_A, COMMENT_B, COMMENT_C])
        self.assertEqual(payload["count"], 3)
        for key in ("total", "comment_count", "score_count"):
            self.assertIsNone(payload[key])
        self.assertIs(payload["stats_available"], False)
        self.assertIn("stats_note", payload)
        self.assertEqual(self.client.comment_calls, [
            {"book_id": BOOK_A, "count": 10, "cursor": "0", "sort": "latest",
             "include_raw": False, "strict_identity": True},
            {"book_id": BOOK_A, "count": 10, "cursor": "cursor-1",
             "sort": "latest", "include_raw": False, "strict_identity": True},
        ])
        self.assert_page_summary(
            payload["page_summary"], source="app_book_comments", requested=2,
            fetched=2, received=4, duplicates=1, unique=3,
            stop_reason="exhausted", partial=False)
        self.assertIsNone(payload["page_summary"]["resume"])

    def test_ten_page_limit_fetches_exactly_ten_pages_with_resume(self):
        self.client.comment_results = []
        for index in range(10):
            ids = ["comment-%03d" % index, "comment-%03d" % (index + 1)]
            self.client.comment_results.append(comments_page(
                ids,
                count=2,
                cursor="0" if index == 0 else "cursor-%d" % index,
                next_cursor="cursor-%d" % (index + 1),
                has_more=True,
            ))
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 10, "count": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(len(self.client.comment_calls), 10)
        self.assertEqual(
            [call["cursor"] for call in self.client.comment_calls],
            ["0"] + ["cursor-%d" % index for index in range(1, 10)],
        )
        self.assertEqual(payload["count"], 11)
        self.assertEqual(payload["next_cursor"], "cursor-10")
        self.assertIs(payload["has_more"], True)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=10, fetched=10,
            received=20, duplicates=9, unique=11, stop_reason="page_limit",
            partial=False)
        self.assertEqual(summary["resume"], {
            "book_id": BOOK_A, "sort": "smart", "count": 2,
            "cursor": "cursor-10",
        })

    def test_smart_stats_use_first_successful_page_snapshot(self):
        self.client.comment_results = [
            comments_page([COMMENT_A], total=100, score_count=10,
                          next_cursor="cursor-1"),
            comments_page([COMMENT_B], total=999, score_count=99,
                          cursor="cursor-1", next_cursor="cursor-2"),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "sort": "smart", "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload["total"], 100)
        self.assertEqual(payload["comment_count"], 100)
        self.assertEqual(payload["score_count"], 10)
        self.assertEqual(payload["next_cursor"], "cursor-2")
        self.assertEqual(payload["page_summary"]["resume"], {
            "book_id": BOOK_A, "sort": "smart", "count": 10,
            "cursor": "cursor-2",
        })
        self.assertEqual(payload["page_summary"]["stop_reason"], "page_limit")
        self.assertIs(payload["page_summary"]["partial"], False)

    def test_opaque_cursor_is_forwarded_without_numeric_conversion(self):
        incoming = "000900719925474099312345"
        outgoing = "000900719925474099312345000001"
        self.client.comment_results = [
            comments_page([COMMENT_A], cursor=incoming,
                          next_cursor=outgoing, has_more=False),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 2, "cursor": incoming,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(self.client.comment_calls[0]["cursor"], incoming)
        self.assertIsInstance(self.client.comment_calls[0]["cursor"], str)
        self.assertEqual(payload["next_cursor"], "")

    def test_empty_page_is_partial_and_has_no_resume(self):
        self.client.comment_results = [
            comments_page([COMMENT_A], next_cursor="cursor-1"),
            comments_page([], cursor="cursor-1", next_cursor="cursor-2"),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_page_summary(
            payload["page_summary"], source="app_book_comments", requested=3,
            fetched=2, received=1, duplicates=0, unique=1,
            stop_reason="empty_page", partial=True)
        self.assertIsNone(payload["page_summary"]["resume"])
        self.assertEqual(len(self.client.comment_calls), 2)

    def test_no_new_items_is_partial_and_has_no_resume(self):
        self.client.comment_results = [
            comments_page([COMMENT_A], next_cursor="cursor-1"),
            comments_page([COMMENT_A], cursor="cursor-1",
                          next_cursor="cursor-2"),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_page_summary(
            payload["page_summary"], source="app_book_comments", requested=3,
            fetched=2, received=2, duplicates=1, unique=1,
            stop_reason="no_new_items", partial=True)
        self.assertIsNone(payload["page_summary"]["resume"])

    def test_missing_cursor_is_partial_and_has_no_resume(self):
        for missing in (None, ""):
            with self.subTest(next_cursor=missing):
                self.client.comment_calls = []
                self.client.comment_results = [
                    comments_page([COMMENT_A], next_cursor=missing),
                ]
                result, payload, text = self.call("book_comments", {
                    "book_id": BOOK_A, "pages": 2,
                })
                self.assertFalse(result.get("isError"), text)
                self.assert_page_summary(
                    payload["page_summary"], source="app_book_comments",
                    requested=2, fetched=1, received=1, duplicates=0,
                    unique=1, stop_reason="missing_state", partial=True)
                self.assertIsNone(payload["page_summary"]["resume"])
                self.assertEqual(len(self.client.comment_calls), 1)

    def test_stalled_cursor_and_cycle_are_partial_without_resume(self):
        self.client.comment_results = [
            comments_page([COMMENT_A], cursor="0", next_cursor="0"),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_page_summary(
            payload["page_summary"], source="app_book_comments", requested=2,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="stalled", partial=True)
        self.assertIsNone(payload["page_summary"]["resume"])

        self.client.comment_results = [
            comments_page([COMMENT_A], cursor="0", next_cursor="cursor-1"),
            comments_page([COMMENT_B], cursor="cursor-1", next_cursor="0"),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_page_summary(
            payload["page_summary"], source="app_book_comments", requested=3,
            fetched=2, received=2, duplicates=0, unique=2,
            stop_reason="stalled", partial=True)
        self.assertIsNone(payload["page_summary"]["resume"])
        self.assertEqual(len(self.client.comment_calls), 3)

    def test_later_comment_failures_keep_prior_page_and_failed_cursor(self):
        cases = [
            (TimeoutError("synthetic timeout"), "timeout"),
            (F.FanqieError("debug_info=SECRET_TOKEN device_id=SECRET_DEVICE"),
             "upstream_error"),
            (F.IdentityMismatchError("synthetic identity failure"),
             "identity_mismatch"),
        ]
        for failure, code in cases:
            with self.subTest(code=code):
                self.client.comment_calls = []
                self.client.comment_results = [
                    comments_page([COMMENT_A, COMMENT_B],
                                  next_cursor="cursor-1"),
                    failure,
                ]
                result, payload, text = self.call("book_comments", {
                    "book_id": BOOK_A, "pages": 3,
                })
                self.assertFalse(result.get("isError"), text)
                self.assertEqual(
                    [item["comment_id"] for item in payload["comments"]],
                    [COMMENT_A, COMMENT_B])
                summary = payload["page_summary"]
                self.assert_page_summary(
                    summary, source="app_book_comments", requested=3,
                    fetched=1, received=2, duplicates=0, unique=2,
                    stop_reason=code, partial=True, failed_page=2,
                    error={"code": code,
                           "message": summary["error"]["message"]})
                self.assertEqual(summary["resume"], {
                    "book_id": BOOK_A, "sort": "smart", "count": 10,
                    "cursor": "cursor-1",
                })
                self.assertNotIn("SECRET_TOKEN", text)
                self.assertNotIn("SECRET_DEVICE", text)
                self.assertEqual(payload["next_cursor"], "cursor-1")
                self.assertEqual(len(self.client.comment_calls), 2)

    def test_opaque_cursor_is_forwarded_without_trimming(self):
        self.client.comment_results = [
            comments_page([COMMENT_A], cursor="  opaque cursor  ",
                          next_cursor="  next cursor  "),
            comments_page([COMMENT_B], cursor="  next cursor  ",
                          next_cursor="", has_more=False),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 2, "cursor": "  opaque cursor  ",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(self.client.comment_calls[0]["cursor"], "  opaque cursor  ")
        self.assertEqual(self.client.comment_calls[1]["cursor"], "  next cursor  ")

    def test_real_client_preserves_opaque_cursor_in_request_body(self):
        client = F.FanqieClient()
        with mock.patch.object(client, "_app_post_json", return_value={"data": {"data_list": []}}) as post, \
                mock.patch.object(F, "normalize_comment", return_value=None):
            client.book_comments(BOOK_A, cursor="  opaque cursor  ")
        self.assertEqual(post.call_args.args[1]["cursor"], "  opaque cursor  ")

    def test_total_deadline_stops_before_unaffordable_next_page(self):
        self.client.comment_results = [
            comments_page([COMMENT_A, COMMENT_B], next_cursor="cursor-1"),
        ]
        with mock.patch.object(M.time, "monotonic", side_effect=[0.0, 0.0, 539.0]):
            result, payload, text = self.call("book_comments", {
                "book_id": BOOK_A, "pages": 3,
            })
        self.assertFalse(result.get("isError"), text)
        summary = payload["page_summary"]
        self.assertEqual(summary["stop_reason"], "upstream_error")
        self.assertEqual(summary["error"]["code"], "budget_exhausted")
        self.assertEqual(summary["failed_page"], 2)
        self.assertEqual(summary["resume"]["cursor"], "cursor-1")
        self.assertEqual(len(self.client.comment_calls), 1)

    def test_first_comment_identity_mismatch_is_tool_error(self):
        cases = [
            comments_page([COMMENT_A], response_book_id=BOOK_B),
            comments_page([COMMENT_A], response_sort="latest"),
        ]
        for page in cases:
            with self.subTest(page=page):
                self.client.comment_calls = []
                self.client.comment_results = [page]
                result, payload, text = self.call("book_comments", {
                    "book_id": BOOK_A, "pages": 2,
                })
                self.assert_tool_error(result, payload, text)
                self.assertIn("不一致", text)
                self.assertEqual(len(self.client.comment_calls), 1)

    def test_later_comment_response_identity_mismatch_keeps_prior_page(self):
        self.client.comment_results = [
            comments_page([COMMENT_A, COMMENT_B], next_cursor="cursor-1"),
            comments_page([COMMENT_C], book_id=BOOK_B, cursor="cursor-1",
                          next_cursor="cursor-2"),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(
            [item["comment_id"] for item in payload["comments"]],
            [COMMENT_A, COMMENT_B])
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=3, fetched=1,
            received=2, duplicates=0, unique=2,
            stop_reason="identity_mismatch", partial=True, failed_page=2,
            error={"code": "identity_mismatch",
                   "message": "书评响应书号与请求不一致"})
        self.assertEqual(summary["resume"], {
            "book_id": BOOK_A, "sort": "smart", "count": 10,
            "cursor": "cursor-1",
        })
        self.assertEqual(len(self.client.comment_calls), 2)

    def test_include_raw_multi_page_rejected_and_single_page_raw_preserved(self):
        before = self.client.total_calls()
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 2, "include_raw": True,
        })
        self.assert_tool_error(result, payload, text)
        self.assertIn("include_raw", text)
        self.assertEqual(self.client.total_calls(), before)

        page = comments_page([COMMENT_A])
        page["raw"] = {"synthetic": "raw-marker"}
        self.client.comment_results = [page]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 1, "include_raw": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload, page)
        self.assertNotIn("page_summary", payload)

    def test_page_summary_counts_source_and_timezone_are_explicit(self):
        self.client.comment_results = [
            comments_page([COMMENT_A, COMMENT_B], next_cursor="cursor-1"),
            comments_page([COMMENT_B, COMMENT_C], cursor="cursor-1",
                          next_cursor="cursor-2"),
        ]
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "pages": 2, "count": 2,
        })
        self.assertFalse(result.get("isError"), text)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=2, fetched=2,
            received=4, duplicates=1, unique=3, stop_reason="page_limit",
            partial=False)
        self.assertEqual(summary["resume"], {
            "book_id": BOOK_A, "sort": "smart", "count": 2,
            "cursor": "cursor-2",
        })
        self.assert_aware_timestamp(summary["observed_at"])


class ExportMcpContractTests(McpContractBase):
    def _prepare(self, name, arguments, queue_name, page):
        setattr(self.client, queue_name, [copy.deepcopy(page)])
        result, payload, text = self.call(name, {**arguments, "prepare_export": True})
        self.assertFalse(result.get("isError"), text)
        return payload

    def test_prepare_export_supported_sources_return_snapshot_without_disk(self):
        cases = [
            ("app_rank", {"rank": "app_recommend"}, "app_rank_results",
             rank_page([BOOK_A]), "app_rank"),
            ("web_rank", {"category": 1140}, "web_rank_results",
             web_rank_page([BOOK_A]), "web_rank"),
            ("app_category_books", {"category": 1140}, "app_category_results",
             app_category_page([BOOK_A]), "app_category"),
            ("web_category_books", {"category": 1140}, "web_library_results",
             web_library_page([BOOK_A]), "web_library"),
            ("recommend", {"source": "book", "book_id": BOOK_A},
             "recommend_results", recommend_page([BOOK_A]),
             "app_book_recommend"),
        ]
        for name, arguments, queue_name, page, source in cases:
            with self.subTest(tool=name):
                payload = self._prepare(name, arguments, queue_name, page)
                snapshot = payload["export_snapshot"]
                self.assertGreaterEqual(len(snapshot["snapshot_id"]), 32)
                self.assertEqual(snapshot["source"], source)
                self.assertEqual(snapshot["observed_at"], OBSERVED_AT)
                self.assertEqual(snapshot["rows"], 1)
                self.assertEqual(snapshot["row_count"], 1)
                self.assertIs(snapshot["partial"], False)
                self.assert_aware_timestamp(snapshot["created_at"])
                self.assert_aware_timestamp(snapshot["expires_at"])
                self.assertFalse(self.export_dir.exists())

        self.client.search_results = [search_page([BOOK_A], has_more=False)]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload["export_snapshot"]["source"], "app_search")
        self.assertFalse(self.export_dir.exists())

    def test_other_recommend_modes_reject_prepare_export_before_request(self):
        for source in ("home", "tab", "plan"):
            with self.subTest(source=source):
                before = self.client.total_calls()
                result, payload, text = self.call("recommend", {
                    "source": source, "prepare_export": True,
                })
                self.assert_tool_error(result, payload, text)
                self.assertEqual(self.client.total_calls(), before)

    def test_same_snapshot_exports_json_and_csv_without_requery(self):
        books = [
            make_book(BOOK_A, title="中文,标题\n第二行\"引号\"",
                      abstract="禁止简介标记", raw={"token": "禁止令牌标记"},
                      comments=["禁止书评标记"], local_path="禁止路径标记"),
            make_book(BOOK_B, title="=1+1", author="+cmd", score=0),
            make_book(BOOK_C, title="前导零书号"),
        ]
        self.client.search_results = [
            search_page([], books=[books[0], books[1]], offset=0,
                        next_offset=30, search_id="sid-1",
                        passback="passback-1"),
            search_page([], books=[books[1], books[2]], offset=30,
                        next_offset=None, search_id="sid-2",
                        passback="passback-2", has_more=False),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2, "prepare_export": True,
            "detail": "full",
        })
        self.assertFalse(result.get("isError"), text)
        snapshot_id = payload["export_snapshot"]["snapshot_id"]
        calls_after_query = self.client.total_calls()
        self.client.search_results = [
            search_page([BOOK_D], offset=0, next_offset=None,
                        search_id="changed-sid", passback="changed-passback",
                        has_more=False),
        ]

        result, json_receipt, text = self.call("export_books", {
            "snapshot_id": snapshot_id, "format": "json",
            "filename": "same-books.json",
        })
        self.assertFalse(result.get("isError"), text)
        result, csv_receipt, text = self.call("export_books", {
            "snapshot_id": snapshot_id, "format": "csv",
            "filename": "same-books.csv",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(self.client.total_calls(), calls_after_query)

        json_path = self.export_dir / "same-books.json"
        csv_path = self.export_dir / "same-books.csv"
        json_raw = json_path.read_bytes()
        csv_raw = csv_path.read_bytes()
        self.assertFalse(json_raw.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(csv_raw.startswith(b"\xef\xbb\xbf"))
        rows = json.loads(json_raw.decode("utf-8"))
        self.assertEqual([row["book_id"] for row in rows],
                         [BOOK_A, BOOK_B, BOOK_C])
        for row in rows:
            self.assertEqual(list(row), list(AE.EXPORT_COLUMNS))
            self.assertIsInstance(row["book_id"], str)
            self.assertEqual(row["source"], "app_search")
            self.assertEqual(row["observed_at"], OBSERVED_AT)
        self.assertEqual(rows[0]["title"], books[0]["title"])
        self.assertEqual(rows[1]["score"], 0)
        self.assertEqual(rows[2]["book_id"], BOOK_C)
        for forbidden in ("禁止简介标记", "禁止令牌标记", "禁止书评标记", "禁止路径标记"):
            self.assertNotIn(forbidden, json_raw.decode("utf-8"))

        table = list(csv.reader(io.StringIO(
            csv_raw.decode("utf-8-sig"), newline="")))
        self.assertEqual(table[0], list(AE.EXPORT_COLUMNS))
        self.assertEqual([row[2] for row in table[1:]],
                         [BOOK_A, BOOK_B, BOOK_C])
        self.assertEqual(table[2][3], "'=1+1")
        self.assertEqual(table[2][4], "'+cmd")
        for receipt, path in ((json_receipt, json_path), (csv_receipt, csv_path)):
            self.assertEqual(receipt["rows_written"], 3)
            self.assertEqual(receipt["bytes"], len(path.read_bytes()))
            self.assertEqual(receipt["bytes"], path.stat().st_size)
            self.assertEqual(receipt["source"], "app_search")
            self.assertEqual(receipt["observed_at"], OBSERVED_AT)
            self.assertIs(receipt["partial"], False)
            self.assertFalse(Path(receipt["location"]).is_absolute())
            self.assertNotIn(str(self.tmp), json.dumps(receipt, ensure_ascii=False))
        self.assertEqual(json_receipt["escaped_cells"], 0)
        self.assertEqual(csv_receipt["escaped_cells"], 2)

    def test_expired_and_unknown_snapshots_never_write_or_requery(self):
        self.client.app_rank_results = [rank_page([BOOK_A])]
        result, payload, text = self.call("app_rank", {
            "rank": "app_recommend", "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        snapshot_id = payload["export_snapshot"]["snapshot_id"]
        calls_after_query = self.client.total_calls()

        self.clock[0] += AE.SNAPSHOT_TTL_SECONDS
        for sid in (snapshot_id, "job-not-a-snapshot"):
            with self.subTest(snapshot_id=sid):
                result, payload, text = self.call("export_books", {
                    "snapshot_id": sid, "format": "json",
                    "filename": "expired.json",
                })
                self.assert_tool_error(result, payload, text)
                self.assertFalse(self.export_dir.exists())
                self.assertEqual(self.client.total_calls(), calls_after_query)

    def test_snapshot_row_limit_failure_keeps_full_query_result(self):
        rows = [make_book(str(7000000000000000000 + index))
                for index in range(AE.MAX_SNAPSHOT_ROWS + 1)]
        self.client.app_rank_results = [rank_page([], books=rows)]
        result, payload, text = self.call("app_rank", {
            "rank": "app_recommend", "prepare_export": True,
            "detail": "full",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload["count"], AE.MAX_SNAPSHOT_ROWS + 1)
        self.assertEqual(len(payload["books"]), AE.MAX_SNAPSHOT_ROWS + 1)
        self.assertNotIn("export_snapshot", payload)
        self.assertEqual(payload["export_snapshot_error"]["code"],
                         "snapshot_too_many_rows")
        self.assertFalse(self.export_dir.exists())

    def test_partial_search_snapshot_requires_allow_and_reports_failed_page(self):
        self.client.search_results = [
            search_page([BOOK_A, BOOK_B], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            TimeoutError("synthetic timeout"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2, "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        snapshot = payload["export_snapshot"]
        self.assertIs(snapshot["partial"], True)
        self.assertEqual(snapshot["failed_pages"], 1)
        self.assertEqual(snapshot["rows"], 2)
        snapshot_id = snapshot["snapshot_id"]
        calls_after_query = self.client.total_calls()

        result, rejected, text = self.call("export_books", {
            "snapshot_id": snapshot_id, "format": "json",
            "filename": "partial.json",
        })
        self.assert_tool_error(result, rejected, text)
        self.assertFalse(self.export_dir.exists())

        result, receipt, text = self.call("export_books", {
            "snapshot_id": snapshot_id, "format": "json",
            "filename": "partial.json", "allow_partial": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertIs(receipt["partial"], True)
        self.assertEqual(receipt["failed_pages"], 1)
        self.assertEqual(receipt["failed_items"], 0)
        self.assertEqual(receipt["partial_items"], 0)
        self.assertIsNone(receipt["unknown_remaining"])
        self.assertEqual(self.client.total_calls(), calls_after_query)
        rows = json.loads((self.export_dir / "partial.json").read_text(encoding="utf-8"))
        self.assertEqual([row["book_id"] for row in rows], [BOOK_A, BOOK_B])

    def test_app_rank_pages_success_summary_and_resume_are_preserved(self):
        summary = {
            "pages_requested": 2,
            "pages_fetched": 2,
            "received": 3,
            "duplicates": 1,
            "unique": 2,
            "stop_reason": "page_limit",
            "partial": False,
            "failed_page": None,
            "error": None,
            "resume": {"rank": "app_recommend", "group": "male",
                       "offset": 60, "limit": 30, "session_id": "rank-session"},
        }
        page = rank_page([BOOK_A, BOOK_B], has_more=True, next_offset=60)
        page["page_summary"] = summary
        self.client.app_rank_pages_results = [page]
        result, payload, text = self.call("app_rank", {
            "rank": "app_recommend", "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["book_id"] for item in payload["books"]],
                         [BOOK_A, BOOK_B])
        for key, value in summary.items():
            self.assertEqual(payload["page_summary"][key], value)
        self.assertEqual(payload["page_summary"]["source"], "app_rank")
        self.assertEqual(payload["page_summary"]["observed_at"], OBSERVED_AT)
        self.assertNotIn("export_snapshot", payload)

    def test_app_rank_pages_summary_and_partial_failure_are_preserved(self):
        summary = {
            "pages_requested": 2,
            "pages_fetched": 1,
            "received": 2,
            "duplicates": 0,
            "unique": 2,
            "stop_reason": "timeout",
            "partial": True,
            "failed_page": 2,
            "error": {"code": "timeout", "message": "后续榜单分页失败"},
            "resume": {"rank": "app_recommend", "group": "male",
                       "offset": 30, "limit": 30, "session_id": "rank-session"},
        }
        partial_result = rank_page([BOOK_A, BOOK_B])
        partial_result["page_summary"] = summary
        self.client.app_rank_pages_results = [
            F.PartialPageError(partial_result, 2, TimeoutError("synthetic timeout")),
        ]
        result, payload, text = self.call("app_rank", {
            "rank": "app_recommend", "pages": 2, "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["book_id"] for item in payload["books"]],
                         [BOOK_A, BOOK_B])
        self.assertEqual(payload["count"], 2)
        output_summary = payload["page_summary"]
        for key, value in summary.items():
            self.assertEqual(output_summary[key], value)
        self.assertEqual(output_summary["source"], "app_rank")
        self.assertEqual(output_summary["observed_at"], OBSERVED_AT)
        self.assertIs(payload["export_snapshot"]["partial"], True)
        self.assertEqual(payload["export_snapshot"]["failed_pages"], 1)
        self.assertEqual(self.client.app_rank_pages_calls, [{
            "rank": "app_recommend", "group": None, "pages": 2,
            "offset": 0, "limit": 30, "page_index": 0,
            "session_id": None, "category_id": None,
        }])

    def test_export_books_rejects_dangerous_filenames_without_writes(self):
        self.client.app_rank_results = [rank_page([BOOK_A])]
        result, payload, text = self.call("app_rank", {
            "rank": "app_recommend", "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        snapshot_id = payload["export_snapshot"]["snapshot_id"]
        dangerous = [
            "../escape.json", "sub/books.json", "sub\\books.json",
            str(self.tmp / "outside.json"), "C:\\outside.json",
            "books.json:stream", "CON.json", "nul.csv", "books.json ",
            "books.json.", "books.txt", "books",
        ]
        for filename in dangerous:
            with self.subTest(filename=filename):
                format_name = "csv" if filename.lower().endswith(".csv") else "json"
                result, payload, text = self.call("export_books", {
                    "snapshot_id": snapshot_id, "format": format_name,
                    "filename": filename,
                })
                self.assert_tool_error(result, payload, text)
                self.assertNotIn(str(self.tmp), text)
                self.assertEqual(list(self.export_dir.glob("*")) if self.export_dir.exists() else [], [])

    def test_export_books_validates_arguments_before_store_and_recovers(self):
        self.client.app_rank_results = [rank_page([BOOK_A])]
        result, payload, text = self.call("app_rank", {
            "rank": "app_recommend", "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        snapshot_id = payload["export_snapshot"]["snapshot_id"]
        cases = [
            {},
            {"snapshot_id": snapshot_id, "format": "xml", "filename": "x.xml"},
            {"snapshot_id": snapshot_id, "format": "json", "filename": "x.json",
             "overwrite": 1},
            {"snapshot_id": snapshot_id, "format": "json", "filename": "x.json",
             "allow_partial": "yes"},
            {"snapshot_id": snapshot_id, "format": "json", "filename": "x.json",
             "unknown": True},
        ]
        with mock.patch.object(self.store, "export_books",
                               wraps=self.store.export_books) as exported:
            for arguments in cases:
                with self.subTest(arguments=arguments):
                    result, payload, text = self.call("export_books", arguments)
                    self.assert_tool_error(result, payload, text)
            exported.assert_not_called()
        result, payload, text = self.call("catalog")
        self.assertFalse(result.get("isError"), text)

    def test_default_export_never_overwrites_existing_target(self):
        self.client.app_rank_results = [rank_page([BOOK_A])]
        result, payload, text = self.call("app_rank", {
            "rank": "app_recommend", "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        snapshot_id = payload["export_snapshot"]["snapshot_id"]
        result, receipt, text = self.call("export_books", {
            "snapshot_id": snapshot_id, "format": "json", "filename": "books.json",
        })
        self.assertFalse(result.get("isError"), text)
        target = self.export_dir / "books.json"
        original = target.read_bytes()
        result, payload, text = self.call("export_books", {
            "snapshot_id": snapshot_id, "format": "json", "filename": "books.json",
        })
        self.assert_tool_error(result, payload, text)
        self.assertEqual(target.read_bytes(), original)
        result, receipt, text = self.call("export_books", {
            "snapshot_id": snapshot_id, "format": "json", "filename": "books.json",
            "overwrite": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(target.read_bytes(), original)


class DownloadJobMcpContractTests(McpContractBase):
    def test_submit_returns_immediately_with_defaults_and_public_shape(self):
        manager = self.use_fake_job_manager(FakeJobManager())
        output = self.tmp / "downloads"
        with mock.patch.object(M, "_download_dir", return_value=output) as resolve:
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
            })
        self.assertFalse(result.get("isError"), text)
        resolve.assert_called_once_with(None)
        record = extract_job(payload)
        self.assertTrue(JOB_PUBLIC_KEYS.issubset(record), record)
        self.assertEqual(record["book_id"], BOOK_A)
        self.assertEqual(record["status"], "queued")
        self.assertGreaterEqual(len(record["job_id"]), 32)
        self.assert_aware_timestamp(record["created_at"])
        self.assertIsNone(record["started_at"])
        self.assertIsNone(record["finished_at"])
        self.assertIsNone(record["progress"])
        self.assertIsNone(record["result"])
        self.assertIsNone(record["error"])
        self.assertEqual(manager.calls, [{
            "action": "submit", "book_id": BOOK_A, "start": None, "end": None,
            "indent": True, "output_dir": output, "overwrite": False,
        }])
        self.assertFalse(output.exists())

    def test_action_specific_validation_happens_before_manager(self):
        manager = self.use_fake_job_manager(FakeJobManager())
        cases = [
            {},
            {"action": "other"},
            {"action": "submit"},
            {"action": "submit", "book_id": 7297316760233970688},
            {"action": "submit", "book_id": "123"},
            {"action": "submit", "book_id": BOOK_A, "preview_chars": 1},
            {"action": "submit", "book_id": BOOK_A, "start_chapter": True},
            {"action": "submit", "book_id": BOOK_A, "start_chapter": "1"},
            {"action": "submit", "book_id": BOOK_A, "start_chapter": 1.0},
            {"action": "submit", "book_id": BOOK_A, "start_chapter": 0},
            {"action": "submit", "book_id": BOOK_A, "start_chapter": 2,
             "end_chapter": 1},
            {"action": "submit", "book_id": BOOK_A, "indent": 1},
            {"action": "submit", "book_id": BOOK_A, "output_dir": 123},
            {"action": "submit", "book_id": BOOK_A, "overwrite": "false"},
            {"action": "get"},
            {"action": "get", "job_id": "job-x", "limit": 1},
            {"action": "list", "job_id": "job-x"},
            {"action": "list", "limit": True},
            {"action": "list", "limit": 0},
            {"action": "list", "limit": 51},
            {"action": "list", "limit": "2"},
            {"action": "cancel"},
            {"action": "cancel", "job_id": "job-x", "overwrite": True},
        ]
        with mock.patch.object(M, "_download_dir", return_value=self.tmp / "out"):
            for arguments in cases:
                with self.subTest(arguments=arguments):
                    result, payload, text = self.call("download_job", arguments)
                    self.assert_tool_error(result, payload, text)
        self.assertEqual(manager.calls, [])

    def test_invalid_job_arguments_do_not_initialize_manager(self):
        cases = [
            {"action": "submit"},
            {"action": "submit", "book_id": BOOK_A, "start_chapter": 0},
            {"action": "submit", "book_id": BOOK_A, "unknown": True},
            {"action": "get"},
            {"action": "list", "limit": 0},
            {"action": "cancel"},
        ]
        with mock.patch.object(
            M, "get_job_manager",
            side_effect=AssertionError("invalid input initialized job storage"),
        ) as getter:
            for arguments in cases:
                with self.subTest(arguments=arguments):
                    result, payload, text = self.call("download_job", arguments)
                    self.assert_tool_error(result, payload, text)
            getter.assert_not_called()

    def test_get_list_cancel_and_unknown_ids_follow_mcp_contract(self):
        manager = self.use_fake_job_manager(FakeJobManager())
        with mock.patch.object(M, "_download_dir", return_value=self.tmp / "out"):
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
            })
        self.assertFalse(result.get("isError"), text)
        job_id = extract_job(payload)["job_id"]

        result, payload, text = self.call("download_job", {
            "action": "get", "job_id": job_id,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(extract_job(payload)["job_id"], job_id)

        result, payload, text = self.call("download_job", {"action": "list"})
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["job_id"] for item in extract_jobs(payload)], [job_id])
        self.assertEqual(manager.calls[-1], {"action": "list", "limit": 10})

        result, payload, text = self.call("download_job", {
            "action": "list", "limit": 1,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(len(extract_jobs(payload)), 1)

        result, payload, text = self.call("download_job", {
            "action": "cancel", "job_id": job_id,
        })
        self.assertFalse(result.get("isError"), text)
        first_cancel = extract_job(payload)
        self.assertEqual(first_cancel["status"], "cancelled")
        result, payload, text = self.call("download_job", {
            "action": "cancel", "job_id": job_id,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(extract_job(payload), first_cancel)

        manager.records[job_id]["status"] = "succeeded"
        manager.records[job_id]["finished_at"] = FINISHED_AT
        manager.records[job_id]["error"] = None
        result, payload, text = self.call("download_job", {
            "action": "cancel", "job_id": job_id,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(extract_job(payload)["status"], "succeeded")
        self.assertEqual(extract_job(payload)["finished_at"], FINISHED_AT)

        for action in ("get", "cancel"):
            with self.subTest(action=action):
                result, payload, text = self.call("download_job", {
                    "action": action, "job_id": "job-does-not-exist",
                })
                self.assert_tool_error(result, payload, text)
        result, payload, text = self.call("catalog")
        self.assertFalse(result.get("isError"), text)

    def test_real_manager_submit_dedupe_conflict_and_running_state_through_mcp(self):
        started = threading.Event()
        release = threading.Event()
        finished = threading.Event()
        output = self.tmp / "输出 目录"

        def handler(book_id, output_dir, **kwargs):
            started.set()
            try:
                release.wait(5)
                return synthetic_success(book_id, output_dir)
            finally:
                finished.set()

        factory = JobFactory(handler)
        manager = self.use_real_job_manager(self.tmp / "jobs", factory)
        self.addCleanup(release.set)
        self.use_fake_job_manager(manager)
        with mock.patch.object(M, "_download_dir", return_value=output):
            before = time.monotonic()
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
                "start_chapter": 1, "end_chapter": 2,
            })
            submit_elapsed = time.monotonic() - before
            self.assertFalse(result.get("isError"), text)
            first = extract_job(payload)
            self.assertLess(submit_elapsed, 2.0)
            self.assertIn(first["status"], {"queued", "running"})
            self.assertTrue(started.wait(3))
            result, payload, text = self.call("download_job", {
                "action": "get", "job_id": first["job_id"],
            })
            self.assertFalse(result.get("isError"), text)
            self.assertEqual(extract_job(payload)["status"], "running")
            self.assert_aware_timestamp(extract_job(payload)["started_at"])

            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
                "start_chapter": 1, "end_chapter": 2,
                "indent": True, "overwrite": False,
            })
            self.assertFalse(result.get("isError"), text)
            self.assertEqual(extract_job(payload)["job_id"], first["job_id"])
            self.assertEqual(factory.created, 1)

            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
                "start_chapter": 1, "end_chapter": 3,
            })
            self.assert_tool_error(result, payload, text)
            self.assertEqual(factory.created, 1)

        release.set()
        self.assertTrue(finished.wait(3))
        wait_status(manager, first["job_id"], "succeeded")
        result, payload, text = self.call("download_job", {
            "action": "get", "job_id": first["job_id"],
        })
        self.assertFalse(result.get("isError"), text)
        record = extract_job(payload)
        self.assertEqual(record["status"], "succeeded")
        self.assertEqual(set(record["result"]), JOB_RESULT_KEYS)
        self.assertEqual(record["result"]["chapters"], 2)
        self.assertEqual(record["result"]["missing"], 0)
        self.assertGreater(record["result"]["bytes"], 0)
        self.assertNotIn(str(output), text)
        self.assertNotIn("synthetic test data", text)

    def test_all_five_foreground_calls_stay_responsive_while_worker_blocked(self):
        started = threading.Event()
        release = threading.Event()
        output = self.tmp / "out"

        def handler(book_id, output_dir, **kwargs):
            started.set()
            release.wait(5)
            return synthetic_success(book_id, output_dir)

        factory = JobFactory(handler)
        manager = self.use_real_job_manager(self.tmp / "jobs", factory)
        self.addCleanup(release.set)
        self.use_fake_job_manager(manager)
        with mock.patch.object(M, "_download_dir", return_value=output):
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
            })
            self.assertFalse(result.get("isError"), text)
            first_id = extract_job(payload)["job_id"]
            self.assertTrue(started.wait(3))

            operations = [
                lambda: self.call("download_job", {
                    "action": "submit", "book_id": BOOK_B,
                }),
                lambda: self.call("download_job", {
                    "action": "get", "job_id": first_id,
                }),
                lambda: self.call("download_job", {"action": "list"}),
                lambda: self.call("download_job", {
                    "action": "cancel", "job_id": "job-queued-placeholder",
                }),
                lambda: self.call("catalog"),
            ]
            # Replace the cancel target with the real queued job created by the
            # first foreground operation, then run all five timed operations.
            second_payload = None
            timed = []
            before = time.monotonic()
            second_payload = operations[0]()[1]
            timed.append(time.monotonic() - before)
            second_id = extract_job(second_payload)["job_id"]
            operations[3] = lambda: self.call("download_job", {
                "action": "cancel", "job_id": second_id,
            })
            for operation in operations[1:]:
                before = time.monotonic()
                operation()
                timed.append(time.monotonic() - before)
        self.assertEqual(len(timed), 5)
        for elapsed in timed:
            self.assertLess(elapsed, 2.0, timed)
        release.set()

    def test_directory_busy_rejects_submit_but_queries_and_catalog_remain_usable(self):
        started = threading.Event()
        release = threading.Event()
        root = self.tmp / "shared-jobs"
        output = self.tmp / "out"

        def handler(book_id, output_dir, **kwargs):
            started.set()
            release.wait(5)
            return synthetic_success(book_id, output_dir)

        first_factory = JobFactory(handler)
        first = self.use_real_job_manager(root, first_factory)
        self.addCleanup(release.set)
        second_factory = JobFactory(lambda *args, **kwargs: self.fail(
            "read-only observer must not start a download"))
        second = DJ.JobManager(root, second_factory, closing_timeout=1.0)
        self.addCleanup(second.close)
        self.use_fake_job_manager(first)
        with mock.patch.object(M, "_download_dir", return_value=output):
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
            })
            self.assertFalse(result.get("isError"), text)
            job_id = extract_job(payload)["job_id"]
            self.assertTrue(started.wait(3))

            self.use_fake_job_manager(second)
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_B,
            })
            self.assert_tool_error(result, payload, text)
            self.assertIn("占用", text)
            self.assertEqual(second_factory.created, 0)

            result, payload, text = self.call("download_job", {
                "action": "get", "job_id": job_id,
            })
            self.assertFalse(result.get("isError"), text)
            self.assertEqual(extract_job(payload)["status"], "running")
            result, payload, text = self.call("download_job", {"action": "list"})
            self.assertFalse(result.get("isError"), text)
            self.assertEqual(extract_jobs(payload)[0]["status"], "running")
            result, payload, text = self.call("catalog")
            self.assertFalse(result.get("isError"), text)
        release.set()

    def test_restart_marks_leftover_interrupted_and_preserves_terminal_history(self):
        output = self.tmp / "out"
        root = self.tmp / "restart-jobs"
        release = threading.Event()
        finished = threading.Event()

        def handler(book_id, output_dir, **kwargs):
            if book_id == BOOK_B:
                release.wait(5)
                finished.set()
            return synthetic_success(book_id, output_dir)

        first_factory = JobFactory(handler)
        first = self.use_real_job_manager(root, first_factory, closing_timeout=0.0)
        self.addCleanup(release.set)
        self.use_fake_job_manager(first)
        with mock.patch.object(M, "_download_dir", return_value=output):
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
            })
            self.assertFalse(result.get("isError"), text)
            succeeded_id = extract_job(payload)["job_id"]
            wait_status(first, succeeded_id, "succeeded")
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_B,
            })
            self.assertFalse(result.get("isError"), text)
            interrupted_id = extract_job(payload)["job_id"]
            wait_status(first, interrupted_id, "running")

        first.close()
        release.set()
        self.assertTrue(finished.wait(3))

        restart_factory = JobFactory(lambda *args, **kwargs: self.fail(
            "interrupted jobs must not auto-resume"))
        restarted = self.use_real_job_manager(root, restart_factory)
        self.use_fake_job_manager(restarted)
        result, payload, text = self.call("download_job", {
            "action": "get", "job_id": interrupted_id,
        })
        self.assertFalse(result.get("isError"), text)
        interrupted = extract_job(payload)
        self.assertEqual(interrupted["status"], "interrupted")
        self.assertIsNone(interrupted["result"])
        self.assertEqual(interrupted["error"]["code"], "interrupted")
        self.assert_aware_timestamp(interrupted["finished_at"])
        result, payload, text = self.call("download_job", {
            "action": "get", "job_id": succeeded_id,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(extract_job(payload)["status"], "succeeded")
        result, payload, text = self.call("download_job", {"action": "list"})
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(
            {item["job_id"] for item in extract_jobs(payload)},
            {succeeded_id, interrupted_id})
        self.assertEqual(restart_factory.created, 0)

    def test_job_manager_errors_are_sanitized_tool_errors_and_catalog_recovers(self):
        manager = self.use_fake_job_manager(FakeJobManager())
        private = str(self.tmp / "private-job-location")
        manager.submit_error = DJ.JobError(
            "storage_unwritable", "任务目录不可写：" + private)
        with mock.patch.object(M, "_download_dir", return_value=self.tmp / "out"):
            result, payload, text = self.call("download_job", {
                "action": "submit", "book_id": BOOK_A,
            })
        self.assert_tool_error(result, payload, text)
        self.assertNotIn(private, text)
        self.assertNotIn(self.tmp.name, text)
        result, payload, text = self.call("catalog")
        self.assertFalse(result.get("isError"), text)


class Rework121RegressionTests(McpContractBase):
    """Rework 1.2.1 regressions for FQ-AGENT-002 R01.

    B04: every cursor-visited check must win over the page-limit branch,
    including on the last permitted request (0->A->0 at pages=2).
    B06/B07: export snapshots use exactly the shaped rows actually returned
    for all six listing sources and all detail modes/formats.
    B01: mode=suggest accepts omitted/1 and explicit default-valued controls,
    rejecting multi-page and export requests before any upstream call.
    Search boundary: the same termination precedence is verified for the
    search offset/state machine.
    """

    # ------------------------------------------------------------------
    # B04  book_comments pagination termination
    # ------------------------------------------------------------------
    def _comment_pages(self, specs, *, sort="smart", count=10):
        return [
            comments_page(ids, book_id=BOOK_A, sort=sort, count=count,
                          cursor=cursor, next_cursor=next_cursor,
                          has_more=has_more)
            for ids, cursor, next_cursor, has_more in specs
        ]

    def _run_comments(self, results, *, pages, cursor="0", sort="smart",
                      count=10):
        self.client.comment_calls = []
        self.client.comment_results = list(results)
        result, payload, text = self.call("book_comments", {
            "book_id": BOOK_A, "sort": sort, "count": count,
            "cursor": cursor, "pages": pages,
        })
        self.assertFalse(result.get("isError"), text)
        return payload

    def test_comments_two_page_budget_cycle_is_stalled_at_limit(self):
        """0 -> A -> 0 with pages=2: both pages kept, stalled, no resume."""
        payload = self._run_comments(self._comment_pages([
            ([COMMENT_A], "0", "A", True),
            ([COMMENT_B], "A", "0", True),
        ]), pages=2)
        self.assertEqual([item["comment_id"] for item in payload["comments"]],
                         [COMMENT_A, COMMENT_B])
        self.assertEqual([item["comment_id"] for item in
                          payload["comments"]], [COMMENT_A, COMMENT_B])
        self.assertEqual([call["cursor"] for call in self.client.comment_calls],
                         ["0", "A"])
        self.assertEqual(len(self.client.comment_calls), 2)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=2, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="stalled",
            partial=True)
        self.assertIsNone(summary["resume"])
        self.assertIsNone(summary["failed_page"])
        self.assertIsNone(summary["error"])
        self.assertEqual(payload["count"], 2)
        self.assertEqual(payload["total"], 100)
        self.assertEqual(payload["score_count"], 10)
        self.assertEqual(payload["comment_count"], 100)
        self.assertIs(payload["has_more"], True)
        self.assertEqual(payload["next_cursor"], "0")

    def test_comments_three_page_budget_detects_two_node_cycle_early(self):
        """The same two responses with pages=3 must stop after two requests."""
        payload = self._run_comments(self._comment_pages([
            ([COMMENT_A], "0", "A", True),
            ([COMMENT_B], "A", "0", True),
        ]), pages=3)
        self.assertEqual([item["comment_id"] for item in payload["comments"]],
                         [COMMENT_A, COMMENT_B])
        self.assertEqual(len(self.client.comment_calls), 2)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=3, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="stalled",
            partial=True)
        self.assertIsNone(summary["resume"])
        self.assertEqual(payload["count"], 2)

    def test_comments_nonzero_initial_cursor_cycle_is_stalled(self):
        """A cycle back to a non-zero initial cursor is detected at the limit."""
        payload = self._run_comments(self._comment_pages([
            ([COMMENT_A], "seed-cursor", "A", True),
            ([COMMENT_B], "A", "seed-cursor", True),
        ]), pages=2, cursor="seed-cursor")
        self.assertEqual([call["cursor"] for call in self.client.comment_calls],
                         ["seed-cursor", "A"])
        self.assertEqual(len(self.client.comment_calls), 2)
        self.assertEqual([item["comment_id"] for item in payload["comments"]],
                         [COMMENT_A, COMMENT_B])
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=2, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="stalled",
            partial=True)
        self.assertIsNone(summary["resume"])
        self.assertEqual(payload["count"], 2)

    def test_comments_multi_node_cursor_cycle_is_stalled_at_limit_and_early(self):
        """Three-node cycle c0->c1->c2->c0: no fourth request at pages=3 or 4."""
        for pages in (3, 4):
            with self.subTest(pages=pages):
                results = self._comment_pages([
                    ([COMMENT_A], "c0", "c1", True),
                    ([COMMENT_B], "c1", "c2", True),
                    ([COMMENT_C], "c2", "c0", True),
                    ([COMMENT_A, COMMENT_B], "c0", "sentinel", True),
                ])
                payload = self._run_comments(results, pages=pages, cursor="c0")
                self.assertEqual(
                    [call["cursor"] for call in self.client.comment_calls],
                    ["c0", "c1", "c2"])
                self.assertEqual(len(self.client.comment_calls), 3)
                # The sentinel fourth page remains untouched: no confirmation
                # request is issued to prove the cycle.
                self.assertEqual(len(self.client.comment_results), 1)
                self.assertEqual(
                    [item["comment_id"] for item in payload["comments"]],
                    [COMMENT_A, COMMENT_B, COMMENT_C])
                summary = payload["page_summary"]
                self.assert_page_summary(
                    summary, source="app_book_comments", requested=pages,
                    fetched=3, received=3, duplicates=0, unique=3,
                    stop_reason="stalled", partial=True)
                self.assertIsNone(summary["resume"])

    def test_comments_self_loop_is_stalled_at_page_limit(self):
        """next_cursor == current cursor at the page limit stays ``stalled``."""
        for initial in ("0", "loop-cursor"):
            with self.subTest(initial=initial):
                payload = self._run_comments(self._comment_pages([
                    ([COMMENT_A], initial, initial, True),
                ]), pages=2, cursor=initial)
                self.assertEqual(len(self.client.comment_calls), 1)
                self.assertEqual(self.client.comment_calls[0]["cursor"],
                                 initial)
                self.assertEqual(
                    [item["comment_id"] for item in payload["comments"]],
                    [COMMENT_A])
                summary = payload["page_summary"]
                self.assert_page_summary(
                    summary, source="app_book_comments", requested=2,
                    fetched=1, received=1, duplicates=0, unique=1,
                    stop_reason="stalled", partial=True)
                self.assertIsNone(summary["resume"])

    def test_comments_normal_page_limit_and_exhausted_tail_are_unchanged(self):
        """Normal page_limit keeps a safe resume; a false has_more is exhausted."""
        payload = self._run_comments(self._comment_pages([
            ([COMMENT_A], "0", "cursor-1", True),
            ([COMMENT_B], "cursor-1", "cursor-2", True),
        ]), pages=2)
        self.assertEqual(len(self.client.comment_calls), 2)
        self.assertEqual([item["comment_id"] for item in payload["comments"]],
                         [COMMENT_A, COMMENT_B])
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=2, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="page_limit",
            partial=False)
        self.assertEqual(summary["resume"], {
            "book_id": BOOK_A, "sort": "smart", "count": 10,
            "cursor": "cursor-2",
        })
        self.assertIs(payload["has_more"], True)
        self.assertEqual(payload["next_cursor"], "cursor-2")

        payload = self._run_comments(self._comment_pages([
            ([COMMENT_A], "0", "cursor-1", True),
            ([COMMENT_B], "cursor-1", "", False),
        ]), pages=3)
        self.assertEqual(len(self.client.comment_calls), 2)
        self.assertEqual([item["comment_id"] for item in payload["comments"]],
                         [COMMENT_A, COMMENT_B])
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_book_comments", requested=3, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="exhausted",
            partial=False)
        self.assertIsNone(summary["resume"])
        self.assertIs(payload["has_more"], False)
        self.assertEqual(payload["count"], 2)

    # ------------------------------------------------------------------
    # B01  suggest explicit defaults vs unsupported controls
    # ------------------------------------------------------------------
    def test_suggest_invalid_pages_and_export_controls_are_rejected_without_upstream(self):
        """pages 2..10, 0, 11, bool, float, null, string and export true/null
        are rejected before any upstream call; the server stays usable."""
        for pages in [0, 11, True, False, 1.5, None, "1"] + list(range(2, 11)):
            with self.subTest(pages=pages):
                self.client.suggest_results = [{
                    "source": "app_search_suggest", "query": "合成搜索",
                    "suggestions": [{"name": "合成词", "keyword": "合成词"}],
                }]
                self.client.suggest_calls = []
                before = self.client.total_calls()
                result, payload, text = self.call("search", {
                    "query": "合成搜索", "mode": "suggest", "pages": pages,
                })
                self.assert_tool_error(result, payload, text)
                self.assertIn("pages", text)
                self.assertEqual(self.client.total_calls(), before)
        for value in (True, None, "true", 1, 0):
            with self.subTest(prepare_export=value):
                self.client.suggest_results = [{
                    "source": "app_search_suggest", "query": "合成搜索",
                    "suggestions": [{"name": "合成词", "keyword": "合成词"}],
                }]
                self.client.suggest_calls = []
                before = self.client.total_calls()
                result, payload, text = self.call("search", {
                    "query": "合成搜索", "mode": "suggest",
                    "prepare_export": value,
                })
                self.assert_tool_error(result, payload, text)
                self.assertIn("prepare_export", text)
                self.assertEqual(self.client.total_calls(), before)
        result, payload, text = self.call("search", {
            "query": "合成搜索", "mode": "suggest", "pages": 1,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertIn("suggestions", payload)

    # ------------------------------------------------------------------
    # Search boundary parity (similar issue check for offset/state cycles)
    # ------------------------------------------------------------------
    def test_search_cycle_and_stall_are_not_masked_by_page_limit(self):
        """Two-page budget returning to offset 0 must be stalled, not page_limit."""
        self.client.search_calls = []
        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_B], offset=30, next_offset=0,
                        search_id="sid-0", passback="passback-0"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual([item["book_id"] for item in payload["books"]],
                         [BOOK_A, BOOK_B])
        self.assertEqual(len(self.client.search_calls), 2)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=2, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="stalled",
            partial=True)
        self.assertIsNone(summary["resume"])

        # A multi-node search cycle (offset 60 -> 30) is rejected by the
        # strict-progress check before any page-limit resume can be produced.
        self.client.search_calls = []
        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_B], offset=30, next_offset=60,
                        search_id="sid-2", passback="passback-2"),
            search_page([BOOK_C], offset=60, next_offset=30,
                        search_id="sid-3", passback="passback-3"),
            search_page([BOOK_D], offset=90, next_offset=120,
                        search_id="sid-4", passback="passback-4"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 4,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(len(self.client.search_calls), 3)
        self.assertEqual(len(self.client.search_results), 1)
        self.assertEqual([item["book_id"] for item in payload["books"]],
                         [BOOK_A, BOOK_B, BOOK_C])
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=4, fetched=3,
            received=3, duplicates=0, unique=3, stop_reason="stalled",
            partial=True)
        self.assertIsNone(summary["resume"])

    def test_search_normal_page_limit_and_exhausted_tail_are_unchanged(self):
        self.client.search_calls = []
        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_B], offset=30, next_offset=60,
                        search_id="sid-2", passback="passback-2"),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 2,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(len(self.client.search_calls), 2)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=2, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="page_limit",
            partial=False)
        self.assertEqual(summary["resume"], {
            "query": "合成搜索", "mode": "books", "tab_type": 3,
            "detail": "brief", "offset": 60, "search_id": "sid-2",
            "passback": "passback-2",
        })
        self.assertIs(payload["has_more"], True)

        self.client.search_calls = []
        self.client.search_results = [
            search_page([BOOK_A], offset=0, next_offset=30,
                        search_id="sid-1", passback="passback-1"),
            search_page([BOOK_B], offset=30, next_offset=None,
                        search_id="sid-2", passback="passback-2",
                        has_more=False),
        ]
        result, payload, text = self.call("search", {
            "query": "合成搜索", "pages": 3,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(len(self.client.search_calls), 2)
        summary = payload["page_summary"]
        self.assert_page_summary(
            summary, source="app_search", requested=3, fetched=2,
            received=2, duplicates=0, unique=2, stop_reason="exhausted",
            partial=False)
        self.assertIsNone(summary["resume"])
        self.assertIs(payload["has_more"], False)

    # ------------------------------------------------------------------
    # B06/B07  six sources x three detail modes x two formats (36 files)
    # ------------------------------------------------------------------
    def _matrix_books(self):
        first = make_book(
            BOOK_C,
            title="合成,标题\"引号\"\n第二行",
            author="甲/乙",
            category="类别/分组",
            status="连载中",
            score=0,
            word_count=12345,
            word_count_text="1.2万",
            read_count="6789",
            read_count_text="6789",
            read_count_all=0,
            all_bookshelf_count=0,
            chapter_count=0,
            updated_at="2026-12-24T10:00:00+08:00",
            abstract="禁止简介标记",
            raw={"token": "禁止令牌标记"},
            local_path="禁止路径标记",
        )
        second = {
            "book_id": "100002",
            "title": "合成第二本",
            "score": 0,
            "word_count": 0,
            "word_count_text": "0",
            "read_count": 0,
            "read_count_text": "0",
        }
        return [first, second, first]

    @staticmethod
    def _matrix_single_page(source, books):
        if source == "app_rank":
            return rank_page([], books=copy.deepcopy(books), has_more=False)
        if source == "web_rank":
            page = web_rank_page([])
        elif source == "app_category_books":
            page = app_category_page([])
        elif source == "web_category_books":
            page = web_library_page([])
        elif source == "recommend":
            page = recommend_page([])
        else:  # pragma: no cover - guarded by the matrix table
            raise AssertionError(source)
        page["books"] = copy.deepcopy(books)
        page["has_more"] = False
        page["next_offset"] = None
        return page

    def test_six_sources_three_detail_modes_two_formats_match_returned_rows(self):
        """36 real file round-trips: 6 sources x (omitted/brief/full) x (JSON/CSV).

        For every combination the snapshot/export must match the rows actually
        returned after `_shape_books`: brief must not regain hidden word_count
        or read_count; missing fields stay null/empty; zero values and long
        leading-zero IDs survive; duplicates and order match the response
        (search de-duplicates across pages by contract); export performs zero
        upstream calls.  A marker is planted in the pre-shaping full fixture
        to prove non-whitelisted data never reaches either file.
        """
        first = self._matrix_books()
        sources = [
            ("app_rank", {"rank": "app_recommend"}, "app_rank_results",
             "app_rank", 1),
            ("web_rank", {"category": 1140}, "web_rank_results",
             "web_rank", 1),
            ("app_category_books", {"category": 1140},
             "app_category_results", "app_category", 1),
            ("web_category_books", {"category": 1140},
             "web_library_results", "web_library", 1),
            ("recommend", {"source": "book", "book_id": BOOK_A},
             "recommend_results", "app_book_recommend", 1),
            ("search", {"query": "合成搜索", "pages": 2}, "search_results",
             "app_search", 2),
        ]
        detail_modes = [(None, "omitted", "omitted"),
                        ("brief", "brief", "brief"),
                        ("full", "full", "full")]
        files_written = 0
        for source, base_args, queue_name, expected_source, expected_query_calls in sources:
            for mode, mode_label, _ in detail_modes:
                with self.subTest(source=source, detail=mode_label):
                    books = copy.deepcopy(first)
                    if source == "search":
                        pages_fixture = [
                            search_page([], books=copy.deepcopy(books[:2]),
                                        offset=0, next_offset=30,
                                        search_id="sid-1",
                                        passback="passback-1"),
                            search_page(
                                [], books=copy.deepcopy([books[1], books[0]]),
                                offset=30, next_offset=None,
                                search_id="sid-2", passback="passback-2",
                                has_more=False),
                        ]
                        setattr(self.client, queue_name, pages_fixture)
                    else:
                        setattr(self.client, queue_name, [
                            self._matrix_single_page(source, books)])
                    arguments = dict(base_args)
                    if mode is not None:
                        arguments["detail"] = mode
                    arguments["prepare_export"] = True
                    calls_before = self.client.total_calls()
                    result, payload, text = self.call(source, arguments)
                    self.assertFalse(result.get("isError"), text)
                    calls_after_query = self.client.total_calls()
                    self.assertEqual(
                        calls_after_query - calls_before,
                        expected_query_calls)

                    returned = payload["books"]
                    expected_ids = ([books[0]["book_id"], books[1]["book_id"]]
                                    if source == "search"
                                    else [book["book_id"] for book in books])
                    self.assertEqual([book["book_id"] for book in returned],
                                     expected_ids)
                    self.assertEqual(payload["count"], len(returned))
                    if source == "search":
                        summary = payload["page_summary"]
                        self.assertEqual(summary["received"], 4)
                        self.assertEqual(summary["duplicates"], 2)
                        self.assertEqual(summary["unique"], 2)
                        self.assertEqual(summary["stop_reason"], "exhausted")
                    else:
                        self.assertEqual(expected_ids,
                                         [BOOK_C, "100002", BOOK_C])

                    snapshot = payload["export_snapshot"]
                    self.assertEqual(snapshot["source"], expected_source)
                    self.assertEqual(snapshot["observed_at"], OBSERVED_AT)
                    self.assertEqual(snapshot["rows"], len(returned))
                    self.assertEqual(snapshot["row_count"], len(returned))
                    self.assertIs(snapshot["partial"], False)

                    if mode != "full":
                        self.assertEqual(len(returned), len(expected_ids))
                        for book in returned:
                            self.assertTrue(
                                set(book) <= set(M.BRIEF_FIELDS), book)
                            self.assertNotIn("word_count", book)
                            self.assertNotIn("read_count", book)
                            self.assertNotIn("abstract", book)
                        self.assertEqual(returned[0]["score"], 0)
                        self.assertEqual(returned[0]["word_count_text"],
                                         "1.2万")
                        self.assertEqual(returned[1]["word_count_text"], "0")
                        self.assertEqual(returned[0]["read_count_text"],
                                         "6789")
                        self.assertEqual(returned[1]["read_count_text"], "0")
                    else:
                        self.assertEqual(returned[0]["word_count"], 12345)
                        self.assertEqual(returned[0]["read_count"], "6789")
                        self.assertEqual(returned[0]["abstract"],
                                         "禁止简介标记")
                        self.assertEqual(returned[1]["word_count"], 0)
                        self.assertEqual(returned[1]["read_count"], 0)
                        self.assertNotIn("author", returned[1])

                    def expected_cell(book, column):
                        if column == "source":
                            return expected_source
                        if column == "observed_at":
                            return OBSERVED_AT
                        value = book.get(column)
                        return None if value is None or value == "" else value

                    for fmt in ("json", "csv"):
                        with self.subTest(source=source, detail=mode_label,
                                          format=fmt):
                            filename = "%s-%s.%s" % (
                                source, mode_label, fmt)
                            rec_result, receipt, rec_text = self.call(
                                "export_books", {
                                    "snapshot_id": snapshot["snapshot_id"],
                                    "format": fmt, "filename": filename,
                                })
                            self.assertFalse(rec_result.get("isError"),
                                             rec_text)
                            path = self.export_dir / filename
                            raw = path.read_bytes()
                            self.assertEqual(receipt["bytes"], len(raw))
                            self.assertEqual(receipt["bytes"],
                                             path.stat().st_size)
                            self.assertEqual(receipt["rows_written"],
                                             len(returned))
                            self.assertEqual(receipt["source"],
                                             expected_source)
                            self.assertEqual(receipt["observed_at"],
                                             OBSERVED_AT)
                            self.assertIs(receipt["partial"], False)
                            self.assertEqual(receipt["format"], fmt)
                            for marker in ("禁止简介标记", "禁止令牌标记",
                                           "禁止路径标记"):
                                self.assertNotIn(marker.encode("utf-8"), raw)

                            if fmt == "json":
                                self.assertFalse(
                                    raw.startswith(b"\xef\xbb\xbf"))
                                rows = json.loads(raw.decode("utf-8"))
                                self.assertIsInstance(rows, list)
                                self.assertEqual(len(rows), len(returned))
                                for row, book in zip(rows, returned):
                                    self.assertEqual(list(row),
                                                     list(AE.EXPORT_COLUMNS))
                                    for column in AE.EXPORT_COLUMNS:
                                        want = expected_cell(book, column)
                                        self.assertEqual(
                                            row[column], want,
                                            "%s/%s/%s %s" % (
                                                source, mode_label, fmt,
                                                column))
                                        self.assertIs(type(row[column]),
                                                      type(want))
                                # Legal zeros survive; hidden brief fields do
                                # not come back from the raw internal rows.
                                self.assertEqual(rows[0]["score"], 0)
                                self.assertEqual(rows[0]["book_id"], BOOK_C)
                                self.assertEqual(rows[1]["book_id"], "100002")
                                if mode != "full":
                                    for row in rows:
                                        self.assertIsNone(row["word_count"])
                                        self.assertIsNone(row["read_count"])
                                        self.assertEqual(
                                            row["word_count_text"] in
                                            ("1.2万", "0"), True)
                                else:
                                    self.assertEqual(rows[0]["word_count"],
                                                     12345)
                                    self.assertEqual(rows[0]["read_count"],
                                                     "6789")
                                    self.assertEqual(rows[1]["word_count"], 0)
                                    self.assertEqual(rows[1]["read_count"], 0)
                            else:
                                self.assertTrue(
                                    raw.startswith(b"\xef\xbb\xbf"))
                                text_stream = io.StringIO(
                                    raw.decode("utf-8-sig"), newline="")
                                reader = csv.DictReader(text_stream)
                                self.assertEqual(reader.fieldnames,
                                                 list(AE.EXPORT_COLUMNS))
                                rows = list(reader)
                                self.assertEqual(len(rows), len(returned))
                                for row, book in zip(rows, returned):
                                    for column in AE.EXPORT_COLUMNS:
                                        want = expected_cell(book, column)
                                        want_text = ("" if want is None
                                                     else str(want))
                                        self.assertEqual(
                                            row[column], want_text,
                                            "%s/%s/%s %s" % (
                                                source, mode_label, fmt,
                                                column))
                                if mode != "full":
                                    for row in rows:
                                        self.assertEqual(row["word_count"], "")
                                        self.assertEqual(row["read_count"], "")
                                else:
                                    self.assertEqual(rows[0]["word_count"],
                                                     "12345")
                                    self.assertEqual(rows[0]["read_count"],
                                                     "6789")
                                    self.assertEqual(rows[1]["word_count"],
                                                     "0")
                                    self.assertEqual(rows[1]["read_count"],
                                                     "0")
                                self.assertEqual(rows[0]["score"], "0")
                                self.assertEqual(rows[1]["score"], "0")
                            print("[MATRIX-1.2.1] source=%s detail=%s format=%s "
                                  "rows=%d ids=%s zeros=0 missing=null roundtrip=ok"
                                  % (source, mode_label, fmt, len(returned),
                                     ",".join(expected_ids)), flush=True)
                            files_written += 1

                    # Both formats ran from the same snapshot with no network.
                    self.assertEqual(self.client.total_calls(),
                                     calls_after_query)
                    used = [p.name for p in self.export_dir.iterdir()
                            if p.is_file()]
                    self.assertEqual(len(used), files_written)
        self.assertEqual(files_written, 36)


class SimilarIssues121RegressionTests(McpContractBase):
    """Regression tests from the targeted same-class audit (S2/S3/S4)."""

    def test_web_rank_empty_rank_version_and_single_page_resume(self):
        self.client.web_rank_results = [
            web_rank_page([BOOK_A], has_more=True, next_offset=20),
            web_rank_page([BOOK_B], has_more=False, next_offset=None),
        ]
        args = {"category": "1140", "gender": "female", "rank_type": "new",
                "offset": 0, "limit": 5, "rank_version": "",
                "prepare_export": True}
        result, payload, text = self.call("web_rank", args)
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(self.client.web_rank_calls[0]["rank_version"], "")
        resume = payload["resume"]
        self.assertIsInstance(resume, dict)
        self.assertEqual(resume, payload["page_summary"]["resume"])
        self.assertEqual(resume["rank_version"], "")
        self.assertEqual(resume["offset"], 20)
        self.assert_page_summary(
            payload["page_summary"], source="web_rank", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="page_limit", partial=False)

        # Feed page_summary.resume back unchanged: every key must be accepted
        # (including the explicit empty rank_version) and filters preserved.
        replay = dict(resume)
        replay["prepare_export"] = True
        result2, payload2, text2 = self.call("web_rank", replay)
        self.assertFalse(result2.get("isError"), text2)
        second_call = self.client.web_rank_calls[1]
        first_call = self.client.web_rank_calls[0]
        for key in ("category", "gender", "rank_type", "limit", "rank_version"):
            self.assertEqual(second_call[key], first_call[key], key)
        self.assertEqual(second_call["offset"], 20)
        self.assertIsNone(payload2["resume"])
        self.assertIsNone(payload2["page_summary"]["resume"])
        self.assert_page_summary(
            payload2["page_summary"], source="web_rank", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="exhausted", partial=False)

        # has_more=true without next_offset is not a safely resumable page.
        self.client.web_rank_results = [
            web_rank_page([BOOK_A], has_more=True, next_offset=None)]
        result3, payload3, text3 = self.call("web_rank", {
            "category": "1140", "limit": 5, "prepare_export": True})
        self.assertFalse(result3.get("isError"), text3)
        self.assertIsNone(payload3["resume"])
        self.assertIsNone(payload3["page_summary"]["resume"])
        self.assertTrue(payload3["page_summary"]["partial"])
        self.assert_page_summary(
            payload3["page_summary"], source="web_rank", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="missing_state", partial=True)

    def test_app_category_resume_preserves_filters_and_tail_is_null(self):
        self.client.app_category_results = [
            app_category_page([BOOK_A], has_more=True, next_offset=20),
            app_category_page([BOOK_B], has_more=False, next_offset=20),
        ]
        args = {"category": 1140, "gender": "female", "offset": 0, "limit": 10,
                "sort": "hot", "status": "completed", "word_number": "300plus",
                "sub_category": "12", "algo_type": 7, "prepare_export": True}
        result, payload, text = self.call("app_category_books", args)
        self.assertFalse(result.get("isError"), text)
        resume = payload["resume"]
        self.assertEqual(resume, payload["page_summary"]["resume"])
        self.assertEqual(resume["category"], 1140)
        self.assertEqual(resume["gender"], "female")
        self.assertEqual(resume["sort"], 24)
        self.assertEqual(resume["status"], "0")
        self.assertEqual(resume["word_number"], "3")
        self.assertEqual(resume["sub_category"], "12")
        self.assertEqual(resume["algo_type"], 7)
        self.assertEqual(resume["offset"], 20)
        self.assertEqual(resume["session_id"], "category-session")
        self.assert_page_summary(
            payload["page_summary"], source="app_category", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="page_limit", partial=False)

        replay = dict(resume)
        replay["prepare_export"] = True
        result2, payload2, text2 = self.call("app_category_books", replay)
        self.assertFalse(result2.get("isError"), text2)
        first_call = self.client.app_category_calls[0]
        second_call = self.client.app_category_calls[1]
        for key in ("genre_type", "limit", "sort_by", "book_status",
                    "word_number", "sub_category_id"):
            self.assertEqual(second_call[key], first_call[key], key)
        self.assertEqual(second_call["offset"], 20)
        self.assertEqual(second_call["session_id"], "category-session")
        # Tail with a stale next_offset still has no continuation object.
        self.assertIsNone(payload2["resume"])
        self.assertIsNone(payload2["page_summary"]["resume"])
        self.assert_page_summary(
            payload2["page_summary"], source="app_category", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="exhausted", partial=False)

        # has_more=true but next_offset missing -> missing_state, no resume.
        self.client.app_category_results = [
            app_category_page([BOOK_A], has_more=True, next_offset=None)]
        result3, payload3, text3 = self.call("app_category_books", {
            "category": 1140, "prepare_export": True})
        self.assertFalse(result3.get("isError"), text3)
        self.assertIsNone(payload3["resume"])
        self.assertIsNone(payload3["page_summary"]["resume"])
        self.assert_page_summary(
            payload3["page_summary"], source="app_category", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="missing_state", partial=True)

        # web_category_books tail: top-level resume and page_summary both null.
        self.client.web_library_results = [
            web_library_page([BOOK_A], has_more=False)]
        result4, payload4, text4 = self.call("web_category_books", {
            "category": "1140", "page_index": 3, "limit": 18,
            "prepare_export": True})
        self.assertFalse(result4.get("isError"), text4)
        self.assertIsNone(payload4["resume"])
        self.assertIsNone(payload4["page_summary"]["resume"])
        self.assert_page_summary(
            payload4["page_summary"], source="web_library", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="exhausted", partial=False)

    def test_recommend_tail_and_missing_offset_have_no_resume(self):
        self.client.recommend_results = [
            recommend_page([BOOK_A], has_more=False, next_offset=10),
            recommend_page([BOOK_A], has_more=True, next_offset=None),
        ]
        result, payload, text = self.call("recommend", {
            "source": "book", "book_id": BOOK_A, "prepare_export": True})
        self.assertFalse(result.get("isError"), text)
        self.assertIsNone(payload["resume"])
        self.assertIsNone(payload["page_summary"]["resume"])
        self.assert_page_summary(
            payload["page_summary"], source="app_book_recommend", requested=1,
            fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="exhausted", partial=False)

        result2, payload2, text2 = self.call("recommend", {
            "source": "book", "book_id": BOOK_A, "prepare_export": True})
        self.assertFalse(result2.get("isError"), text2)
        self.assertIsNone(payload2["resume"])
        self.assertIsNone(payload2["page_summary"]["resume"])
        self.assert_page_summary(
            payload2["page_summary"], source="app_book_recommend",
            requested=1, fetched=1, received=1, duplicates=0, unique=1,
            stop_reason="missing_state", partial=True)

    def test_real_app_rank_pages_stop_priority_and_resume(self):
        def page(ids, *, has_more, next_offset, session_id="rank-session"):
            return {
                "rank": {"key": "app_recommend", "group": "male"},
                "category_id": None,
                "books": [{"book_id": book_id, "title": "合成书-" + book_id}
                          for book_id in ids],
                "has_more": has_more,
                "next_offset": next_offset,
                "session_id": session_id,
                "offset": 0,
                "limit": 30,
                "warning": None,
                "categories": [],
            }

        cases = [
            ("exhausted_ignores_next_offset",
             [page(["100001"], has_more=False, next_offset=30)],
             2, "exhausted", False, 1, None, False),
            ("empty_page",
             [page(["100001"], has_more=True, next_offset=30),
              page([], has_more=True, next_offset=60)],
             2, "empty_page", True, 2, None, False),
            ("missing_state",
             [page(["100001"], has_more=True, next_offset=30),
              page(["100002"], has_more=True, next_offset=None)],
             2, "missing_state", True, 2, None, False),
            ("stalled",
             [page(["100001"], has_more=True, next_offset=30),
              page(["100002"], has_more=True, next_offset=0)],
             2, "stalled", True, 2, None, False),
            ("no_new_items",
             [page(["100001"], has_more=True, next_offset=30),
              page(["100001"], has_more=True, next_offset=60)],
             2, "no_new_items", True, 2, None, False),
            ("page_limit",
             [page(["100001"], has_more=True, next_offset=30),
              page(["100002"], has_more=True, next_offset=60)],
             2, "page_limit", False, 2, 60, True),
            ("exhausted_tail",
             [page(["100001"], has_more=True, next_offset=30),
              page(["100002"], has_more=False, next_offset=30)],
             2, "exhausted", False, 2, None, False),
        ]
        for label, responses, pages, stop, partial, call_count, resume_offset, has_more in cases:
            with self.subTest(label=label):
                client = F.FanqieClient(timeout=1.0, retries=1, delay=0.0)
                calls = []

                def fake(rank, **kwargs):
                    calls.append((rank, kwargs))
                    return copy.deepcopy(responses[len(calls) - 1])

                with mock.patch.object(client, "app_rank_books", side_effect=fake):
                    payload = client.app_rank_pages(
                        "app_recommend", pages=pages, limit=30)
                summary = payload["page_summary"]
                self.assertEqual(len(calls), call_count)
                self.assertEqual(summary["stop_reason"], stop)
                self.assertIs(summary["partial"], partial)
                self.assertEqual(summary["pages_fetched"], call_count)
                self.assertIs(payload["has_more"], has_more)
                if resume_offset is None:
                    self.assertIsNone(summary["resume"])
                else:
                    self.assertEqual(summary["resume"]["offset"], resume_offset)
                    self.assertEqual(summary["resume"]["session_id"],
                                     "rank-session")
                # A resumed call (when present) must really advance offset.
                if call_count == 2:
                    self.assertEqual(calls[0][1]["offset"], 0)
                    self.assertEqual(calls[1][1]["offset"], 30)


class RankExportRegressionTests(McpContractBase):
    def test_gift_rank_default_exports_and_resume(self):
        client = F.FanqieClient(timeout=1.0, retries=1, delay=0.0)
        calls = []

        def page(path, params):
            self.assertEqual(path, "/reading/ugc/praise/rank/v1/")
            index = params["page_index"]
            calls.append(index)
            book = {"book_id": str(100001 + index), "book_name": "合成书"}
            return {"data": {"book_list": [{"book": book}], "has_more": index < 2}}

        with mock.patch.object(M, "get_client", return_value=client), \
                mock.patch.object(client, "_app_get", side_effect=page):
            cases = [(0, None), (0, 1), (1, 1), (2, 1), (0, 2)]
            for start, pages in cases:
                with self.subTest(start=start, pages=pages):
                    calls.clear()
                    args = dict(rank="gift_male", page_index=start, offset=7,
                                limit=10, detail="full", include_categories=False,
                                prepare_export=True)
                    if pages is not None:
                        args.update(pages=pages, group="gift")
                    result, data, text = self.call("app_rank", args)
                    self.assertFalse(result.get("isError"), text)
                    end = start + (pages or 1)
                    expected = [str(100001 + i) for i in range(start, end)]
                    summary = data["page_summary"]
                    snap = data["export_snapshot"]
                    self.assertFalse(summary["partial"])
                    self.assertFalse(snap["partial"])
                    self.assertEqual(summary["stop_reason"],
                                     "exhausted" if end == 3 else "page_limit")
                    for fmt in ("json", "csv"):
                        name = f"gift-{start}-{pages}.{fmt}"
                        result, export, text = self.call("export_books", dict(
                            snapshot_id=snap["snapshot_id"], format=fmt, filename=name))
                        self.assertFalse(result.get("isError"), text)
                        with (self.export_dir / name).open(encoding="utf-8-sig", newline="") as f:
                            rows = json.load(f) if fmt == "json" else list(csv.DictReader(f))
                        self.assertEqual([b["book_id"] for b in rows], expected)
                        self.assertEqual(export["rows_written"], len(expected))
                    self.assertEqual(calls, list(range(start, end)))
                    resume = summary["resume"]
                    if end == 3:
                        self.assertIsNone(resume)
                        continue
                    self.assertEqual(resume, dict(rank="gift_male", group="gift",
                                                 page_index=end, offset=7, limit=10,
                                                 detail="full", include_categories=False))
                    result, nxt, text = self.call("app_rank", resume)
                    self.assertFalse(result.get("isError"), text)
                    self.assertEqual(nxt["books"][0]["book_id"], str(100001 + end))
                    self.assertEqual(calls, list(range(start, end + 1)))

    def test_optional_fields_replay_without_nulls(self):
        for tool, args, queue in [
            ("app_rank", dict(rank="app_recommend"), self.client.app_rank_results),
            ("app_category_books", dict(category="1"), self.client.app_category_results),
            ("recommend", dict(source="book", book_id=BOOK_A), self.client.recommend_results),
        ]:
            for token in (None, "", "session-ok", 0):
                with self.subTest(tool=tool, token=token):
                    row = {"book_id": BOOK_A, "title": "测试"}
                    queue.extend([dict(books=[row], has_more=True, next_offset=30,
                                       session_id=token), dict(books=[row], has_more=False)])
                    result, data, text = self.call(tool, dict(args, prepare_export=True))
                    self.assertFalse(result.get("isError"), text)
                    resume = data["page_summary"]["resume"]
                    self.assertNotIn(None, resume.values())
                    self.assertEqual(resume["offset"], 30)
                    if token in (None, ""):
                        self.assertNotIn("session_id", resume)
                    else:
                        self.assertEqual(resume["session_id"], token)
                    result, _, text = self.call(tool, resume)
                    self.assertFalse(result.get("isError"), text)
                    self.assertFalse(queue)

    def test_gift_empty_page_with_more_is_not_a_successful_sample(self):
        self.client.app_rank_results = [dict(rank=dict(group="gift", key="gift_male"),
                                             books=[], has_more=True, page_index=0)]
        result, data, text = self.call("app_rank", dict(rank="gift_male", prepare_export=True))
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(data["page_summary"]["stop_reason"], "empty_page")
        self.assertTrue(data["page_summary"]["partial"])
        self.assertIsNone(data["page_summary"]["resume"])
        self.assertFalse((data.get("export_snapshot") or {}).get("snapshot_id"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
