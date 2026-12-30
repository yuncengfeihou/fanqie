#!/usr/bin/env python3
"""P2 详情投影离线单元测试。

运行：python -B -X utf8 tests/test_detail_projection_unit.py
所有客户端均为内存替身，不联网、不写业务文件。
"""
from __future__ import annotations

import copy
import sys
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import detail_projection as DP  # noqa: E402


def make_book(book_id, **overrides):
    book = {
        "book_id": book_id,
        "title": "书名-" + book_id,
        "author": "作者-" + book_id,
        "category": "测试分类",
        "status": "连载中",
        "score": "9.1",
        "word_count": 0,
        "word_count_text": "0",
        "read_count": "0",
        "read_count_text": "0",
        "read_count_all": 0,
        "all_bookshelf_count": 0,
        "chapter_count": 0,
        "created_at": "2024-01-01T00:00:00+08:00",
        "updated_at": "2024-02-01T00:00:00+08:00",
        "updated_at_source": "last_publish_time",
        "last_chapter_update_at": "2024-01-31T00:00:00+08:00",
        "first_online_at": "2024-01-01T00:00:00+08:00",
        "finished_at": None,
        "abstract": "不得泄漏的简介",
        "raw": {"book_id": book_id, "book_name": "书名-" + book_id},
    }
    book.update(overrides)
    return book


class FakeClient:
    """兼容 FanqieClient.book_detail 的可计数替身。"""

    def __init__(self, books=None, detail_errors=None, summary_errors=None,
                 on_detail=None):
        self.books = books or {}
        self.detail_errors = detail_errors or {}
        self.summary_errors = summary_errors or {}
        self.on_detail = on_detail
        self.detail_calls = []
        self.summary_calls = []

    def book_detail(self, book_id, include_comment_summary=False):
        self.detail_calls.append((book_id, include_comment_summary))
        if self.on_detail is not None:
            self.on_detail(book_id)
        error = self.detail_errors.get(book_id)
        if error is not None:
            raise error
        book = copy.deepcopy(self.books.get(book_id, make_book(book_id)))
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
                book.update({
                    "score_count": 0,
                    "comment_count": 0,
                    "comments_error": "",
                })
        return book


