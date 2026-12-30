#!/usr/bin/env python3
"""Unit tests for agent_exports.py (FQ-AGENT-002 section 3).

Run from anywhere:
    python -B -X utf8 tests/test_agent_exports_unit.py

Every filesystem test uses an isolated temporary directory.  Network access is
neither imported nor performed.
"""
from __future__ import annotations

import copy
import csv
import errno
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent_exports as AE  # noqa: E402


OBSERVED_AT = "2026-12-25T12:00:00+08:00"
LONG_BOOK_ID = "7297316760233970688"
LEADING_ZERO_ID = "0001234567890123456"


def make_row(book_id: str = LONG_BOOK_ID, **values):
    row = {"book_id": book_id, "title": "示例书名"}
    row.update(values)
    return row


class ExportStoreTests(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fanqie_export_unit_")
        self.tmp = Path(self._tmp.name)
        self.export_dir = self.tmp / "exports"
        self.store = AE.ExportStore(self.export_dir)

    def tearDown(self):
        self._tmp.cleanup()

    def _snapshot(self, rows, **kwargs):
        snapshot, error = self.store.create_snapshot(
            "app_rank", OBSERVED_AT, rows, **kwargs
        )
        self.assertIsNone(error, error)
        self.assertIsInstance(snapshot, dict)
        return snapshot

    def _export(self, snapshot_id, format_name, filename, **kwargs):
        return self.store.export_books(
            snapshot_id, format_name, filename, **kwargs
        )

    def test_json_csv_round_trip_fixed_columns_and_formula_guard(self):
        rows = [
            make_row(
                title="中文,标题\n第二行\"引号\"",
                author="作者/甲",
                category="都市",
                status="连载中",
                rank=0,
                score=0,
                score_count=0,
                comment_count=0,
                word_count=0,
                word_count_text="0",
                read_count="0",
                read_count_text="0",
                read_count_all=0,
                all_bookshelf_count=0,
                chapter_count=0,
                updated_at="2026-12-25T00:00:00+08:00",
                source="=forged-source",
                observed_at="forged-time",
                abstract="禁止简介标记",
                chapters=["禁止章节标记"],
                comments=["禁止书评标记"],
                raw={"token": "禁止令牌标记"},
                local_path="禁止路径标记",
            ),
            make_row(
                LEADING_ZERO_ID,
                title="=1+1",
                author="+cmd",
                category="-2",
                status="@SUM(A1:A2)",
                rank="  =3",
                score="\t=4",
                score_count="\r=5",
                comment_count="\n=6",
                word_count=None,
                word_count_text="",
            ),
        ]
        snapshot = self._snapshot(rows)
        self.assertFalse(self.export_dir.exists(), "快照创建不得写文件或目录")

        json_receipt = self._export(snapshot["snapshot_id"], "json", "books.json")
        json_path = self.export_dir / "books.json"
        json_raw = json_path.read_bytes()
        self.assertFalse(json_raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(json_receipt["bytes"], len(json_raw))
        self.assertEqual(json_receipt["rows_written"], 2)
        self.assertEqual(json_receipt["escaped_cells"], 0)
        parsed = json.loads(json_raw.decode("utf-8"))
        self.assertEqual(len(parsed), 2)
        for item in parsed:
            self.assertEqual(list(item.keys()), list(AE.EXPORT_COLUMNS))
            self.assertIsInstance(item["book_id"], str)
            self.assertEqual(item["source"], "app_rank")
            self.assertEqual(item["observed_at"], OBSERVED_AT)
        self.assertEqual(parsed[0]["title"], rows[0]["title"])
        self.assertEqual(parsed[0]["score"], 0)
        self.assertIsNone(parsed[1]["word_count"])
        self.assertIsNone(parsed[1]["word_count_text"])
        self.assertEqual(parsed[1]["book_id"], LEADING_ZERO_ID)
        for forbidden in ("禁止简介标记", "禁止章节标记", "禁止书评标记", "禁止令牌标记", "禁止路径标记"):
            self.assertNotIn(forbidden, json_raw.decode("utf-8"))

        csv_receipt = self._export(snapshot["snapshot_id"], "csv", "books.csv")
        csv_path = self.export_dir / "books.csv"
        csv_raw = csv_path.read_bytes()
        self.assertTrue(csv_raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(csv_receipt["bytes"], len(csv_raw))
        self.assertEqual(csv_receipt["rows_written"], 2)
        self.assertEqual(csv_receipt["escaped_cells"], 8)
        self.assertIn(b"\r\n", csv_raw)
        reader = csv.reader(io.StringIO(csv_raw.decode("utf-8-sig"), newline=""))
        table = list(reader)
        self.assertEqual(table[0], list(AE.EXPORT_COLUMNS))
        self.assertEqual(len(table), 3)
        self.assertEqual(table[1][2], LONG_BOOK_ID)
        self.assertEqual(table[1][3], rows[0]["title"])
        self.assertEqual(table[2][2], LEADING_ZERO_ID)
        self.assertEqual(table[2][3], "'=1+1")
        self.assertEqual(table[2][4], "'+cmd")
        self.assertEqual(table[2][5], "'-2")
        self.assertEqual(table[2][6], "'@SUM(A1:A2)")
        self.assertEqual(table[2][7], "'  =3")
        self.assertEqual(table[2][8], "'\t=4")
        self.assertEqual(table[2][9], "'\r=5")
        self.assertEqual(table[2][10], "'\n=6")
        self.assertEqual(table[2][11], "")
        self.assertEqual(table[2][12], "")
        self.assertFalse(table[2][2].startswith("'"))

        required_receipt = {
            "filename", "format", "rows_written", "bytes", "source",
            "observed_at", "partial", "escaped_cells", "location",
            "failed_pages", "failed_items", "partial_items", "unknown_remaining",
        }
        self.assertTrue(required_receipt.issubset(json_receipt))
        self.assertTrue(required_receipt.issubset(csv_receipt))
        self.assertFalse(Path(json_receipt["location"]).is_absolute())
        self.assertTrue(json_receipt["location"].endswith("books.json"))

    def test_empty_table_and_zero_vs_missing(self):
        empty = self._snapshot([])
        json_receipt = self._export(empty["snapshot_id"], "json", "empty.json")
        self.assertEqual((self.export_dir / "empty.json").read_bytes(), b"[]")
        self.assertEqual(json_receipt["rows_written"], 0)

        csv_receipt = self._export(empty["snapshot_id"], "csv", "empty.csv")
        csv_raw = (self.export_dir / "empty.csv").read_bytes()
        self.assertEqual(
            csv_raw,
            b"\xef\xbb\xbf" + ",".join(AE.EXPORT_COLUMNS).encode("utf-8") + b"\r\n",
        )
        self.assertEqual(csv_receipt["rows_written"], 0)
        self.assertEqual(csv_receipt["escaped_cells"], 0)

        values = self._snapshot([
            make_row(score=0, word_count=0, title="", author=None)
        ])
        self._export(values["snapshot_id"], "json", "values.json")
        item = json.loads((self.export_dir / "values.json").read_text(encoding="utf-8"))[0]
        self.assertEqual(item["score"], 0)
        self.assertEqual(item["word_count"], 0)
        self.assertIsNone(item["title"])
        self.assertIsNone(item["author"])

    def test_order_and_duplicates_are_preserved(self):
        rows = [
            make_row(LONG_BOOK_ID, title="第一"),
            make_row(LONG_BOOK_ID, title="重复但保留"),
            make_row(LEADING_ZERO_ID, title="第三"),
        ]
        snapshot = self._snapshot(rows)
        rows[0]["title"] = "调用方后续修改"
        rows.append(make_row("999999", title="调用方后续追加"))
        self._export(snapshot["snapshot_id"], "json", "ordered.json")
        parsed = json.loads((self.export_dir / "ordered.json").read_text(encoding="utf-8"))
        self.assertEqual(
            [(item["book_id"], item["title"]) for item in parsed],
            [(LONG_BOOK_ID, "第一"), (LONG_BOOK_ID, "重复但保留"), (LEADING_ZERO_ID, "第三")],
        )

    def test_snapshot_limits_are_explicit_and_never_truncate(self):
        too_many = [make_row(str(i)) for i in range(AE.MAX_SNAPSHOT_ROWS + 1)]
        original = copy.deepcopy(too_many)
        snapshot, error = self.store.create_snapshot("search", OBSERVED_AT, too_many)
        self.assertIsNone(snapshot)
        self.assertEqual(error["code"], "snapshot_too_many_rows")
        self.assertEqual(too_many, original)
        self.assertFalse(self.export_dir.exists())

        huge = [make_row(title="字" * (AE.MAX_SNAPSHOT_BYTES + 1))]
        snapshot, error = self.store.create_snapshot("search", OBSERVED_AT, huge)
        self.assertIsNone(snapshot)
        self.assertEqual(error["code"], "snapshot_too_large")
        self.assertEqual(len(huge[0]["title"]), AE.MAX_SNAPSHOT_BYTES + 1)

        boundary = self._snapshot([make_row(str(i)) for i in range(AE.MAX_SNAPSHOT_ROWS)])
        self.assertEqual(boundary["row_count"], AE.MAX_SNAPSHOT_ROWS)

    def test_partial_results_require_explicit_allow_and_report_counts(self):
        snapshot = self._snapshot(
            [make_row()],
            partial=True,
            failed_pages=1,
            failed_items=2,
            partial_items=3,
            unknown_remaining=None,
        )
        with self.assertRaises(AE.SnapshotError) as caught:
            self._export(snapshot["snapshot_id"], "json", "partial.json")
        self.assertEqual(caught.exception.code, "partial_not_allowed")
        self.assertFalse(self.export_dir.exists())

        receipt = self._export(
            snapshot["snapshot_id"], "json", "partial.json", allow_partial=True
        )
        self.assertTrue(receipt["partial"])
        self.assertEqual(receipt["failed_pages"], 1)
        self.assertEqual(receipt["failed_items"], 2)
        self.assertEqual(receipt["partial_items"], 3)
        self.assertIsNone(receipt["unknown_remaining"])

        auto = self._snapshot([make_row()], partial=False, failed_items=1)
        self.assertTrue(auto["partial"])
        with self.assertRaises(AE.SnapshotError) as caught:
            self._export(auto["snapshot_id"], "csv", "auto.csv")
        self.assertEqual(caught.exception.code, "partial_not_allowed")

        failed, error = self.store.create_snapshot(
            "batch_book_detail", OBSERVED_AT, [], partial=True, failed_items=1
        )
        self.assertIsNone(failed)
        self.assertEqual(error["code"], "no_valid_rows")

    def test_expiry_eviction_and_unpredictable_ids(self):
        now = [100.0]
        store = AE.ExportStore(self.tmp / "timed", clock=lambda: now[0])
        first, error = store.create_snapshot("app_rank", OBSERVED_AT, [make_row()])
        self.assertIsNone(error)
        second, error = store.create_snapshot("web_rank", OBSERVED_AT, [make_row()])
        self.assertIsNone(error)
        self.assertNotEqual(first["snapshot_id"], second["snapshot_id"])
        self.assertGreaterEqual(len(first["snapshot_id"]), 32)
        created = datetime.fromisoformat(first["created_at"])
        expires = datetime.fromisoformat(first["expires_at"])
        self.assertEqual((expires - created).total_seconds(), AE.SNAPSHOT_TTL_SECONDS)

        first_summary = store.get_snapshot(first["snapshot_id"])
        first_summary["source"] = "mutated"
        self.assertEqual(store.get_snapshot(first["snapshot_id"])["source"], "app_rank")

        now[0] = 100.0 + AE.SNAPSHOT_TTL_SECONDS
        with self.assertRaises(AE.SnapshotError) as caught:
            store.export_books(first["snapshot_id"], "json", "expired.json")
        self.assertEqual(caught.exception.code, "snapshot_expired")
        self.assertIsNone(store.get_snapshot(first["snapshot_id"]))
        self.assertFalse((self.tmp / "timed").exists())

        eviction_store = AE.ExportStore(self.tmp / "eviction", clock=lambda: 1000.0)
        snapshots = []
        for index in range(AE.MAX_SNAPSHOTS):
            snapshot, error = eviction_store.create_snapshot(
                "app_rank", OBSERVED_AT, [make_row(str(index))]
            )
            self.assertIsNone(error)
            snapshots.append(snapshot)
        newest, error = eviction_store.create_snapshot(
            "app_rank", OBSERVED_AT, [make_row("999999")]
        )
        self.assertIsNone(error)
        self.assertIsNone(eviction_store.get_snapshot(snapshots[0]["snapshot_id"]))
        self.assertIsNotNone(eviction_store.get_snapshot(snapshots[1]["snapshot_id"]))
        self.assertIsNotNone(eviction_store.get_snapshot(newest["snapshot_id"]))

    def test_unknown_snapshot_never_writes(self):
        self.assertIsNone(self.store.get_snapshot("not-a-snapshot"))
        with self.assertRaises(AE.SnapshotError) as caught:
            self._export("not-a-snapshot", "json", "unknown.json")
        self.assertEqual(caught.exception.code, "unknown_snapshot")
        self.assertFalse(self.export_dir.exists())

    def test_snapshot_evicted_mid_export_never_writes(self):
        now = [1000.0]
        store = AE.ExportStore(self.tmp / "evict-mid-export",
                               clock=lambda: now[0])
        target, error = store.create_snapshot(
            "app_rank", OBSERVED_AT, [make_row()])
        self.assertIsNone(error, error)
        entered = threading.Event()
        release = threading.Event()
        original = AE._serialise_rows

        def paused_serialise(rows, format_name):
            entered.set()
            self.assertTrue(release.wait(5), "test did not resume serialisation")
            return original(rows, format_name)

        outcome = {}

        def run_export():
            try:
                outcome["receipt"] = store.export_books(
                    target["snapshot_id"], "json", "evicted.json")
            except AE.SnapshotError as exc:
                outcome["error"] = exc

        with mock.patch.object(AE, "_serialise_rows", side_effect=paused_serialise):
            worker = threading.Thread(target=run_export)
            worker.start()
            self.assertTrue(entered.wait(5), "export did not reach serialisation")
            # The export already looked up its snapshot.  Push it out of the
            # 8-entry LRU while the file has not been committed yet.
            for index in range(AE.MAX_SNAPSHOTS):
                fresh, fresh_error = store.create_snapshot(
                    "app_rank", OBSERVED_AT, [make_row("900%03d" % index)])
                self.assertIsNone(fresh_error, fresh_error)
            self.assertIsNone(store.get_snapshot(target["snapshot_id"]))
            release.set()
            worker.join(10)
        self.assertFalse(worker.is_alive())
        self.assertNotIn("receipt", outcome)
        self.assertEqual(outcome["error"].code, "unknown_snapshot")
        target_dir = self.tmp / "evict-mid-export"
        self.assertFalse((target_dir / "evicted.json").exists())
        self.assertEqual(list(target_dir.glob(".fanqie-export-*")), [])

    def test_snapshot_is_process_local_in_real_subprocess(self):
        snapshot = self._snapshot([make_row()])
        self.assertFalse(self.export_dir.exists())
        child_code = r'''
import json
import sys
from pathlib import Path

def deny_network(event, args):
    if event.startswith("socket."):
        raise AssertionError("network access is forbidden in this test")

sys.addaudithook(deny_network)
sys.path.insert(0, sys.argv[1])
import agent_exports as AE

store = AE.ExportStore(Path(sys.argv[2]))
errors = []
for format_name, filename in (("json", "child.json"), ("csv", "child.csv")):
    try:
        store.export_books(sys.argv[3], format_name, filename)
    except AE.SnapshotError as exc:
        errors.append(exc.as_dict())
    else:
        raise AssertionError("child process unexpectedly exported a parent snapshot")
print(json.dumps({"errors": errors}, ensure_ascii=False))
'''
        completed = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "-c", child_code,
             str(ROOT), str(self.export_dir), snapshot["snapshot_id"]],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(
            [item["code"] for item in payload["errors"]],
            ["unknown_snapshot", "unknown_snapshot"],
        )
        self.assertFalse(self.export_dir.exists())

    def test_dangerous_filenames_and_invalid_arguments_are_rejected(self):
        snapshot = self._snapshot([make_row()])
        cases = [
            ("", "json", "invalid_filename"),
            (".", "json", "unsafe_filename"),
            ("..", "json", "unsafe_filename"),
            ("../x.json", "json", "unsafe_filename"),
            ("sub/x.json", "json", "unsafe_filename"),
            ("sub\\x.json", "json", "unsafe_filename"),
            ("/tmp/x.json", "json", "unsafe_filename"),
            ("C:\\tmp\\x.json", "json", "unsafe_filename"),
            ("C:x.json", "json", "unsafe_filename"),
            ("x.json:stream", "json", "unsafe_filename"),
            ("x.json ", "json", "unsafe_filename"),
            ("x.json.", "json", "unsafe_filename"),
            ("CON.json", "json", "unsafe_filename"),
            ("CON .json", "json", "unsafe_filename"),
            ("nul.csv", "csv", "unsafe_filename"),
            ("COM1.json", "json", "unsafe_filename"),
            ("LPT9.csv", "csv", "unsafe_filename"),
            ("x?.json", "json", "unsafe_filename"),
            ("x*.json", "json", "unsafe_filename"),
            ("x\x00.json", "json", "unsafe_filename"),
            ("\ud800.json", "json", "unsafe_filename"),
            ("x.txt", "json", "filename_extension_mismatch"),
            ("x", "json", "filename_extension_mismatch"),
        ]
        for filename, format_name, code in cases:
            with self.subTest(filename=filename, format=format_name):
                with self.assertRaises(AE.SnapshotError) as caught:
                    self._export(snapshot["snapshot_id"], format_name, filename)
                self.assertEqual(caught.exception.code, code)
        self.assertFalse(self.export_dir.exists())

        with self.assertRaises(AE.SnapshotError) as caught:
            self._export(snapshot["snapshot_id"], "xml", "x.xml")
        self.assertEqual(caught.exception.code, "invalid_format")
        with self.assertRaises(AE.SnapshotError) as caught:
            self._export(snapshot["snapshot_id"], "json", "x.json", overwrite=1)
        self.assertEqual(caught.exception.code, "invalid_overwrite")
        with self.assertRaises(AE.SnapshotError) as caught:
            self._export(snapshot["snapshot_id"], "json", "x.json", allow_partial="yes")
        self.assertEqual(caught.exception.code, "invalid_allow_partial")

    def test_symlink_escape_is_rejected_and_outside_file_unchanged(self):
        self.export_dir.mkdir(parents=True)
        outside = self.tmp / "outside.json"
        outside.write_bytes(b"outside-sentinel")
        link = self.export_dir / "link.json"
        try:
            os.symlink(outside, link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("symlink unavailable: %s" % exc)
        snapshot = self._snapshot([make_row()])
        with self.assertRaises(AE.SnapshotError) as caught:
            self._export(snapshot["snapshot_id"], "json", "link.json", overwrite=True)
        self.assertEqual(caught.exception.code, "unsafe_target")
        self.assertEqual(outside.read_bytes(), b"outside-sentinel")
        self.assertTrue(link.is_symlink())
        self.assertEqual(list(self.export_dir.glob(".fanqie-export-*")), [])

    def test_symlinked_configuration_root_is_rejected_before_write(self):
        outside = self.tmp / "outside-export-root"
        outside.mkdir(parents=True)
        link = self.tmp / "linked-export-root"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("symlink unavailable: %s" % exc)
        store = AE.ExportStore(link)
        snapshot, error = store.create_snapshot(
            "app_rank", OBSERVED_AT, [make_row()])
        self.assertIsNone(error)
        with self.assertRaises(AE.SnapshotError) as caught:
            store.export_books(snapshot["snapshot_id"], "json", "root-link.json")
        self.assertEqual(caught.exception.code, "unsafe_export_dir")
        self.assertEqual(list(outside.iterdir()), [])

    def test_overwrite_false_preserves_existing_and_true_replaces(self):
        self.export_dir.mkdir(parents=True)
        target = self.export_dir / "existing.json"
        target.write_bytes(b"original-bytes")
        snapshot = self._snapshot([make_row()])
        with self.assertRaises(AE.SnapshotError) as caught:
            self._export(snapshot["snapshot_id"], "json", "existing.json")
        self.assertEqual(caught.exception.code, "target_exists")
        self.assertEqual(target.read_bytes(), b"original-bytes")

        receipt = self._export(
            snapshot["snapshot_id"], "json", "existing.json", overwrite=True
        )
        self.assertEqual(receipt["rows_written"], 1)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))[0]["book_id"], LONG_BOOK_ID)
        self.assertEqual(list(self.export_dir.glob(".fanqie-export-*")), [])

    def test_concurrent_same_name_has_exactly_one_winner(self):
        snapshot = self._snapshot([make_row()])
        barrier = threading.Barrier(2)

        def worker():
            barrier.wait(timeout=10)
            try:
                return ("ok", self._export(snapshot["snapshot_id"], "json", "race.json"))
            except AE.SnapshotError as exc:
                return ("error", exc.code)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: worker(), range(2)))
        statuses = sorted(status for status, _ in results)
        self.assertEqual(statuses, ["error", "ok"])
        self.assertEqual([value for status, value in results if status == "error"], ["target_exists"])
        self.assertTrue((self.export_dir / "race.json").is_file())
        self.assertEqual(list(self.export_dir.glob(".fanqie-export-*")), [])

    def test_write_failure_preserves_original_and_cleans_temp(self):
        self.export_dir.mkdir(parents=True)
        target = self.export_dir / "write-fail.json"
        target.write_bytes(b"original-bytes")
        snapshot = self._snapshot([make_row()])
        private = str(self.tmp / "private-location")
        with mock.patch(
            "agent_exports.os.fsync",
            side_effect=OSError(errno.ENOSPC, "disk full at " + private),
        ):
            with self.assertRaises(AE.SnapshotError) as caught:
                self._export(snapshot["snapshot_id"], "json", "write-fail.json", overwrite=True)
        self.assertEqual(caught.exception.code, "write_failed")
        self.assertNotIn(private, str(caught.exception))
        self.assertNotIn(self.tmp.name, caught.exception.message)
        self.assertEqual(target.read_bytes(), b"original-bytes")
        self.assertEqual(list(self.export_dir.glob(".fanqie-export-*")), [])

    def test_expiry_during_temp_write_aborts_before_commit(self):
        now = [100.0]
        store = AE.ExportStore(self.tmp / "expiry-write", clock=lambda: now[0])
        snapshot, error = store.create_snapshot("app_rank", OBSERVED_AT, [make_row()])
        self.assertIsNone(error)
        real_fsync = os.fsync

        def expiring_fsync(fd):
            now[0] = 100.0 + AE.SNAPSHOT_TTL_SECONDS
            return real_fsync(fd)

        with mock.patch("agent_exports.os.fsync", side_effect=expiring_fsync):
            with self.assertRaises(AE.SnapshotError) as caught:
                store.export_books(snapshot["snapshot_id"], "json", "expired.json")
        self.assertEqual(caught.exception.code, "snapshot_expired")
        self.assertFalse((self.tmp / "expiry-write" / "expired.json").exists())
        self.assertEqual(list((self.tmp / "expiry-write").glob(".fanqie-export-*")), [])

    def test_commit_failure_preserves_original_and_cleans_temp(self):
        self.export_dir.mkdir(parents=True)
        target = self.export_dir / "commit-fail.json"
        target.write_bytes(b"original-bytes")
        snapshot = self._snapshot([make_row()])
        with mock.patch(
            "agent_exports.os.replace",
            side_effect=OSError(errno.EACCES, "replace denied"),
        ):
            with self.assertRaises(AE.SnapshotError) as caught:
                self._export(
                    snapshot["snapshot_id"], "json", "commit-fail.json", overwrite=True
                )
        self.assertEqual(caught.exception.code, "commit_failed")
        self.assertEqual(target.read_bytes(), b"original-bytes")
        self.assertEqual(list(self.export_dir.glob(".fanqie-export-*")), [])

        with mock.patch(
            "agent_exports.os.link",
            side_effect=OSError(errno.EACCES, "link denied"),
        ):
            with self.assertRaises(AE.SnapshotError) as caught:
                self._export(snapshot["snapshot_id"], "json", "link-fail.json")
        self.assertEqual(caught.exception.code, "commit_failed")
        self.assertFalse((self.export_dir / "link-fail.json").exists())
        self.assertEqual(list(self.export_dir.glob(".fanqie-export-*")), [])

    def test_commit_race_does_not_clobber_other_writer(self):
        snapshot = self._snapshot([make_row()])
        real_link = os.link

        def racing_link(source, destination):
            Path(destination).write_bytes(b"other-writer")
            return real_link(source, destination)

        with mock.patch("agent_exports.os.link", side_effect=racing_link):
            with self.assertRaises(AE.SnapshotError) as caught:
                self._export(snapshot["snapshot_id"], "json", "commit-race.json")
        self.assertEqual(caught.exception.code, "target_exists")
        self.assertEqual((self.export_dir / "commit-race.json").read_bytes(), b"other-writer")
        self.assertEqual(list(self.export_dir.glob(".fanqie-export-*")), [])

    def test_directory_resolution_uses_env_relative_to_cwd_and_module_default(self):
        with mock.patch.dict(os.environ, {AE.EXPORT_DIR_ENV: "relative-exports"}):
            with mock.patch("agent_exports.os.getcwd", return_value=str(self.tmp)):
                store = AE.ExportStore()
        self.assertEqual(store.export_dir, (self.tmp / "relative-exports").resolve())
        self.assertFalse(store.export_dir.exists())

        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch("agent_exports.os.getcwd", return_value=str(self.tmp)):
                default_store = AE.ExportStore()
        self.assertEqual(
            default_store.export_dir,
            (Path(AE.__file__).resolve().parent / "exports").resolve(),
        )

        with mock.patch("agent_exports.os.getcwd", return_value=str(self.tmp)):
            explicit_store = AE.ExportStore("explicit-exports")
        self.assertEqual(explicit_store.export_dir, (self.tmp / "explicit-exports").resolve())

    def test_invalid_snapshot_inputs_return_safe_error_dicts(self):
        cases = [
            ("", OBSERVED_AT, [make_row()], {}, "invalid_source"),
            ("app_rank", "2026-12-25T12:00:00", [make_row()], {}, "invalid_observed_at"),
            ("app_rank", OBSERVED_AT, {}, {}, "invalid_rows"),
            ("app_rank", OBSERVED_AT, ["not-an-object"], {}, "invalid_row"),
            ("app_rank", OBSERVED_AT, [{"title": "missing id"}], {}, "invalid_book_id"),
            ("app_rank", OBSERVED_AT, [make_row(True)], {}, "invalid_book_id"),
            ("app_rank", OBSERVED_AT, [make_row("abc")], {}, "invalid_book_id"),
            ("app_rank", OBSERVED_AT, [make_row(title={"nested": 1})], {}, "invalid_row"),
            ("app_rank", OBSERVED_AT, [make_row(score=float("nan"))], {}, "invalid_row"),
            ("app_rank", OBSERVED_AT, [make_row()], {"failed_items": -1}, "invalid_count"),
            ("app_rank", OBSERVED_AT, [make_row()], {"partial": 1}, "invalid_partial"),
        ]
        for source, observed, rows, kwargs, code in cases:
            with self.subTest(code=code, kwargs=kwargs):
                snapshot, error = self.store.create_snapshot(source, observed, rows, **kwargs)
                self.assertIsNone(snapshot)
                self.assertEqual(error["code"], code)
                self.assertEqual(set(error), {"code", "message"})
                self.assertNotIn(str(self.tmp), error["message"])

        exc = AE.SnapshotError("safe_code", "safe message")
        self.assertEqual(exc.code, "safe_code")
        self.assertEqual(exc.message, "safe message")
        self.assertEqual(exc.as_dict(), {"code": "safe_code", "message": "safe message"})
        self.assertEqual(exc.to_dict(), exc.as_dict())


if __name__ == "__main__":
    unittest.main(verbosity=2)
