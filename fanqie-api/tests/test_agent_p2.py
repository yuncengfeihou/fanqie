#!/usr/bin/env python3
"""Deterministic offline MCP contract tests for FQ-AGENT-002 P2.

Run from the project root::

    python -B -X utf8 tests/test_agent_p2.py

The suite is written against the P2 integration contract in SPEC section 5.
It exercises ``book_detail(fields=...)`` and ``batch_book_detail`` through the
MCP boundary with synthetic clients and an isolated in-memory export store.
It also checks the section 5.3 cost fixture.  No test contacts Fanqie, writes
project evidence, or downloads a novel.
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent_exports as AE  # noqa: E402
import detail_projection as DP  # noqa: E402
import fanqie_api as F  # noqa: E402
import fanqie_mcp as M  # noqa: E402


BOOK_A = "7297316760233970688"
BOOK_B = "7350599113370520638"
BOOK_C = "7000000000000000003"
BOOK_D = "7000000000000000004"
BOOK_E = "7000000000000000005"
BOOK_F = "7000000000000000006"
BOOK_G = "7000000000000000007"
BOOK_H = "7000000000000000008"
BOOK_I = "7000000000000000009"
BOOK_J = "7000000000000000010"
TEN_IDS = [BOOK_A, BOOK_B, BOOK_C, BOOK_D, BOOK_E,
           BOOK_F, BOOK_G, BOOK_H, BOOK_I, BOOK_J]
TWELVE_IDS = TEN_IDS + [BOOK_A, BOOK_B]
OBSERVED_AT = "2026-12-25T12:34:56+08:00"

BATCH_KEYS = {
    "source", "observed_at", "requested_count", "unique_count", "ok_count",
    "partial_count", "failed_count", "partial", "items",
}
ITEM_KEYS = {"book_id", "input_indices", "status", "book", "error"}
ORIGINAL_TOOLS = {
    "catalog", "app_rank", "web_rank", "categories",
    "app_category_books", "web_category_books", "recommend", "search",
    "book_detail", "book_comments", "local_bookshelf", "download_book",
    "export_books", "download_job",
}


def make_full_book(book_id: str, **values):
    """A large normalized detail object with an independently identifiable raw."""
    book = {
        "book_id": str(book_id),
        "title": "合成书名-" + str(book_id),
        "book_short_name": "合成短名-" + str(book_id),
        "author": "合成作者-" + str(book_id),
        "author_id": "author-" + str(book_id),
        "category": "合成分类",
        "status": "连载中",
        "creation_status": "1",
        "score": "9.1",
        "abstract": "合成简介，不应进入字段投影或导出。" * 4,
        "word_count": 123456,
        "word_count_text": "123456",
        "read_count": "98765",
        "read_count_text": "9.8万人在读",
        "read_count_all": 1234567,
        "all_bookshelf_count": 76543,
        "chapter_count": 234,
        "created_at": "2024-01-01T00:00:00+08:00",
        "updated_at": "2025-01-01T00:00:00+08:00",
        "updated_at_source": "last_publish_time",
        "last_chapter_update_at": "2024-12-31T23:59:59+08:00",
        "first_online_at": "2024-01-01T00:00:00+08:00",
        "finished_at": None,
        "cover": "https://example.test/synthetic.image",
        "publisher": "合成出版社",
        "isbn": "synthetic-isbn",
        "related_bookids": [BOOK_B],
        "comments_error": "",
        "raw": {
            "book_id": str(book_id),
            "book_name": "合成书名-" + str(book_id),
            "private_marker": "不得泄漏",
        },
    }
    book.update(values)
    return book


def make_raw_detail_payload(book_id: str):
    return {"code": 0, "data": {
        "book_id": book_id,
        "book_name": "合成书名-" + book_id,
        "author": "合成作者-" + book_id,
        "category": "合成分类",
        "creation_status": "1",
        "score": "9.1",
        "word_number": "123456",
        "serial_count": 234,
    }}


def make_raw_summary_payload(book_id: str, score_count=100, comment_count=1000):
    return {"code": 0, "data": {
        "common_list_info": {"total": comment_count, "has_more": False},
        "extra": {
            "score_cnt": score_count,
            "book_info": {"book_id": book_id, "book_name": "合成书名-" + book_id},
        },
    }}


def make_real_client(detail_side_effect=None, summary_side_effect=None):
    """Real FanqieClient with only its HTTP transport replaced by mocks."""
    client = object.__new__(F.FanqieClient)
    client._app_get = mock.Mock(side_effect=detail_side_effect or (
        lambda path, params: make_raw_detail_payload(params["book_id"])))
    client._app_post_json = mock.Mock(side_effect=summary_side_effect or (
        lambda path, body: make_raw_summary_payload(body["group_id"])))
    return client


class FakeClient:
    """Count detail/summary calls while mimicking FanqieClient degradation."""

    def __init__(self, books=None, on_detail=None):
        self.books = books or {}
        self.detail_errors = {}
        self.summary_errors = {}
        self.stats = {}
        self.on_detail = on_detail
        self.detail_calls = []
        self.summary_calls = []

    def total_calls(self):
        return len(self.detail_calls) + len(self.summary_calls)

    def book_detail(self, book_id, include_comment_summary=False):
        self.detail_calls.append((book_id, include_comment_summary))
        if self.on_detail is not None:
            self.on_detail(book_id)
        error = self.detail_errors.get(book_id)
        if error is not None:
            raise error
        book = copy.deepcopy(self.books.get(book_id) or make_full_book(book_id))
        if include_comment_summary:
            self.summary_calls.append(book_id)
            summary_error = self.summary_errors.get(book_id)
            if summary_error is not None:
                book.update({
                    "score_count": None,
                    "comment_count": None,
                    "comments_error": summary_error,
                })
            else:
                book.update(self.stats.get(book_id, {
                    "score_count": 0,
                    "comment_count": 0,
                }))
                book["comments_error"] = ""
        return book


class P2ContractBase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fanqie_p2_mcp_")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.export_dir = self.tmp / "exports"
        self.clock = [1000.0]
        self.store = AE.ExportStore(
            self.export_dir, clock=lambda: self.clock[0])
        self.client = FakeClient({
            book_id: make_full_book(book_id) for book_id in TEN_IDS
        })
        for patcher in (
            mock.patch.object(M, "get_client", return_value=self.client),
            mock.patch.object(M, "get_export_store", return_value=self.store),
            mock.patch.object(M, "_observed_at", return_value=OBSERVED_AT),
            mock.patch.object(DP, "_observed_at", return_value=OBSERVED_AT),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def call(self, name, arguments=None):
        result = M._handle_tools_call({
            "name": name,
            "arguments": {} if arguments is None else arguments,
        })
        text = result["content"][0]["text"]
        try:
            payload = json.loads(text)
        except (TypeError, ValueError):
            payload = None
        return result, payload, text

    def assert_tool_error(self, result, payload, text):
        self.assertTrue(result.get("isError"), text)
        return text

    def assert_parameter_error(self, result, payload, text):
        self.assert_tool_error(result, payload, text)
        self.assertIsNone(payload, text)
        return text

    def assert_aware_timestamp(self, value):
        self.assertIsInstance(value, str)
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        self.assertIsNotNone(parsed.tzinfo)
        self.assertIsNotNone(parsed.utcoffset())

    def assert_batch_shape(self, payload):
        self.assertEqual(set(payload), BATCH_KEYS)
        self.assertEqual(payload["source"], "app_book_detail")
        self.assert_aware_timestamp(payload["observed_at"])
        self.assertEqual(
            payload["unique_count"],
            payload["ok_count"] + payload["partial_count"] + payload["failed_count"],
        )
        self.assertEqual(len(payload["items"]), payload["unique_count"])
        for item in payload["items"]:
            self.assertEqual(set(item), ITEM_KEYS)
            self.assertIn(item["status"], {"ok", "partial", "failed"})


class SchemaAndLegacyTests(P2ContractBase):
    def test_tool_specs_expose_exact_p2_set_and_strict_schemas(self):
        response = M._handle_request({"method": "tools/list", "params": {}})
        tools = response["tools"]
        names = [tool["name"] for tool in tools]
        self.assertEqual(len(names), 20)
        self.assertEqual(set(names), ORIGINAL_TOOLS | {
            "batch_book_detail", "complete_rank", "author_works", "book_topics",
            "community_square", "book_circle",
        })
        self.assertEqual(names[:9], [
            "catalog", "app_rank", "web_rank", "categories",
            "app_category_books", "web_category_books", "recommend",
            "search", "book_detail",
        ])
        by_name = {tool["name"]: tool for tool in tools}

        detail_fields = by_name["book_detail"]["inputSchema"]["properties"].get("fields")
        self.assertIsNotNone(detail_fields)
        self.assertEqual(detail_fields["type"], "array")
        self.assertEqual(detail_fields["minItems"], 1)
        self.assertIs(detail_fields["uniqueItems"], True)
        self.assertEqual(set(detail_fields["items"]["enum"]), set(DP.ALLOWED_FIELDS))
        detail_schema = by_name["book_detail"]["inputSchema"]
        self.assertIs(detail_schema["properties"]["include_comments"]["default"], True)
        self.assertEqual(len(detail_schema["oneOf"]), 2)
        projection_branch, legacy_branch = detail_schema["oneOf"]
        self.assertEqual(projection_branch["required"], ["fields"])
        forbidden = {
            item["required"][0]
            for item in projection_branch["not"]["anyOf"]
        }
        self.assertEqual(forbidden, {
            "include_raw", "include_recommendations", "rec_limit", "rec_offset", "detail",
        })
        self.assertEqual(legacy_branch, {"not": {"required": ["fields"]}})

        batch_schema = by_name["batch_book_detail"]["inputSchema"]
        self.assertEqual(batch_schema["required"], ["book_ids"])
        self.assertIs(batch_schema["additionalProperties"], False)
        ids = batch_schema["properties"]["book_ids"]
        self.assertEqual(ids["type"], "array")
        self.assertEqual(ids["minItems"], 1)
        self.assertEqual(ids["maxItems"], 20)
        self.assertEqual(ids["items"]["type"], "string")
        self.assertEqual(ids["items"]["pattern"], "^[0-9]{6,}$")
        self.assertIsNot(ids.get("uniqueItems"), True)
        fields = batch_schema["properties"]["fields"]
        self.assertEqual(fields["type"], "array")
        self.assertEqual(fields["minItems"], 1)
        self.assertIs(fields["uniqueItems"], True)
        self.assertEqual(set(fields["items"]["enum"]), set(DP.ALLOWED_FIELDS))
        self.assertEqual(batch_schema["properties"]["include_comments"]["type"], "boolean")
        prepare = batch_schema["properties"]["prepare_export"]
        self.assertEqual(prepare["type"], "boolean")
        self.assertIs(prepare["default"], False)
        self.assertIs(by_name["batch_book_detail"]["annotations"]["readOnlyHint"], True)

    def test_legacy_book_detail_without_fields_keeps_existing_behavior(self):
        result, payload, text = self.call("book_detail", {"book_id": BOOK_A})
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload["source"], "app_book_detail")
        self.assertEqual(payload["book"]["book_id"], BOOK_A)
        self.assertEqual(payload["book"]["title"], "合成书名-" + BOOK_A)
        self.assertIn("abstract", payload["book"])
        self.assertNotIn("raw", payload)
        self.assertNotIn("export_snapshot", payload)
        self.assertEqual(self.client.detail_calls, [(BOOK_A, True)])
        self.assertEqual(self.client.summary_calls, [BOOK_A])


class SingleProjectionTests(P2ContractBase):
    def test_projection_matches_legacy_common_values_and_skips_summary(self):
        legacy_result, legacy, legacy_text = self.call(
            "book_detail", {"book_id": BOOK_A})
        self.assertFalse(legacy_result.get("isError"), legacy_text)
        self.client.detail_calls.clear()
        self.client.summary_calls.clear()

        result, payload, text = self.call("book_detail", {
            "book_id": BOOK_A,
            "fields": ["score", "title"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(set(payload), {"source", "book"})
        self.assertEqual(list(payload["book"]), ["book_id", "score", "title"])
        self.assertEqual(payload["book"]["title"], legacy["book"]["title"])
        self.assertEqual(payload["book"]["score"], legacy["book"]["score"])
        self.assertNotIn("abstract", payload["book"])
        self.assertNotIn("raw", payload["book"])
        self.assertEqual(self.client.detail_calls, [(BOOK_A, False)])
        self.assertEqual(self.client.summary_calls, [])

    def test_projection_preserves_explicit_book_id_position(self):
        result, payload, text = self.call("book_detail", {
            "book_id": BOOK_A,
            "fields": ["title", "book_id", "score"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(list(payload["book"]), ["title", "book_id", "score"])

    def test_fields_reject_other_detail_options_before_upstream(self):
        extras = [
            {"include_raw": True}, {"include_recommendations": True},
            {"rec_limit": 5}, {"rec_offset": 0}, {"detail": "brief"},
            {"detail": "full"}, {"prepare_export": True},
        ]
        for extra in extras:
            with self.subTest(extra=extra):
                before = self.client.total_calls()
                result, payload, text = self.call("book_detail", {
                    "book_id": BOOK_A, "fields": ["title"], **extra,
                })
                self.assert_parameter_error(result, payload, text)
                self.assertEqual(self.client.total_calls(), before)

    def test_invalid_fields_and_stat_conflicts_have_zero_upstream_calls(self):
        cases = [
            {"fields": []},
            {"fields": "title"},
            {"fields": ["title", "title"]},
            {"fields": ["book_id", "book_id"]},
            {"fields": ["raw"]},
            {"fields": ["book.title"]},
            {"fields": [1]},
            {"fields": None},
            {"fields": ["title"], "include_comments": None},
            {"fields": ["score_count"], "include_comments": False},
            {"fields": ["comment_count"], "include_comments": False},
        ]
        for extra in cases:
            with self.subTest(extra=extra):
                before = self.client.total_calls()
                result, payload, text = self.call("book_detail", {
                    "book_id": BOOK_A, **extra,
                })
                self.assert_parameter_error(result, payload, text)
                self.assertEqual(self.client.total_calls(), before)

    def test_only_score_with_explicit_true_does_not_request_summary(self):
        result, payload, text = self.call("book_detail", {
            "book_id": BOOK_A, "fields": ["score"], "include_comments": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(list(payload["book"]), ["book_id", "score"])
        self.assertEqual(self.client.detail_calls, [(BOOK_A, False)])
        self.assertEqual(self.client.summary_calls, [])

    def test_only_statistics_request_summary_and_preserve_zero(self):
        self.client.stats[BOOK_A] = {"score_count": 0, "comment_count": 0}
        result, payload, text = self.call("book_detail", {
            "book_id": BOOK_A, "fields": ["score_count", "comment_count"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(list(payload["book"]),
                         ["book_id", "score_count", "comment_count"])
        self.assertEqual(payload["book"]["score_count"], 0)
        self.assertEqual(payload["book"]["comment_count"], 0)
        self.assertEqual(self.client.detail_calls, [(BOOK_A, True)])
        self.assertEqual(self.client.summary_calls, [BOOK_A])

    def test_null_statistics_without_error_are_partial(self):
        self.client.stats[BOOK_A] = {"score_count": None, "comment_count": None}
        result, payload, text = self.call("book_detail", {
            "book_id": BOOK_A, "fields": ["title", "score_count"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload["book"]["title"], "合成书名-" + BOOK_A)
        self.assertIsNone(payload["book"]["score_count"])
        self.assertEqual(payload["warnings"][0]["code"], "comment_summary_error")

        self.client.detail_calls.clear()
        self.client.summary_calls.clear()
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A], "fields": ["title", "score_count"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["partial_count"], 1)
        self.assertEqual(payload["items"][0]["status"], "partial")
        self.assertIsNone(payload["items"][0]["book"]["score_count"])

    def test_statistics_failure_returns_warnings_and_keeps_detail(self):
        self.client.summary_errors[BOOK_A] = RuntimeError("private /summary/path")
        result, payload, text = self.call("book_detail", {
            "book_id": BOOK_A,
            "fields": ["title", "score_count", "comment_count"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(set(payload), {"source", "book", "warnings"})
        self.assertEqual(payload["book"]["title"], "合成书名-" + BOOK_A)
        self.assertIsNone(payload["book"]["score_count"])
        self.assertIsNone(payload["book"]["comment_count"])
        self.assertEqual(len(payload["warnings"]), 1)
        self.assertEqual(payload["warnings"][0]["code"], "comment_summary_error")
        self.assertNotIn("private", json.dumps(payload, ensure_ascii=False))

    def test_missing_ordinary_fields_are_null_and_zero_is_preserved(self):
        self.client.books[BOOK_A] = make_full_book(
            BOOK_A, author="", word_count=0)
        result, payload, text = self.call("book_detail", {
            "book_id": BOOK_A,
            "fields": ["title", "author", "word_count"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assertIsNone(payload["book"]["author"])
        self.assertEqual(payload["book"]["word_count"], 0)
        self.assertEqual(list(payload["book"]),
                         ["book_id", "title", "author", "word_count"])

    def test_wrong_book_and_timeout_are_tool_errors(self):
        for failure in ("wrong_book", "timeout"):
            with self.subTest(failure=failure):
                self.client.detail_calls.clear()
                self.client.summary_calls.clear()
                if failure == "wrong_book":
                    self.client.books[BOOK_A] = make_full_book(BOOK_B)
                else:
                    self.client.books[BOOK_A] = make_full_book(BOOK_A)
                    self.client.detail_errors[BOOK_A] = TimeoutError("timed out")
                result, payload, text = self.call("book_detail", {
                    "book_id": BOOK_A, "fields": ["title"],
                })
                self.assert_parameter_error(result, payload, text)
                self.assertNotIn("参数错误", text)
                self.assertEqual(len(self.client.detail_calls), 1)


class RealClientSummaryTests(P2ContractBase):
    def test_real_client_summary_timeout_keeps_single_detail(self):
        client = make_real_client(
            summary_side_effect=TimeoutError("timed out C:\\private\\summary"))
        with mock.patch.object(M, "get_client", return_value=client):
            result, payload, text = self.call("book_detail", {
                "book_id": BOOK_A,
                "fields": ["title", "score_count", "comment_count"],
            })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(set(payload), {"source", "book", "warnings"})
        self.assertEqual(payload["book"]["book_id"], BOOK_A)
        self.assertEqual(payload["book"]["title"], "合成书名-" + BOOK_A)
        self.assertIsNone(payload["book"]["score_count"])
        self.assertIsNone(payload["book"]["comment_count"])
        self.assertEqual(payload["warnings"][0]["code"], "timeout")
        self.assertNotIn("private", json.dumps(payload, ensure_ascii=False))
        self.assertNotIn("C:", json.dumps(payload, ensure_ascii=False))
        self.assertEqual(client._app_get.call_count, 1)
        self.assertEqual(client._app_post_json.call_count, 1)

    def test_real_client_wrong_book_summary_keeps_single_detail(self):
        client = make_real_client(summary_side_effect=(
            lambda path, body: make_raw_summary_payload(BOOK_B, 111, 222)))
        with mock.patch.object(M, "get_client", return_value=client):
            result, payload, text = self.call("book_detail", {
                "book_id": BOOK_A,
                "fields": ["title", "score_count", "comment_count"],
            })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload["book"]["book_id"], BOOK_A)
        self.assertEqual(payload["book"]["title"], "合成书名-" + BOOK_A)
        self.assertIsNone(payload["book"]["score_count"])
        self.assertIsNone(payload["book"]["comment_count"])
        self.assertEqual(payload["warnings"][0]["code"], "identity_mismatch")
        self.assertEqual(client._app_get.call_count, 1)
        self.assertEqual(client._app_post_json.call_count, 1)

    def test_real_client_wrong_book_summary_is_partial_in_batch(self):
        def summary_side_effect(path, body):
            book_id = body["group_id"]
            if book_id == BOOK_A:
                return make_raw_summary_payload(BOOK_B, 111, 222)
            return make_raw_summary_payload(book_id, 333, 444)

        client = make_real_client(summary_side_effect=summary_side_effect)
        with mock.patch.object(M, "get_client", return_value=client):
            result, payload, text = self.call("batch_book_detail", {
                "book_ids": [BOOK_A, BOOK_B],
                "fields": ["title", "score_count"],
            })
        self.assertFalse(result.get("isError"), text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["ok_count"], 1)
        self.assertEqual(payload["partial_count"], 1)
        self.assertEqual(payload["failed_count"], 0)
        first, second = payload["items"]
        self.assertEqual(first["status"], "partial")
        self.assertEqual(first["book"]["book_id"], BOOK_A)
        self.assertEqual(first["book"]["title"], "合成书名-" + BOOK_A)
        self.assertIsNone(first["book"]["score_count"])
        self.assertEqual(first["error"]["code"], "identity_mismatch")
        self.assertEqual(second["status"], "ok")
        self.assertEqual(second["book"]["book_id"], BOOK_B)
        self.assertEqual(second["book"]["score_count"], 333)
        self.assertEqual(client._app_get.call_count, 2)
        self.assertEqual(client._app_post_json.call_count, 2)


class NewParameterNullTests(P2ContractBase):
    def test_new_query_parameter_null_is_rejected_before_upstream(self):
        cases = [
            ("app_rank", {"rank": "app_recommend", "pages": None}),
            ("app_rank", {"rank": "app_recommend", "prepare_export": None}),
            ("search", {"query": "合成", "pages": None}),
            ("book_comments", {"book_id": BOOK_A, "pages": None}),
            ("recommend", {
                "source": "book", "book_id": BOOK_A, "prepare_export": None,
            }),
        ]
        for name, arguments in cases:
            with self.subTest(name=name, arguments=arguments):
                before = self.client.total_calls()
                result, payload, text = self.call(name, arguments)
                self.assert_parameter_error(result, payload, text)
                self.assertEqual(self.client.total_calls(), before)

    def test_new_task_and_export_null_controls_have_no_side_effects(self):
        manager = mock.Mock()
        store = mock.Mock()
        cases = [
            ("download_job", {"action": "submit", "book_id": BOOK_A, "indent": None}),
            ("download_job", {"action": "submit", "book_id": BOOK_A, "overwrite": None}),
            ("download_job", {"action": "submit", "book_id": BOOK_A, "output_dir": None}),
            ("download_job", {"action": "submit", "book_id": BOOK_A, "start_chapter": None}),
            ("download_job", {"action": "list", "limit": None}),
            ("export_books", {
                "snapshot_id": "synthetic", "format": "json",
                "filename": "synthetic.json", "overwrite": None,
            }),
            ("export_books", {
                "snapshot_id": "synthetic", "format": "json",
                "filename": "synthetic.json", "allow_partial": None,
            }),
        ]
        with mock.patch.object(M, "get_job_manager", return_value=manager), \
                mock.patch.object(M, "get_export_store", return_value=store):
            for name, arguments in cases:
                with self.subTest(name=name, arguments=arguments):
                    result, payload, text = self.call(name, arguments)
                    self.assert_parameter_error(result, payload, text)
        manager.assert_not_called()
        store.assert_not_called()


class BatchProjectionTests(P2ContractBase):
    def test_book_id_count_boundaries(self):
        for ids in ([], [BOOK_A] * 21):
            with self.subTest(count=len(ids)):
                before = self.client.total_calls()
                result, payload, text = self.call("batch_book_detail", {
                    "book_ids": ids, "fields": ["title"],
                })
                self.assert_parameter_error(result, payload, text)
                self.assertEqual(self.client.total_calls(), before)

        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A], "fields": ["title"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["requested_count"], 1)
        self.assertEqual(payload["unique_count"], 1)
        self.assertEqual(payload["ok_count"], 1)

        ids = [str(7100000000000000000 + i) for i in range(20)]
        self.client.books.update({book_id: make_full_book(book_id) for book_id in ids})
        self.client.detail_calls.clear()
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": ids, "fields": ["title"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["requested_count"], 20)
        self.assertEqual(payload["unique_count"], 20)
        self.assertEqual(payload["ok_count"], 20)
        self.assertEqual(len(self.client.detail_calls), 20)
        self.assertEqual(len({call[0] for call in self.client.detail_calls}), 20)
        self.assertEqual(self.client.summary_calls, [])

    def test_invalid_ids_report_index_and_have_zero_upstream_calls(self):
        bad_values = [
            123456, True, None, "", "12345", "12345a", "１２３４５６",
            "١٢٣٤٥٦", " 123456", "123456 ", [], {},
        ]
        for bad in bad_values:
            with self.subTest(bad=bad):
                before = self.client.total_calls()
                result, payload, text = self.call("batch_book_detail", {
                    "book_ids": [BOOK_A, bad], "fields": ["title"],
                })
                self.assert_parameter_error(result, payload, text)
                self.assertIn("book_ids[1]", text)
                self.assertEqual(self.client.total_calls(), before)

    def test_invalid_fields_and_option_conflicts_have_zero_upstream_calls(self):
        cases = [
            {"fields": []},
            {"fields": "title"},
            {"fields": ["title", "title"]},
            {"fields": ["book_id", "book_id"]},
            {"fields": ["raw"]},
            {"fields": ["book.title"]},
            {"fields": [1]},
            {"fields": None},
            {"fields": ["score_count"], "include_comments": False},
            {"include_comments": None},
            {"include_comments": 1},
            {"prepare_export": None},
            {"prepare_export": "true"},
        ]
        for extra in cases:
            with self.subTest(extra=extra):
                before = self.client.total_calls()
                result, payload, text = self.call("batch_book_detail", {
                    "book_ids": [BOOK_A], **extra,
                })
                self.assert_parameter_error(result, payload, text)
                self.assertEqual(self.client.total_calls(), before)

    def test_spec_duplicate_sample_counts_indices_and_statuses(self):
        self.client.summary_errors[BOOK_B] = RuntimeError("summary failed")
        self.client.detail_errors[BOOK_C] = RuntimeError("detail failed")
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A, BOOK_B, BOOK_A, BOOK_C],
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["requested_count"], 4)
        self.assertEqual(payload["unique_count"], 3)
        self.assertEqual(payload["ok_count"], 1)
        self.assertEqual(payload["partial_count"], 1)
        self.assertEqual(payload["failed_count"], 1)
        self.assertIs(payload["partial"], True)
        self.assertEqual([item["status"] for item in payload["items"]],
                         ["ok", "partial", "failed"])
        self.assertEqual([item["input_indices"] for item in payload["items"]],
                         [[0, 2], [1], [3]])
        self.assertEqual([call[0] for call in self.client.detail_calls],
                         [BOOK_A, BOOK_B, BOOK_C])
        self.assertEqual(self.client.summary_calls, [BOOK_A, BOOK_B])
        self.assertEqual(list(payload["items"][0]["book"]),
                         list(DP.DEFAULT_BATCH_FIELDS))
        self.assertIsNone(payload["items"][2]["book"])
        flattened = sorted(index for item in payload["items"]
                           for index in item["input_indices"])
        self.assertEqual(flattened, list(range(4)))

    def test_wrong_book_and_timeout_remain_item_failures(self):
        self.client.books[BOOK_A] = make_full_book(BOOK_B)
        self.client.detail_errors[BOOK_B] = TimeoutError("timed out")
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A, BOOK_B, BOOK_C], "fields": ["title"],
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["ok_count"], 1)
        self.assertEqual(payload["failed_count"], 2)
        self.assertEqual(payload["items"][0]["error"]["code"], "identity_mismatch")
        self.assertEqual(payload["items"][1]["error"]["code"], "timeout")
        self.assertIsNone(payload["items"][0]["book"])
        self.assertIsNone(payload["items"][1]["book"])

    def test_all_failed_is_error_but_keeps_parseable_batch_json_and_no_snapshot(self):
        self.client.detail_errors = {
            BOOK_A: RuntimeError("one"),
            BOOK_B: TimeoutError("two"),
        }
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A, BOOK_B],
            "fields": ["title"],
            "prepare_export": True,
        })
        self.assertTrue(result.get("isError"), text)
        self.assertIsInstance(payload, dict, text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["failed_count"], 2)
        self.assertEqual(payload["ok_count"], 0)
        self.assertEqual(payload["partial_count"], 0)
        self.assertIs(payload["partial"], True)
        self.assertNotIn("export_snapshot", payload)
        self.assertNotIn("export_snapshot_error", payload)
        self.assertTrue(all(item["book"] is None for item in payload["items"]))

    def test_partial_statistics_do_not_make_the_tool_call_an_error(self):
        self.client.summary_errors[BOOK_A] = RuntimeError("summary failed")
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A, BOOK_B],
        })
        self.assertFalse(result.get("isError"), text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["ok_count"], 1)
        self.assertEqual(payload["partial_count"], 1)
        self.assertEqual(payload["failed_count"], 0)
        self.assertIs(payload["partial"], True)
        self.assertIsNone(payload["items"][0]["book"]["score_count"])
        self.assertEqual(payload["items"][1]["book"]["score_count"], 0)

    def test_default_false_drops_stats_and_explicit_true_only_uses_selected_stats(self):
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A], "include_comments": False,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(list(payload["items"][0]["book"]), [
            "book_id", "title", "author", "category", "status", "score",
        ])
        self.assertEqual(self.client.detail_calls, [(BOOK_A, False)])
        self.assertEqual(self.client.summary_calls, [])

        self.client.detail_calls.clear()
        self.client.summary_calls.clear()
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A], "fields": ["title", "score"],
            "include_comments": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(list(payload["items"][0]["book"]),
                         ["book_id", "title", "score"])
        self.assertEqual(self.client.detail_calls, [(BOOK_A, False)])
        self.assertEqual(self.client.summary_calls, [])

    def test_mcp_batch_budget_exhaustion_starts_no_details_and_keeps_json(self):
        ticks = iter([0.0, 1_000_000_000.0, 1_000_000_000.0, 1_000_000_000.0])
        with mock.patch.object(M.time, "monotonic", side_effect=lambda: next(ticks)):
            result, payload, text = self.call("batch_book_detail", {
                "book_ids": [BOOK_A, BOOK_B], "fields": ["title"],
            })
        self.assertTrue(result.get("isError"), text)
        self.assertIsInstance(payload, dict, text)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["failed_count"], 2)
        self.assertEqual([item["error"]["code"] for item in payload["items"]],
                         ["budget_exhausted", "budget_exhausted"])
        self.assertEqual(self.client.detail_calls, [])
        self.assertEqual(self.client.summary_calls, [])

    def test_budget_exhaustion_marks_every_unstarted_item(self):
        clock = [0.0]

        def expire_after_first(_book_id):
            clock[0] = 10.0

        client = FakeClient(on_detail=expire_after_first)
        with mock.patch.object(DP.time, "monotonic", side_effect=lambda: clock[0]):
            payload = DP.batch(
                client, [BOOK_A, BOOK_B, BOOK_C],
                fields=["title"], deadline=5.0)
        self.assert_batch_shape(payload)
        self.assertEqual(payload["ok_count"], 1)
        self.assertEqual(payload["failed_count"], 2)
        self.assertEqual([item["status"] for item in payload["items"]],
                         ["ok", "failed", "failed"])
        self.assertEqual([item["error"]["code"] for item in payload["items"][1:]],
                         ["budget_exhausted", "budget_exhausted"])
        self.assertEqual([item["input_indices"] for item in payload["items"]],
                         [[0], [1], [2]])
        self.assertEqual(client.detail_calls, [(BOOK_A, False)])


class ExportSnapshotTests(P2ContractBase):
    def test_batch_snapshot_uses_batch_observed_at(self):
        batch_time = "2026-12-25T12:00:00+08:00"
        later_time = "2026-12-25T12:00:07+08:00"
        with mock.patch.object(DP, "_observed_at", return_value=batch_time), \
                mock.patch.object(M, "_observed_at", return_value=later_time):
            result, payload, text = self.call("batch_book_detail", {
                "book_ids": [BOOK_A], "fields": ["title"],
                "prepare_export": True,
            })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(payload["observed_at"], batch_time)
        self.assertEqual(payload["export_snapshot"]["observed_at"], batch_time)

    def test_projection_snapshot_export_does_not_restore_unselected_fields(self):
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A, BOOK_B, BOOK_A],
            "fields": ["title", "score"],
            "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        snapshot = payload["export_snapshot"]
        self.assertEqual(snapshot["rows"], 2)
        self.assertEqual(snapshot["row_count"], 2)
        self.assertIs(snapshot["partial"], False)
        self.assertEqual(snapshot["source"], "app_book_detail")
        self.assertEqual(snapshot["observed_at"], OBSERVED_AT)

        before = self.client.total_calls()
        result, receipt, text = self.call("export_books", {
            "snapshot_id": snapshot["snapshot_id"],
            "format": "json",
            "filename": "p2-projection.json",
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(receipt["rows_written"], 2)
        self.assertEqual(self.client.total_calls(), before)
        rows = json.loads((self.export_dir / "p2-projection.json").read_text(encoding="utf-8"))
        self.assertEqual([row["book_id"] for row in rows], [BOOK_A, BOOK_B])
        for row in rows:
            self.assertEqual(set(row), set(AE.EXPORT_COLUMNS))
            self.assertEqual(row["title"], "合成书名-" + row["book_id"])
            self.assertEqual(row["score"], "9.1")
            self.assertIsNone(row["author"])
            self.assertIsNone(row["word_count"])
            self.assertIsNone(row["score_count"])
            self.assertNotIn("abstract", row)
            self.assertNotIn("raw", row)

    def test_partial_snapshot_requires_allow_and_reports_item_counts(self):
        self.client.summary_errors[BOOK_A] = RuntimeError("summary failed")
        self.client.detail_errors[BOOK_C] = RuntimeError("detail failed")
        result, payload, text = self.call("batch_book_detail", {
            "book_ids": [BOOK_A, BOOK_B, BOOK_C],
            "prepare_export": True,
        })
        self.assertFalse(result.get("isError"), text)
        snapshot = payload["export_snapshot"]
        self.assertIs(snapshot["partial"], True)
        self.assertEqual(snapshot["rows"], 2)
        self.assertEqual(snapshot["failed_items"], 1)
        self.assertEqual(snapshot["partial_items"], 1)

        result, rejected, text = self.call("export_books", {
            "snapshot_id": snapshot["snapshot_id"],
            "format": "json",
            "filename": "p2-partial.json",
        })
        self.assert_parameter_error(result, rejected, text)
        self.assertFalse((self.export_dir / "p2-partial.json").exists())

        before = self.client.total_calls()
        result, receipt, text = self.call("export_books", {
            "snapshot_id": snapshot["snapshot_id"],
            "format": "json",
            "filename": "p2-partial.json",
            "allow_partial": True,
        })
        self.assertFalse(result.get("isError"), text)
        self.assertEqual(receipt["rows_written"], 2)
        self.assertEqual(receipt["failed_items"], 1)
        self.assertEqual(receipt["partial_items"], 1)
        self.assertIs(receipt["partial"], True)
        self.assertEqual(self.client.total_calls(), before)
        rows = json.loads((self.export_dir / "p2-partial.json").read_text(encoding="utf-8"))
        self.assertIsNone(rows[0]["score_count"])
        self.assertIsNone(rows[0]["comment_count"])
        self.assertEqual(rows[1]["score_count"], 0)
        self.assertEqual(rows[1]["comment_count"], 0)


class CostContractTests(P2ContractBase):
    def test_section_5_3_fixed_fixture_counts_bytes_and_common_values(self):
        client = make_real_client()

        def counts():
            detail = client._app_get.call_count
            summary = client._app_post_json.call_count
            return {
                "logical_detail": detail,
                "logical_summary": summary,
                "transport_attempts": detail + summary,
                "retries": 0,
                "errors": 0,
            }

        with mock.patch.object(M, "get_client", return_value=client):
            individual_texts = []
            for book_id in TWELVE_IDS:
                result, payload, text = self.call("book_detail", {"book_id": book_id})
                self.assertFalse(result.get("isError"), text)
                individual_texts.append(text)
            individual_counts = counts()
            individual_bytes = sum(len(text.encode("utf-8")) for text in individual_texts)
            individual_by_id = {
                json.loads(text)["book"]["book_id"]: json.loads(text)["book"]
                for text in individual_texts
            }

            client._app_get.reset_mock()
            client._app_post_json.reset_mock()
            result, default_batch, default_text = self.call("batch_book_detail", {
                "book_ids": TWELVE_IDS,
            })
            self.assertFalse(result.get("isError"), default_text)
            self.assert_batch_shape(default_batch)
            default_counts = counts()
            default_bytes = len(default_text.encode("utf-8"))
            default_by_id = {
                item["book_id"]: item["book"] for item in default_batch["items"]
            }

            client._app_get.reset_mock()
            client._app_post_json.reset_mock()
            result, compact_batch, compact_text = self.call("batch_book_detail", {
                "book_ids": TWELVE_IDS,
                "fields": ["title", "score"],
            })
            self.assertFalse(result.get("isError"), compact_text)
            self.assert_batch_shape(compact_batch)
            compact_counts = counts()
            compact_bytes = len(compact_text.encode("utf-8"))
            compact_by_id = {
                item["book_id"]: item["book"] for item in compact_batch["items"]
            }

        self.assertLess(compact_bytes, default_bytes)
        self.assertLess(default_bytes, individual_bytes)
        self.assertEqual(set(individual_by_id), set(TEN_IDS))
        self.assertEqual(set(default_by_id), set(TEN_IDS))
        self.assertEqual(set(compact_by_id), set(TEN_IDS))
        common_fields_equal = True
        for book_id in TEN_IDS:
            common_fields_equal = common_fields_equal and all((
                default_by_id[book_id]["title"] == individual_by_id[book_id]["title"],
                default_by_id[book_id]["score"] == individual_by_id[book_id]["score"],
                compact_by_id[book_id]["title"] == individual_by_id[book_id]["title"],
                compact_by_id[book_id]["score"] == individual_by_id[book_id]["score"],
            ))
        self.assertTrue(common_fields_equal)

        cost = {
            "individual": {
                "mcp_calls": 12,
                **individual_counts,
                "utf8_bytes": individual_bytes,
            },
            "default_batch": {
                "mcp_calls": 1,
                **default_counts,
                "utf8_bytes": default_bytes,
            },
            "compact_batch": {
                "mcp_calls": 1,
                **compact_counts,
                "utf8_bytes": compact_bytes,
            },
            "common_fields_equal": common_fields_equal,
        }
        print("[COST] " + json.dumps(cost, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