class FieldContractTests(unittest.TestCase):
    def test_constants_match_spec_table(self):
        self.assertEqual(DP.DEFAULT_BATCH_FIELDS, (
            "book_id", "title", "author", "category", "status", "score",
            "score_count", "comment_count",
        ))
        expected = set(DP.DEFAULT_BATCH_FIELDS) | {
            "word_count", "word_count_text", "read_count", "read_count_text",
            "read_count_all", "all_bookshelf_count", "chapter_count",
            "created_at", "updated_at", "updated_at_source",
            "last_chapter_update_at", "first_online_at", "finished_at",
        }
        self.assertEqual(set(DP.ALLOWED_FIELDS), expected)
        self.assertEqual(len(expected), 21)

    def test_validate_book_ids_boundaries(self):
        for value in ([], ["100001"] * 21):
            with self.subTest(count=len(value)):
                with self.assertRaises(ValueError):
                    DP.validate_book_ids(value)
        one, one_map = DP.validate_book_ids(["100001"])
        self.assertEqual(one, ["100001"])
        self.assertEqual(one_map, {"100001": [0]})
        ids = [str(100000 + i) for i in range(20)]
        unique, index_map = DP.validate_book_ids(ids)
        self.assertEqual(unique, ids)
        self.assertEqual(list(index_map.values()), [[i] for i in range(20)])

    def test_validate_book_ids_rejects_non_arrays(self):
        for value in (None, "100001", ("100001",), {"100001": 1}, True, 1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    DP.validate_book_ids(value)

    def test_validate_book_ids_rejects_bad_items_with_index(self):
        bad_values = [
            100001, True, None, "", "12345", "12345a", "１２３４５６",
            "١٢٣٤٥٦", " 123456", "123456 ", "123\n456", [], {},
        ]
        for bad in bad_values:
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, r"book_ids\[1\]"):
                    DP.validate_book_ids(["100001", bad])

    def test_validate_book_ids_dedupes_and_preserves_first_indices(self):
        unique, index_map = DP.validate_book_ids([
            "100001", "100002", "100001", "100003", "100002",
        ])
        self.assertEqual(unique, ["100001", "100002", "100003"])
        self.assertEqual(index_map, {
            "100001": [0, 2], "100002": [1, 4], "100003": [3],
        })

    def test_validate_fields_default_order_and_book_id(self):
        self.assertEqual(
            DP.validate_fields(None, default=True), list(DP.DEFAULT_BATCH_FIELDS))
        self.assertEqual(
            DP.validate_fields(["score", "title"]),
            ["book_id", "score", "title"])
        self.assertEqual(
            DP.validate_fields(["title", "book_id", "score"]),
            ["title", "book_id", "score"])
        all_selected = DP.validate_fields(list(DP.ALLOWED_FIELDS))
        self.assertEqual(set(all_selected), set(DP.ALLOWED_FIELDS))
        self.assertEqual(len(all_selected), 21)

    def test_validate_fields_rejects_invalid_values(self):
        invalid = [
            None, [], "title", ("title",), [""], [1], [None], [True],
            ["unknown"], ["raw"], ["book.title"], ["title", "title"],
            ["book_id", "book_id"],
        ]
        for fields in invalid:
            with self.subTest(fields=fields):
                with self.assertRaises(ValueError):
                    DP.validate_fields(fields)

    def test_project_book_missing_zero_order_and_no_leak(self):
        source = {
            "book_id": "100001", "title": "标题", "score": 0,
            "author": "", "word_count": 0, "abstract": "秘密",
            "raw": {"book_id": "100001", "token": "秘密"},
        }
        before = copy.deepcopy(source)
        projected = DP.project_book(source, ["score", "title", "author", "word_count"])
        self.assertEqual(list(projected), ["book_id", "score", "title", "author", "word_count"])
        self.assertEqual(projected, {
            "book_id": "100001", "score": 0, "title": "标题",
            "author": None, "word_count": 0,
        })
        self.assertNotIn("abstract", projected)
        self.assertNotIn("raw", projected)
        self.assertEqual(source, before)


class FetchOneTests(unittest.TestCase):
    def test_score_only_never_requests_summary(self):
        for include_comments in (None, True):
            with self.subTest(include_comments=include_comments):
                client = FakeClient({"100001": make_book("100001")})
                item = DP.fetch_one(
                    client, "100001", ["score"],
                    include_comments=include_comments)
                self.assertEqual(item["status"], "ok")
                self.assertEqual(client.detail_calls, [("100001", False)])
                self.assertEqual(client.summary_calls, [])
                self.assertEqual(list(item["book"]), ["book_id", "score"])

    def test_statistics_request_summary_once(self):
        for fields in (["score_count"], ["comment_count"],
                       ["score_count", "comment_count"]):
            with self.subTest(fields=fields):
                client = FakeClient({"100001": make_book("100001")})
                item = DP.fetch_one(client, "100001", fields)
                self.assertEqual(item["status"], "ok")
                self.assertEqual(client.detail_calls, [("100001", True)])
                self.assertEqual(client.summary_calls, ["100001"])
                self.assertEqual(list(item["book"]), ["book_id"] + fields)
                for field in fields:
                    self.assertEqual(item["book"][field], 0)

    def test_explicit_false_conflict_is_rejected_before_network(self):
        for fields in (["score_count"], ["comment_count"],
                       ["score_count", "comment_count"]):
            with self.subTest(fields=fields):
                client = FakeClient()
                with self.assertRaises(ValueError):
                    DP.fetch_one(client, "100001", fields, include_comments=False)
                self.assertEqual(client.detail_calls, [])

    def test_invalid_options_are_rejected_before_network(self):
        for kwargs in (
            {"include_comments": 0}, {"include_comments": 1},
            {"include_comments": "true"}, {"detail": "raw"},
            {"deadline": float("nan")}, {"deadline": True},
        ):
            with self.subTest(kwargs=kwargs):
                client = FakeClient()
                with self.assertRaises(ValueError):
                    DP.fetch_one(client, "100001", ["title"], **kwargs)
                self.assertEqual(client.detail_calls, [])

    def test_statistics_failure_is_partial_and_preserves_detail(self):
        client = FakeClient(
            {"100001": make_book("100001")},
            summary_errors={"100001": RuntimeError("secret /private/path")},
        )
        item = DP.fetch_one(client, "100001", ["title", "score_count", "comment_count"])
        self.assertEqual(item["status"], "partial")
        self.assertEqual(item["book"]["title"], "书名-100001")
        self.assertIsNone(item["book"]["score_count"])
        self.assertIsNone(item["book"]["comment_count"])
        self.assertEqual(item["error"]["code"], "comment_summary_error")
        self.assertNotIn("secret", item["error"]["message"])
        self.assertNotIn("/private", item["error"]["message"])

    def test_statistics_timeout_is_partial(self):
        client = FakeClient(
            {"100001": make_book("100001")},
            summary_errors={"100001": TimeoutError("timed out")},
        )
        item = DP.fetch_one(client, "100001", ["score_count"])
        self.assertEqual(item["status"], "partial")
        self.assertEqual(item["error"]["code"], "timeout")
        self.assertIsNone(item["book"]["score_count"])

    def test_missing_selected_statistics_without_error_is_partial(self):
        class MissingStatsClient:
            def __init__(self):
                self.calls = []

            def book_detail(self, book_id, include_comment_summary=False):
                self.calls.append((book_id, include_comment_summary))
                return {"book_id": book_id, "title": "标题"}

        client = MissingStatsClient()
        item = DP.fetch_one(client, "100001", ["score_count"])
        self.assertEqual(item["status"], "partial")
        self.assertEqual(item["error"]["code"], "comment_summary_error")
        self.assertIsNone(item["book"]["score_count"])

    def test_detail_failure_is_failed(self):
        client = FakeClient(detail_errors={"100001": RuntimeError("upstream broke")})
        item = DP.fetch_one(client, "100001", ["title"])
        self.assertEqual(item["status"], "failed")
        self.assertIsNone(item["book"])
        self.assertEqual(item["error"]["code"], "upstream_error")
        self.assertEqual(item["input_indices"], [])

    def test_detail_timeout_is_failed(self):
        client = FakeClient(detail_errors={"100001": TimeoutError("timed out")})
        item = DP.fetch_one(client, "100001", ["title"])
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["error"]["code"], "timeout")
        self.assertIsNone(item["book"])

    def test_identity_exception_is_classified_without_echoing_message(self):
        class IdentityMismatchError(RuntimeError):
            pass

        client = FakeClient(detail_errors={
            "100001": IdentityMismatchError("private mismatch detail"),
        })
        item = DP.fetch_one(client, "100001", ["title"])
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["error"]["code"], "identity_mismatch")
        self.assertNotIn("private", item["error"]["message"])

    def test_wrong_book_is_not_attributed_to_requested_id(self):
        client = FakeClient({"100001": make_book("999999")})
        item = DP.fetch_one(client, "100001", ["title", "score_count"])
        self.assertEqual(item["book_id"], "100001")
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["error"]["code"], "identity_mismatch")
        self.assertIsNone(item["book"])
        self.assertEqual(len(client.detail_calls), 1)

    def test_request_id_fallback_is_not_independent_identity_evidence(self):
        class FallbackClient:
            def book_detail(self, book_id, include_comment_summary=False):
                return {"book_id": book_id, "title": "回填标题", "raw": {}}

        item = DP.fetch_one(FallbackClient(), "100001", ["title"])
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["error"]["code"], "identity_mismatch")

    def test_raw_identity_mismatch_is_rejected(self):
        client = FakeClient({
            "100001": make_book("100001", raw={"book_id": "999999"}),
        })
        item = DP.fetch_one(client, "100001", ["title"])
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["error"]["code"], "identity_mismatch")

    def test_explicit_raw_book_id_takes_precedence_over_unrelated_id(self):
        client = FakeClient({
            "100001": make_book(
                "100001", raw={"book_id": "100001", "id": "internal-row-id"}),
        })
        item = DP.fetch_one(client, "100001", ["title"])
        self.assertEqual(item["status"], "ok")

    def test_missing_ordinary_fields_are_ok_and_zero_is_preserved(self):
        client = FakeClient({
            "100001": make_book("100001", author="", word_count=0),
        })
        item = DP.fetch_one(
            client, "100001", ["title", "author", "word_count", "chapter_count"])
        self.assertEqual(item["status"], "ok")
        self.assertIsNone(item["book"]["author"])
        self.assertEqual(item["book"]["word_count"], 0)
        self.assertEqual(item["book"]["chapter_count"], 0)

    def test_expired_deadline_does_not_start_detail(self):
        client = FakeClient()
        item = DP.fetch_one(
            client, "100001", ["title"], deadline=time.monotonic() - 1)
        self.assertEqual(item["status"], "failed")
        self.assertEqual(item["error"]["code"], "budget_exhausted")
        self.assertEqual(client.detail_calls, [])

    def test_projection_order_has_no_extra_fields(self):
        client = FakeClient({"100001": make_book("100001")})
        item = DP.fetch_one(client, "100001", ["score", "title"])
        self.assertEqual(list(item["book"]), ["book_id", "score", "title"])
        self.assertNotIn("abstract", item["book"])
        self.assertNotIn("raw", item["book"])


class BatchTests(unittest.TestCase):
    def test_spec_duplicate_sample_counts_indices_and_statuses(self):
        books = {
            "100001": make_book("100001"),
            "100002": make_book("100002"),
        }
        client = FakeClient(
            books,
            detail_errors={"100003": RuntimeError("detail failed")},
            summary_errors={"100002": RuntimeError("summary failed")},
        )
        result = DP.batch(client, ["100001", "100002", "100001", "100003"])
        self.assertEqual(result["source"], "app_book_detail")
        self.assertEqual(result["requested_count"], 4)
        self.assertEqual(result["unique_count"], 3)
        self.assertEqual(result["ok_count"], 1)
        self.assertEqual(result["partial_count"], 1)
        self.assertEqual(result["failed_count"], 1)
        self.assertTrue(result["partial"])
        self.assertEqual([item["status"] for item in result["items"]],
                         ["ok", "partial", "failed"])
        self.assertEqual([item["input_indices"] for item in result["items"]],
                         [[0, 2], [1], [3]])
        self.assertEqual([call[0] for call in client.detail_calls],
                         ["100001", "100002", "100003"])
        self.assertEqual(client.summary_calls, ["100001", "100002"])
        flattened = sorted(index for item in result["items"]
                           for index in item["input_indices"])
        self.assertEqual(flattened, list(range(4)))

    def test_default_fields_with_explicit_false_drop_statistics(self):
        client = FakeClient({"100001": make_book("100001")})
        result = DP.batch(client, ["100001"], include_comments=False)
        item = result["items"][0]
        self.assertEqual(item["status"], "ok")
        self.assertEqual(list(item["book"]), [
            "book_id", "title", "author", "category", "status", "score",
        ])
        self.assertEqual(client.detail_calls, [("100001", False)])
        self.assertEqual(client.summary_calls, [])

    def test_explicit_true_only_requests_selected_statistics(self):
        client = FakeClient({"100001": make_book("100001")})
        result = DP.batch(
            client, ["100001"], fields=["title", "score"],
            include_comments=True)
        self.assertEqual(result["items"][0]["status"], "ok")
        self.assertEqual(client.detail_calls, [("100001", False)])
        self.assertEqual(client.summary_calls, [])

    def test_explicit_false_conflict_has_zero_network(self):
        client = FakeClient()
        with self.assertRaises(ValueError):
            DP.batch(client, ["100001"], fields=["score_count"],
                     include_comments=False)
        self.assertEqual(client.detail_calls, [])

    def test_invalid_batch_input_has_zero_network(self):
        cases = [
            {"book_ids": []},
            {"book_ids": ["100001"] * 21},
            {"book_ids": ["100001", 100002]},
            {"book_ids": ["100001"], "fields": []},
            {"book_ids": ["100001"], "fields": ["title", "title"]},
            {"book_ids": ["100001"], "fields": ["raw"]},
            {"book_ids": ["100001"], "include_comments": 1},
            {"book_ids": ["100001"], "deadline": float("inf")},
            {"book_ids": ["100001"], "deadline": "soon"},
        ]
        for case in cases:
            with self.subTest(case=case):
                client = FakeClient()
                with self.assertRaises(ValueError):
                    DP.batch(client, **case)
                self.assertEqual(client.detail_calls, [])

    def test_budget_exhaustion_keeps_every_unstarted_item(self):
        clock = [0.0]

        def expire_after_first(_book_id):
            clock[0] = 10.0

        client = FakeClient(on_detail=expire_after_first)
        with mock.patch.object(DP.time, "monotonic", side_effect=lambda: clock[0]):
            result = DP.batch(
                client, ["100001", "100002", "100003"],
                fields=["title"], deadline=5.0)
        self.assertEqual(result["ok_count"], 1)
        self.assertEqual(result["failed_count"], 2)
        self.assertEqual(result["partial_count"], 0)
        self.assertEqual([item["status"] for item in result["items"]],
                         ["ok", "failed", "failed"])
        self.assertEqual([item["error"]["code"] for item in result["items"][1:]],
                         ["budget_exhausted", "budget_exhausted"])
        self.assertEqual([item["input_indices"] for item in result["items"]],
                         [[0], [1], [2]])
        self.assertEqual(client.detail_calls, [("100001", False)])

    def test_all_failed_keeps_items_and_leaves_iserror_to_caller(self):
        client = FakeClient(detail_errors={
            "100001": RuntimeError("one"),
            "100002": TimeoutError("two"),
        })
        result = DP.batch(client, ["100001", "100002"], fields=["title"])
        self.assertEqual(result["unique_count"], 2)
        self.assertEqual(result["ok_count"], 0)
        self.assertEqual(result["partial_count"], 0)
        self.assertEqual(result["failed_count"], 2)
        self.assertTrue(result["partial"])
        self.assertNotIn("isError", result)
        self.assertTrue(all(item["book"] is None for item in result["items"]))
        self.assertEqual([item["error"]["code"] for item in result["items"]],
                         ["upstream_error", "timeout"])

    def test_partial_statistics_does_not_erase_other_books(self):
        client = FakeClient(
            {"100001": make_book("100001"), "100002": make_book("100002")},
            summary_errors={"100001": RuntimeError("summary failed")},
        )
        result = DP.batch(client, ["100001", "100002"])
        self.assertEqual(result["ok_count"], 1)
        self.assertEqual(result["partial_count"], 1)
        self.assertEqual(result["failed_count"], 0)
        self.assertTrue(result["partial"])
        self.assertEqual(result["items"][0]["book"]["title"], "书名-100001")
        self.assertIsNone(result["items"][0]["book"]["score_count"])
        self.assertEqual(result["items"][1]["book"]["score_count"], 0)

    def test_twenty_unique_books_make_one_detail_call_each(self):
        ids = [str(100000 + i) for i in range(20)]
        client = FakeClient({book_id: make_book(book_id) for book_id in ids})
        result = DP.batch(client, ids, fields=["title", "score"])
        self.assertEqual(result["requested_count"], 20)
        self.assertEqual(result["unique_count"], 20)
        self.assertEqual(result["ok_count"], 20)
        self.assertEqual(len(client.detail_calls), 20)
        self.assertEqual(len({call[0] for call in client.detail_calls}), 20)
        self.assertEqual(client.summary_calls, [])

    def test_observed_at_is_timezone_aware(self):
        client = FakeClient({"100001": make_book("100001")})
        result = DP.batch(client, ["100001"], fields=["title"])
        observed = datetime.fromisoformat(result["observed_at"])
        self.assertIsNotNone(observed.tzinfo)
        self.assertEqual(observed.utcoffset(), timedelta(hours=8))


if __name__ == "__main__":
    unittest.main(verbosity=2)
