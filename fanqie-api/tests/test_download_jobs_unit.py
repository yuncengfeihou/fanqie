#!/usr/bin/env python3
"""Unit tests for persistent background single-book download jobs.

Run from anywhere:
    python -X utf8 tests/test_download_jobs_unit.py

All network and file-commit behaviour is supplied by controllable in-process
fakes (plus one killed subprocess for crash recovery).  No real novel text,
private directory, device state or upstream service is used.
"""
from __future__ import annotations

import datetime as dt
import errno
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import download_jobs as DJ  # noqa: E402


def wait_until(predicate, timeout=5.0, message="condition was not met"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.005)
    raise AssertionError(message)


def wait_status(manager, job_id, expected, timeout=5.0):
    def ready():
        record = manager.get(job_id)
        return record["status"] == expected

    wait_until(ready, timeout=timeout,
               message="job %s did not reach %s: %r" % (
                   job_id, expected, manager.get(job_id)))


def success_result(book_id, output_dir, chapters=2, missing=None, text="合成章节内容\n"):
    missing = list(missing or [])
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / ("测试书__%s.txt" % book_id)
    if path.exists():
        raise FileExistsError("target already exists")
    path.write_text(text, encoding="utf-8")
    return {
        "path": str(path),
        "chapters": chapters,
        "missing": missing,
        "chars": len(text),
    }


class FakeClient:
    def __init__(self, factory):
        self.factory = factory

    def download_book(self, book_id, output_dir, start=None, end=None,
                      indent=True, overwrite=False, on_progress=None,
                      should_cancel=None, commit_lock=None):
        with self.factory.lock:
            self.factory.calls.append({
                "book_id": book_id,
                "output_dir": str(output_dir),
                "start": start,
                "end": end,
                "indent": indent,
                "overwrite": overwrite,
            })
        return self.factory.handler(
            book_id, Path(output_dir), start=start, end=end, indent=indent,
            overwrite=overwrite, on_progress=on_progress,
            should_cancel=should_cancel, commit_lock=commit_lock)


class Factory:
    def __init__(self, handler):
        self.handler = handler
        self.lock = threading.Lock()
        self.created = 0
        self.calls = []

    def __call__(self):
        with self.lock:
            self.created += 1
        return FakeClient(self)


class DownloadJobsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="fanqie-jobs-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.managers = []

    def tearDown(self):
        # Explicit close before TemporaryDirectory cleanup.  addCleanup ordering
        # already does this, but keeping it here makes failures easier to read.
        for manager in reversed(self.managers):
            try:
                manager.close()
            except Exception:
                pass

    def manager(self, root, factory, closing_timeout=2.0):
        manager = DJ.JobManager(root, factory, closing_timeout=closing_timeout)
        self.managers.append(manager)
        self.addCleanup(manager.close)
        return manager

    def assert_public_shape(self, record):
        self.assertEqual(set(record), set(DJ._PUBLIC_FIELDS))
        self.assertNotIn("percent", record["progress"] or {})
        self.assertNotIn("fraction", record["progress"] or {})
        if record["result"] is not None:
            self.assertEqual(set(record["result"]), set(DJ._RESULT_FIELDS))
            self.assertNotIn("/", record["result"]["filename"])
            self.assertNotIn("\\", record["result"]["filename"])

    def test_submit_persists_first_and_foreground_controls_stay_responsive(self):
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        factory = Factory(lambda book_id, output_dir, **kw: (
            started.set(), release.wait(5), success_result(book_id, output_dir))[-1])
        root = self.base / "jobs"
        out = self.base / "输出 目录"
        manager = self.manager(root, factory)

        before = time.monotonic()
        submitted = manager.submit("7297316760233970688", output_dir=out)
        submit_elapsed = time.monotonic() - before
        self.assertLess(submit_elapsed, 2.0)
        self.assertEqual(submitted["status"], "queued")
        self.assertTrue((root / (submitted["job_id"] + ".json")).is_file())
        self.assertTrue(started.wait(3))

        # The worker is blocked in the fake network operation.  All foreground
        # controls, plus an independent catalog read, must remain responsive.
        second = manager.submit("7350599113370520638", output_dir=out)
        operations = [
            lambda: manager.get(submitted["job_id"]),
            lambda: manager.list(),
            lambda: manager.cancel(second["job_id"]),
            lambda: {"source": "catalog", "tools": []},
        ]
        for operation in operations:
            before = time.monotonic()
            operation()
            self.assertLess(time.monotonic() - before, 2.0)
        self.assertEqual(factory.created, 1)

        release.set()
        wait_status(manager, submitted["job_id"], "succeeded")
        record = manager.get(submitted["job_id"])
        self.assert_public_shape(record)
        self.assertEqual(record["result"]["chapters"], 2)
        self.assertEqual(record["result"]["missing"], 0)
        self.assertGreater(record["result"]["bytes"], 0)
        self.assertNotIn(str(out), json.dumps(record, ensure_ascii=False))
        persisted = (root / (submitted["job_id"] + ".json")).read_text(encoding="utf-8")
        self.assertNotIn(str(out), persisted)
        self.assertNotIn("合成章节内容", persisted)

    def test_slow_submit_persistence_does_not_block_foreground_controls(self):
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            if book_id.endswith("001"):
                started.set()
                release.wait(5)
            return success_result(book_id, output_dir)

        factory = Factory(handler)
        root = self.base / "jobs"
        out = self.base / "out"
        manager = self.manager(root, factory)
        completed = manager.submit("7000000000000000000", output_dir=out)
        wait_status(manager, completed["job_id"], "succeeded")
        running = manager.submit("7000000000000000001", output_dir=out)
        self.assertTrue(started.wait(3))
        queued = manager.submit("7000000000000000002", output_dir=out)

        persist_entered = threading.Event()
        release_persist = threading.Event()
        self.addCleanup(release_persist.set)
        original_write = DJ._atomic_write_json
        blocked = {"value": False}

        def slow_write(path, payload):
            if not blocked["value"]:
                blocked["value"] = True
                persist_entered.set()
                release_persist.wait(5)
            original_write(path, payload)

        def assert_fast(operation):
            values = []
            errors = []

            def run():
                try:
                    values.append(operation())
                except Exception as exc:
                    errors.append(exc)

            thread = threading.Thread(target=run, daemon=True)
            before = time.monotonic()
            thread.start()
            thread.join(2.5)
            elapsed = time.monotonic() - before
            self.assertFalse(thread.is_alive(), "foreground control blocked on persistence")
            self.assertLess(elapsed, 2.0)
            if errors:
                raise errors[0]
            return values[0]

        submitted = {}
        submit_errors = []

        def submit_third():
            try:
                submitted["record"] = manager.submit(
                    "7000000000000000003", output_dir=out)
            except Exception as exc:
                submit_errors.append(exc)

        with mock.patch.object(DJ, "_atomic_write_json", slow_write):
            submit_thread = threading.Thread(target=submit_third, daemon=True)
            submit_thread.start()
            self.assertTrue(persist_entered.wait(2))
            try:
                self.assertEqual(
                    assert_fast(lambda: manager.get(completed["job_id"]))["status"],
                    "succeeded")
                listed = assert_fast(manager.list)
                self.assertIn(running["job_id"], {item["job_id"] for item in listed})
                self.assertEqual(
                    assert_fast(lambda: manager.cancel(completed["job_id"]))["status"],
                    "succeeded")
            finally:
                release_persist.set()
            submit_thread.join(3)

        self.assertFalse(submit_thread.is_alive())
        self.assertEqual(submit_errors, [])
        third = submitted["record"]
        self.assertEqual(third["status"], "queued")
        self.assertTrue((root / (third["job_id"] + ".json")).is_file())
        release.set()
        for job in (running, queued, third):
            wait_status(manager, job["job_id"], "succeeded")

    def test_validation_happens_before_factory_or_storage_writes(self):
        factory = Factory(lambda *args, **kwargs: self.fail("network must not run"))
        root = self.base / "jobs"
        out = self.base / "out"
        manager = self.manager(root, factory)
        invalid_calls = [
            lambda: manager.submit(7297316760233970688, output_dir=out),
            lambda: manager.submit("123", output_dir=out),
            lambda: manager.submit("１２３４５６", output_dir=out),
            lambda: manager.submit("7297316760233970688", start=True, output_dir=out),
            lambda: manager.submit("7297316760233970688", start=0, output_dir=out),
            lambda: manager.submit("7297316760233970688", start=2, end=1, output_dir=out),
            lambda: manager.submit("7297316760233970688", indent=1, output_dir=out),
            lambda: manager.submit("7297316760233970688", overwrite="false", output_dir=out),
            lambda: manager.submit("7297316760233970688", output_dir=None),
            lambda: manager.list(True),
            lambda: manager.list(0),
            lambda: manager.list(51),
        ]
        for call in invalid_calls:
            with self.subTest(call=call):
                with self.assertRaises(DJ.JobError):
                    call()
        self.assertEqual(factory.created, 0)
        self.assertEqual(list(root.glob("job-*.json")), [])
        with self.assertRaises(DJ.JobError) as caught:
            manager.get("job-does-not-exist")
        self.assertEqual(caught.exception.code, "unknown_job")

    def test_single_worker_queue_limit_dedupe_and_conflict(self):
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        active = 0
        max_active = 0
        counter_lock = threading.Lock()

        def handler(book_id, output_dir, **kwargs):
            nonlocal active, max_active
            with counter_lock:
                active += 1
                max_active = max(max_active, active)
            try:
                if book_id == "7000000000000000001":
                    started.set()
                    release.wait(5)
                return success_result(book_id, output_dir)
            finally:
                with counter_lock:
                    active -= 1

        factory = Factory(handler)
        manager = self.manager(self.base / "jobs", factory)
        out = self.base / "out"
        first = manager.submit("7000000000000000001", output_dir=out)
        self.assertTrue(started.wait(3))
        ids = [first["job_id"]]
        for number in range(2, 7):
            ids.append(manager.submit("700000000000000000%d" % number,
                                      output_dir=out)["job_id"])
        with self.assertRaises(DJ.JobError) as caught:
            manager.submit("7000000000000000007", output_dir=out)
        self.assertEqual(caught.exception.code, "queue_full")
        self.assertEqual(factory.created, 1)

        duplicate = manager.submit("7000000000000000001", output_dir=out / ".")
        self.assertEqual(duplicate["job_id"], first["job_id"])
        with self.assertRaises(DJ.JobError) as caught:
            manager.submit("7000000000000000001", start=1, output_dir=out)
        self.assertEqual(caught.exception.code, "duplicate_conflict")
        with self.assertRaises(DJ.JobError) as caught:
            manager.submit("7000000000000000001", output_dir=self.base / "other")
        self.assertEqual(caught.exception.code, "duplicate_conflict")

        release.set()
        for job_id in ids:
            wait_status(manager, job_id, "succeeded")
        self.assertEqual(max_active, 1)
        self.assertEqual(factory.created, 6)

    def test_semantic_defaults_and_resubmit_after_terminal(self):
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            started.set()
            release.wait(5)
            if kwargs["overwrite"]:
                path = output_dir / ("测试书__%s.txt" % book_id)
                if path.exists():
                    path.unlink()
            return success_result(book_id, output_dir)

        manager = self.manager(self.base / "jobs", Factory(handler))
        out = self.base / "out"
        first = manager.submit("7000000000000000010", output_dir=out)
        self.assertTrue(started.wait(3))
        same = manager.submit("7000000000000000010", start=None, end=None,
                              indent=True, overwrite=False,
                              output_dir=out / "child" / "..")
        self.assertEqual(same["job_id"], first["job_id"])
        release.set()
        wait_status(manager, first["job_id"], "succeeded")
        second = manager.submit("7000000000000000010", output_dir=out,
                                overwrite=True)
        self.assertNotEqual(second["job_id"], first["job_id"])
        wait_status(manager, second["job_id"], "succeeded")

    def test_cancel_queued_never_creates_client_or_downloads(self):
        started = threading.Event()
        release = threading.Event()
        second_called = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            if book_id == "7000000000000000021":
                second_called.set()
                return success_result(book_id, output_dir)
            started.set()
            release.wait(5)
            return success_result(book_id, output_dir)

        factory = Factory(handler)
        manager = self.manager(self.base / "jobs", factory)
        out = self.base / "out"
        first = manager.submit("7000000000000000020", output_dir=out)
        self.assertTrue(started.wait(3))
        second = manager.submit("7000000000000000021", output_dir=out)
        self.assertEqual(second["status"], "queued")
        cancelled = manager.cancel(second["job_id"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertIsNone(cancelled["started_at"])
        self.assertIsNotNone(cancelled["finished_at"])
        again = manager.cancel(second["job_id"])
        self.assertEqual(again, cancelled)
        release.set()
        wait_status(manager, first["job_id"], "succeeded")
        self.assertFalse(second_called.is_set())
        self.assertEqual(factory.created, 1)
        self.assertFalse((out / ("测试书__7000000000000000021.txt")).exists())

    def test_cancel_running_is_cooperative_and_idempotent(self):
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            started.set()
            release.wait(5)
            kwargs["should_cancel"]()
            return success_result(book_id, output_dir)

        manager = self.manager(self.base / "jobs", Factory(handler))
        out = self.base / "out"
        job = manager.submit("7000000000000000030", output_dir=out)
        self.assertTrue(started.wait(3))
        cancelling = manager.cancel(job["job_id"])
        self.assertEqual(cancelling["status"], "cancelling")
        self.assertEqual(manager.cancel(job["job_id"])["status"], "cancelling")
        release.set()
        wait_status(manager, job["job_id"], "cancelled")
        final = manager.cancel(job["job_id"])
        self.assertEqual(final["status"], "cancelled")
        self.assertEqual(manager.cancel(job["job_id"]), final)
        self.assertIsNotNone(final["finished_at"])
        self.assertFalse((out / ("测试书__7000000000000000030.txt")).exists())

    def test_cancel_before_commit_keeps_original_file(self):
        fetched = threading.Event()
        allow_commit = threading.Event()
        self.addCleanup(allow_commit.set)
        out = self.base / "out"
        out.mkdir()
        original = out / "测试书__7000000000000000040.txt"
        original.write_bytes(b"original")

        def handler(book_id, output_dir, **kwargs):
            fetched.set()
            allow_commit.wait(5)
            with kwargs["commit_lock"]:
                kwargs["should_cancel"]()
                return success_result(book_id, output_dir, text="replacement")
            return None

        manager = self.manager(self.base / "jobs", Factory(handler))
        job = manager.submit("7000000000000000040", output_dir=out, overwrite=True)
        self.assertTrue(fetched.wait(3))
        self.assertEqual(manager.cancel(job["job_id"])["status"], "cancelling")
        allow_commit.set()
        wait_status(manager, job["job_id"], "cancelled")
        self.assertEqual(original.read_bytes(), b"original")
        self.assertEqual(manager.get(job["job_id"])["result"], None)

    def test_cancel_after_commit_reports_real_success(self):
        committed = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            with kwargs["commit_lock"]:
                kwargs["should_cancel"]()
                result = success_result(book_id, output_dir)
            committed.set()
            release.wait(5)
            return result

        manager = self.manager(self.base / "jobs", Factory(handler))
        out = self.base / "out"
        job = manager.submit("7000000000000000050", output_dir=out)
        self.assertTrue(committed.wait(3))
        self.assertEqual(manager.cancel(job["job_id"])["status"], "cancelling")
        release.set()
        wait_status(manager, job["job_id"], "succeeded")
        final = manager.cancel(job["job_id"])
        self.assertEqual(final["status"], "succeeded")
        self.assertTrue((out / ("测试书__7000000000000000050.txt")).is_file())
        self.assertEqual(final["result"]["chapters"], 2)

    def test_cancel_after_final_check_before_commit_keeps_real_success(self):
        final_check_returned = threading.Event()
        allow_commit = threading.Event()
        self.addCleanup(allow_commit.set)

        def handler(book_id, output_dir, **kwargs):
            with kwargs["commit_lock"]:
                kwargs["should_cancel"]()
                final_check_returned.set()
                allow_commit.wait(5)
                result = success_result(book_id, output_dir)
            return result

        manager = self.manager(self.base / "jobs", Factory(handler))
        out = self.base / "out"
        job = manager.submit("7000000000000000051", output_dir=out)
        self.assertTrue(final_check_returned.wait(3))
        self.assertEqual(manager.cancel(job["job_id"])["status"], "cancelling")
        allow_commit.set()
        wait_status(manager, job["job_id"], "succeeded")
        final = manager.cancel(job["job_id"])
        self.assertEqual(final["status"], "succeeded")
        self.assertTrue((out / ("测试书__7000000000000000051.txt")).is_file())

    def test_progress_is_counts_only_and_100_percent_is_not_commit(self):
        progress = threading.Event()
        all_processed = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            kwargs["on_progress"](1, 3)
            progress.set()
            release.wait(5)
            kwargs["on_progress"](3, 3)
            all_processed.set()
            release.wait(5)
            return success_result(book_id, output_dir, chapters=3)

        manager = self.manager(self.base / "jobs", Factory(handler))
        job = manager.submit("7000000000000000060", output_dir=self.base / "out")
        self.assertTrue(progress.wait(3))
        record = manager.get(job["job_id"])
        self.assertEqual(record["progress"], {"processed": 1, "total": 3})
        self.assertEqual(record["status"], "running")
        self.assertIsNone(record["result"])
        release.set()
        self.assertTrue(all_processed.wait(3))
        record = manager.get(job["job_id"])
        self.assertEqual(record["progress"], {"processed": 3, "total": 3})
        self.assertEqual(record["status"], "running")
        self.assertIsNone(record["result"])
        release.set()
        wait_status(manager, job["job_id"], "succeeded")
        self.assertEqual(manager.get(job["job_id"])["progress"],
                         {"processed": 3, "total": 3})

    def test_success_partial_empty_upstream_conflict_and_write_failure(self):
        cases = [
            ("success", 2, [], "succeeded", None),
            ("partial", 2, [2], "partial", None),
            ("empty", 0, [], "failed", "empty_result"),
            ("upstream", None, None, "failed", "download_failed"),
            ("conflict", None, None, "failed", "target_exists"),
            ("disk_full", None, None, "failed", "disk_full"),
            ("invalid", None, None, "failed", "invalid_download_result"),
        ]
        for name, chapters, missing, expected_status, expected_code in cases:
            with self.subTest(case=name):
                root = self.base / ("jobs-" + name)
                out = self.base / ("out-" + name)
                book_id = "70000000000000001%02d" % (cases.index((
                    name, chapters, missing, expected_status, expected_code)) + 1)

                def handler(book_id, output_dir, **kwargs):
                    if name == "upstream":
                        raise RuntimeError("private C:\\secret\\novel.txt and secret body")
                    if name == "conflict":
                        output_dir.mkdir(parents=True, exist_ok=True)
                        (output_dir / ("测试书__%s.txt" % book_id)).write_bytes(b"original")
                        raise FileExistsError("private target path")
                    if name == "disk_full":
                        raise OSError(errno.ENOSPC, "private disk path")
                    if name == "invalid":
                        return {"chapters": 1}
                    if name == "empty":
                        output_dir.mkdir(parents=True, exist_ok=True)
                        path = output_dir / ("测试书__%s.txt" % book_id)
                        path.write_bytes(b"")
                        return {"path": str(path), "chapters": 0, "missing": []}
                    return success_result(book_id, output_dir, chapters=chapters,
                                          missing=missing)

                manager = self.manager(root, Factory(handler))
                job = manager.submit(book_id, output_dir=out)
                wait_status(manager, job["job_id"], expected_status)
                record = manager.get(job["job_id"])
                self.assert_public_shape(record)
                persisted = (root / (job["job_id"] + ".json")).read_text(encoding="utf-8")
                public_text = json.dumps(record, ensure_ascii=False)
                self.assertNotIn("secret", public_text)
                self.assertNotIn("secret", persisted)
                self.assertNotIn(str(out), public_text)
                self.assertNotIn(str(out), persisted)
                if expected_code:
                    self.assertEqual(record["error"]["code"], expected_code)
                    self.assertIsNone(record["result"])
                else:
                    self.assertIsNone(record["error"])
                if name == "partial":
                    self.assertEqual(record["result"]["missing"], 1)
                    self.assertEqual(record["progress"], {"processed": 2, "total": 3})
                if name == "conflict":
                    self.assertEqual((out / ("测试书__%s.txt" % book_id)).read_bytes(),
                                     b"original")

    def test_client_factory_failure_is_a_safe_failed_job(self):
        def broken_factory():
            raise RuntimeError("private C:\\secret\\device.json")

        manager = self.manager(self.base / "jobs", broken_factory)
        job = manager.submit("7000000000000000065", output_dir=self.base / "out")
        wait_status(manager, job["job_id"], "failed")
        record = manager.get(job["job_id"])
        self.assertEqual(record["error"]["code"], "client_error")
        self.assertNotIn("secret", json.dumps(record, ensure_ascii=False))

    def test_second_instance_is_read_only_and_does_not_interrupt_live_job(self):
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            started.set()
            release.wait(5)
            kwargs["should_cancel"]()
            return success_result(book_id, output_dir)

        root = self.base / "jobs"
        out = self.base / "out"
        first = self.manager(root, Factory(handler))
        job = first.submit("7000000000000000070", output_dir=out)
        self.assertTrue(started.wait(3))
        second = DJ.JobManager(root, Factory(lambda *a, **k: None))
        self.addCleanup(second.close)
        self.assertEqual(second.get(job["job_id"])["status"], "running")
        self.assertEqual(second.list()[0]["job_id"], job["job_id"])
        with self.assertRaises(DJ.JobError) as caught:
            second.submit("7000000000000000071", output_dir=out)
        self.assertEqual(caught.exception.code, "directory_busy")
        with self.assertRaises(DJ.JobError) as caught:
            second.cancel(job["job_id"])
        self.assertEqual(caught.exception.code, "directory_busy")
        self.assertEqual(first.get(job["job_id"])["status"], "running")
        self.assertEqual(first.cancel(job["job_id"])["status"], "cancelling")
        release.set()
        wait_status(first, job["job_id"], "cancelled")
        first.close()
        third = self.manager(root, Factory(lambda *a, **k: None))
        self.assertEqual(third.get(job["job_id"])["status"], "cancelled")

    def test_second_instance_concurrent_reads_do_not_fail_or_cancel_live_job(self):
        """A read-only observer polling during owner writes must not poison
        persistence or turn progress writes into cancellation (Windows sharing
        conflict regression)."""

        def handler(book_id, output_dir, **kwargs):
            for index in range(1, 41):
                kwargs["on_progress"](index, 40)
                time.sleep(0.004)
            kwargs["should_cancel"]()
            return success_result(book_id, output_dir)

        for trial in range(2):
            root = self.base / ("jobs-concurrent-%d" % trial)
            out = self.base / ("out-concurrent-%d" % trial)
            first = self.manager(root, Factory(handler))
            job = first.submit("7000000000000000072", output_dir=out)
            second = self.manager(root, Factory(lambda *a, **k: None))
            errors = []
            reads = [0]
            stop = threading.Event()

            def observe():
                while not stop.is_set():
                    try:
                        second.get(job["job_id"])
                        second.list()
                        reads[0] += 1
                    except Exception as exc:  # pragma: no cover - assertion data
                        errors.append(repr(exc))
                        return
                    time.sleep(0.001)

            observer = threading.Thread(target=observe)
            observer.start()
            try:
                wait_status(first, job["job_id"], "succeeded", timeout=15)
            finally:
                stop.set()
                observer.join(5)
            self.assertFalse(observer.is_alive())
            self.assertEqual(errors, [])
            self.assertGreater(reads[0], 0)
            self.assertIsNone(first._storage_error)
            record = first.get(job["job_id"])
            self.assertEqual(record["status"], "succeeded")
            self.assertEqual(record["progress"],
                             {"processed": 2, "total": 2})
            on_disk = json.loads(
                (root / (job["job_id"] + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(on_disk["status"], "succeeded")
            self.assertEqual(on_disk["progress"],
                             {"processed": 2, "total": 2})
            first.close()
            second.close()
            third = self.manager(root, Factory(lambda *a, **k: None))
            self.assertEqual(third.get(job["job_id"])["status"], "succeeded")

    def test_stale_lock_is_taken_over_and_leftovers_become_interrupted(self):
        root = self.base / "jobs"
        root.mkdir()
        (root / DJ._LOCK_FILE_NAME).write_text(json.dumps({
            "pid": 999999,
            "owner": "stale",
            "acquired_at": "2000-01-01T00:00:00Z",
        }), encoding="utf-8")
        old = "2000-01-01T00:00:00Z"
        running = {
            "job_id": "job-stale-running",
            "book_id": "7000000000000000080",
            "status": "running",
            "created_at": old,
            "started_at": old,
            "finished_at": None,
            "progress": {"processed": 1, "total": 2},
            "result": None,
            "error": None,
        }
        terminal = dict(running, job_id="job-stale-terminal", status="succeeded",
                        finished_at=old, progress={"processed": 2, "total": 2},
                        result={"filename": "old.txt", "requested_range": {"start": None, "end": None},
                                "chapters": 2, "missing": 0, "bytes": 4})
        (root / "job-stale-running.json").write_text(json.dumps(running), encoding="utf-8")
        (root / "job-stale-terminal.json").write_text(json.dumps(terminal), encoding="utf-8")
        factory = Factory(lambda *a, **k: self.fail("must not auto-resume"))
        manager = self.manager(root, factory)
        interrupted = manager.get("job-stale-running")
        self.assertEqual(interrupted["status"], "interrupted")
        self.assertEqual(interrupted["error"]["code"], "interrupted")
        self.assertIsNotNone(interrupted["finished_at"])
        self.assertEqual(manager.get("job-stale-terminal")["status"], "succeeded")
        self.assertEqual(factory.created, 0)
        manager.close()
        lock_info = json.loads((root / DJ._LOCK_FILE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(lock_info["pid"], os.getpid())

    def test_forced_process_termination_is_recovered_as_interrupted(self):
        root = self.base / "crash-jobs"
        out = self.base / "crash-out"
        child_code = r'''
import sys, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import download_jobs as DJ
root, out = sys.argv[2], sys.argv[3]
def handler(book_id, output_dir, **kwargs):
    threading.Event().wait(120)
manager = DJ.JobManager(root, lambda: type("C", (), {"download_book": lambda self, *a, **k: handler(*a, **k)})())
job = manager.submit("7000000000000000090", output_dir=out)
print("READY " + job["job_id"], flush=True)
threading.Event().wait(120)
'''
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        proc = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-c", child_code,
             str(ROOT), str(root), str(out)],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8")
        lines = []
        ready = threading.Event()

        def read_ready():
            lines.append(proc.stdout.readline().strip())
            ready.set()

        reader = threading.Thread(target=read_ready, daemon=True)
        reader.start()
        try:
            self.assertTrue(ready.wait(5), "child did not start")
            self.assertTrue(lines and lines[0].startswith("READY job-"), lines)
            job_id = lines[0].split(" ", 1)[1]
            # A real second process can read the live record but cannot mutate
            # or schedule work in the occupied directory.
            observer = DJ.JobManager(root, Factory(lambda *a, **k: None))
            self.addCleanup(observer.close)
            self.assertIn(observer.get(job_id)["status"], {"queued", "running"})
            with self.assertRaises(DJ.JobError) as caught:
                observer.submit("7000000000000000091", output_dir=out)
            self.assertEqual(caught.exception.code, "directory_busy")
            observer.close()
            proc.kill()
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()
        factory = Factory(lambda *a, **k: self.fail("must not auto-resume"))
        manager = self.manager(root, factory)
        record = manager.get(job_id)
        self.assertEqual(record["status"], "interrupted")
        self.assertEqual(record["error"]["code"], "interrupted")
        self.assertEqual(factory.created, 0)

    def test_restart_preserves_terminal_result_and_timestamps(self):
        factory = Factory(lambda book_id, output_dir, **kw:
                          success_result(book_id, output_dir))
        root = self.base / "jobs"
        out = self.base / "out"
        first = self.manager(root, factory)
        job = first.submit("7000000000000000100", output_dir=out)
        wait_status(first, job["job_id"], "succeeded")
        finished = first.get(job["job_id"])
        first.close()
        second = self.manager(root, Factory(lambda *a, **k: None))
        restored = second.get(job["job_id"])
        self.assertEqual(restored, finished)
        self.assertEqual(second.list()[0], finished)
        for key in ("created_at", "started_at", "finished_at"):
            parsed = dt.datetime.fromisoformat(restored[key].replace("Z", "+00:00"))
            self.assertIsNotNone(parsed.utcoffset())

    def test_cleanup_keeps_newest_100_terminal_records(self):
        root = self.base / "jobs"
        root.mkdir()
        base_time = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)
        for number in range(105):
            job_id = "job-t%03d" % number
            created = (base_time + dt.timedelta(seconds=number)).isoformat().replace("+00:00", "Z")
            record = {
                "job_id": job_id,
                "book_id": "70000000000000001%02d" % (number % 100),
                "status": "succeeded",
                "created_at": created,
                "started_at": created,
                "finished_at": created,
                "progress": {"processed": 1, "total": 1},
                "result": {"filename": "old.txt", "requested_range": {"start": None, "end": None},
                           "chapters": 1, "missing": 0, "bytes": 1},
                "error": None,
            }
            (root / (job_id + ".json")).write_text(json.dumps(record), encoding="utf-8")
        manager = self.manager(root, Factory(lambda *a, **k: None))
        files = list(root.glob("job-*.json"))
        self.assertEqual(len(files), 100)
        self.assertFalse((root / "job-t000.json").exists())
        self.assertTrue((root / "job-t104.json").exists())
        listed = manager.list(50)
        self.assertEqual(len(listed), 50)
        self.assertEqual(listed[0]["job_id"], "job-t104")

    def test_all_nonterminal_records_are_retained_beside_100_terminal(self):
        root = self.base / "jobs"
        root.mkdir()
        created = "2020-01-01T00:00:00Z"
        for number in range(100):
            job_id = "job-old%03d" % number
            record = {
                "job_id": job_id, "book_id": "7000000000000000200",
                "status": "failed", "created_at": created, "started_at": None,
                "finished_at": created, "progress": None, "result": None,
                "error": {"code": "download_failed", "message": "下载失败，请稍后重试"},
            }
            (root / (job_id + ".json")).write_text(json.dumps(record), encoding="utf-8")
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            started.set()
            release.wait(5)
            kwargs["should_cancel"]()
            return success_result(book_id, output_dir)

        manager = self.manager(root, Factory(handler))
        job = manager.submit("7000000000000000201", output_dir=self.base / "out")
        self.assertTrue(started.wait(3))
        self.assertEqual(len(list(root.glob("job-*.json"))), 101)
        self.assertEqual(manager.get(job["job_id"])["status"], "running")
        self.assertEqual(manager.cancel(job["job_id"])["status"], "cancelling")
        release.set()
        wait_status(manager, job["job_id"], "cancelled")

    def test_storage_unwritable_refuses_submit_without_network(self):
        root = self.base / "not-a-directory"
        root.write_text("file", encoding="utf-8")
        factory = Factory(lambda *a, **k: self.fail("network must not run"))
        manager = DJ.JobManager(root, factory)
        self.addCleanup(manager.close)
        with self.assertRaises(DJ.JobError) as caught:
            manager.submit("7000000000000000210", output_dir=self.base / "out")
        self.assertEqual(caught.exception.code, "storage_unwritable")
        self.assertEqual(factory.created, 0)

    def test_atomic_record_write_failure_leaves_no_partial_job(self):
        factory = Factory(lambda *a, **k: self.fail("network must not run"))
        root = self.base / "jobs"
        manager = self.manager(root, factory)
        with mock.patch.object(DJ, "_atomic_write_json", side_effect=OSError("private path")):
            with self.assertRaises(DJ.JobError) as caught:
                manager.submit("7000000000000000211", output_dir=self.base / "out")
        self.assertEqual(caught.exception.code, "storage_unwritable")
        self.assertEqual(list(root.glob("job-*.json")), [])
        self.assertEqual(list(root.glob("*.tmp")), [])
        self.assertEqual(factory.created, 0)

    def test_atomic_replace_failure_preserves_previous_record(self):
        path = self.base / "job-test.json"
        path.write_bytes(b"original")
        with mock.patch.object(DJ.os, "replace", side_effect=OSError("commit failed")):
            with self.assertRaises(OSError):
                DJ._atomic_write_json(path, {"job_id": "job-test"})
        self.assertEqual(path.read_bytes(), b"original")
        self.assertEqual(list(self.base.glob("*.tmp")), [])

    def test_close_waits_for_inflight_submit_before_releasing_directory(self):
        persist_started = threading.Event()
        release_persist = threading.Event()
        close_waiting = threading.Event()
        submit_done = threading.Event()
        close_done = threading.Event()
        self.addCleanup(release_persist.set)
        root = self.base / "jobs"
        out = self.base / "out"
        factory = Factory(lambda *args, **kwargs:
                          self.fail("download must not start while close is pending"))
        manager = self.manager(root, factory)
        original_persist = manager._persist
        blocked = {"done": False}

        class ObservedSubmitLock:
            def __init__(self, lock):
                self.lock = lock

            def __enter__(self):
                if threading.current_thread().name == "fanqie-test-close":
                    close_waiting.set()
                return self.lock.__enter__()

            def __exit__(self, exc_type, exc, tb):
                return self.lock.__exit__(exc_type, exc, tb)

        manager._submit_lock = ObservedSubmitLock(manager._submit_lock)

        def controlled_persist(state):
            if not blocked["done"]:
                blocked["done"] = True
                persist_started.set()
                release_persist.wait(5)
            return original_persist(state)

        def submit():
            try:
                manager.submit("7000000000000000225", output_dir=out)
            finally:
                submit_done.set()

        with mock.patch.object(manager, "_persist", side_effect=controlled_persist):
            submitter = threading.Thread(target=submit)
            submitter.start()
            self.assertTrue(persist_started.wait(3))
            closer = threading.Thread(
                target=lambda: (manager.close(), close_done.set()),
                name="fanqie-test-close")
            closer.start()
            self.assertTrue(close_waiting.wait(3))
            self.assertFalse(close_done.is_set(),
                             "close released the directory before submit persistence finished")
            with self.assertRaises(DJ.JobError) as caught:
                manager.submit("7000000000000000226", output_dir=out)
            self.assertEqual(caught.exception.code, "manager_closed")
            release_persist.set()
            submitter.join(3)
            closer.join(3)
        self.assertTrue(submit_done.is_set())
        self.assertTrue(close_done.is_set())
        self.assertEqual(factory.created, 0)
        replacement = self.manager(root, Factory(lambda *a, **k: None))
        self.assertEqual(replacement.list(limit=5)[0]["status"], "cancelled")

    def test_concurrent_close_waits_for_first_cleanup(self):
        download_started = threading.Event()
        release_download = threading.Event()
        persist_started = threading.Event()
        release_persist = threading.Event()
        first_done = threading.Event()
        second_waiting = threading.Event()
        second_done = threading.Event()
        self.addCleanup(release_download.set)
        self.addCleanup(release_persist.set)

        def handler(book_id, output_dir, **kwargs):
            download_started.set()
            release_download.wait(5)
            kwargs["should_cancel"]()
            return success_result(book_id, output_dir)

        root = self.base / "jobs"
        out = self.base / "out"
        manager = self.manager(root, Factory(handler))
        job = manager.submit("7000000000000000227", output_dir=out)
        self.assertTrue(download_started.wait(3))
        original_persist = manager._persist
        blocked = {"done": False}

        def controlled_persist(state):
            if state.record.get("status") == "cancelling" and not blocked["done"]:
                blocked["done"] = True
                persist_started.set()
                release_persist.wait(5)
            return original_persist(state)

        original_complete = manager._close_returned

        class ObservedCloseEvent:
            def wait(self, *args, **kwargs):
                second_waiting.set()
                return original_complete.wait(*args, **kwargs)

            def set(self):
                return original_complete.set()

            def is_set(self):
                return original_complete.is_set()

        manager._close_returned = ObservedCloseEvent()
        with mock.patch.object(manager, "_persist", side_effect=controlled_persist):
            first = threading.Thread(
                target=lambda: (manager.close(), first_done.set()))
            first.start()
            self.assertTrue(persist_started.wait(3))
            second = threading.Thread(
                target=lambda: (manager.close(), second_done.set()))
            second.start()
            self.assertTrue(second_waiting.wait(3))
            self.assertFalse(first_done.is_set())
            self.assertFalse(second_done.is_set(),
                             "concurrent close returned before directory cleanup finished")
            self.assertTrue(manager._owns_lock)
            release_persist.set()
            release_download.set()
            first.join(3)
            second.join(3)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertTrue(first_done.is_set())
        self.assertTrue(second_done.is_set())
        self.assertEqual(manager.get(job["job_id"])["status"], "cancelled")
        replacement = self.manager(root, Factory(lambda *a, **k: None))
        self.assertEqual(replacement.get(job["job_id"])["status"], "cancelled")

    def test_normal_close_cancels_queued_and_running_and_releases_lock(self):
        started = threading.Event()
        release = threading.Event()
        second_called = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            if book_id == "7000000000000000221":
                second_called.set()
                return success_result(book_id, output_dir)
            started.set()
            release.wait(5)
            kwargs["should_cancel"]()
            return success_result(book_id, output_dir)

        root = self.base / "jobs"
        out = self.base / "out"
        first = self.manager(root, Factory(handler))
        running = first.submit("7000000000000000220", output_dir=out)
        self.assertTrue(started.wait(3))
        queued = first.submit("7000000000000000221", output_dir=out)
        closer = threading.Thread(target=first.close)
        closer.start()
        wait_until(lambda: first.get(running["job_id"])["status"] == "cancelling",
                   message="running job did not enter cancelling")
        release.set()
        closer.join(3)
        self.assertFalse(closer.is_alive())
        self.assertEqual(first.get(running["job_id"])["status"], "cancelled")
        self.assertEqual(first.get(queued["job_id"])["status"], "cancelled")
        self.assertFalse(second_called.is_set())
        with self.assertRaises(DJ.JobError) as caught:
            first.submit("7000000000000000222", output_dir=out)
        self.assertEqual(caught.exception.code, "manager_closed")
        replacement = self.manager(root, Factory(lambda *a, **k: None))
        self.assertEqual(replacement.get(running["job_id"])["status"], "cancelled")

    def test_close_timeout_marks_uncertain_job_interrupted_and_releases_lock(self):
        started = threading.Event()
        release = threading.Event()
        finished = threading.Event()
        self.addCleanup(release.set)

        def handler(book_id, output_dir, **kwargs):
            started.set()
            release.wait(5)
            # Deliberately ignore cooperative cancellation to exercise the
            # bounded-close path.  The manager must keep the uncertain status.
            result = success_result(book_id, output_dir)
            finished.set()
            return result

        root = self.base / "jobs"
        out = self.base / "out"
        first = self.manager(root, Factory(handler), closing_timeout=0.05)
        job = first.submit("7000000000000000230", output_dir=out)
        self.assertTrue(started.wait(3))
        before = time.monotonic()
        first.close()
        self.assertLess(time.monotonic() - before, 2.0)
        self.assertEqual(first.get(job["job_id"])["status"], "interrupted")
        replacement = self.manager(root, Factory(lambda *a, **k: None))
        self.assertEqual(replacement.get(job["job_id"])["status"], "interrupted")
        release.set()
        self.assertTrue(finished.wait(3))
        wait_until(lambda: replacement.get(job["job_id"])["status"] == "interrupted",
                   message="interrupted state changed")
        self.assertEqual(replacement.get(job["job_id"])["status"], "interrupted")

    def test_close_timeout_does_not_wait_for_commit_lock(self):
        commit_entered = threading.Event()
        release_commit = threading.Event()
        download_returned = threading.Event()
        self.addCleanup(release_commit.set)

        def handler(book_id, output_dir, **kwargs):
            with kwargs["commit_lock"]:
                kwargs["should_cancel"]()
                commit_entered.set()
                release_commit.wait(5)
                result = success_result(book_id, output_dir)
            download_returned.set()
            return result

        root = self.base / "jobs"
        out = self.base / "out"
        first = self.manager(root, Factory(handler), closing_timeout=0.05)
        job = first.submit("7000000000000000231", output_dir=out)
        self.assertTrue(commit_entered.wait(3))
        before = time.monotonic()
        first.close()
        self.assertLess(time.monotonic() - before, 2.0)
        self.assertEqual(first.get(job["job_id"])["status"], "interrupted")
        observer = DJ.JobManager(root, Factory(lambda *a, **k: None))
        self.addCleanup(observer.close)
        self.assertEqual(observer.get(job["job_id"])["status"], "interrupted")
        with self.assertRaises(DJ.JobError) as caught:
            observer.submit("7000000000000000232", output_dir=out, overwrite=True)
        self.assertEqual(caught.exception.code, "directory_busy")
        release_commit.set()
        self.assertTrue(download_returned.wait(3))
        wait_until(lambda: not first._thread.is_alive(),
                   message="old worker did not exit after blocked commit")
        wait_until(first._close_complete.is_set,
                   message="directory lock was not released after old worker exit")
        observer.close()
        replacement = self.manager(root, Factory(lambda *a, **k: None))
        self.assertEqual(replacement.get(job["job_id"])["status"], "interrupted")

    def test_close_timeout_must_be_finite(self):
        factory = Factory(lambda *a, **k: None)
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(DJ.JobError) as caught:
                    DJ.JobManager(self.base / "jobs", factory, closing_timeout=value)
                self.assertEqual(caught.exception.code, "invalid_argument")

    def test_list_limit_order_and_same_timestamp_tie_break(self):
        root = self.base / "jobs"
        root.mkdir()
        for job_id, created in [
            ("job-a", "2020-01-01T00:00:00Z"),
            ("job-c", "2020-01-02T00:00:00Z"),
            ("job-b", "2020-01-02T00:00:00Z"),
        ]:
            record = {
                "job_id": job_id, "book_id": "7000000000000000240",
                "status": "failed", "created_at": created, "started_at": None,
                "finished_at": created, "progress": None, "result": None,
                "error": {"code": "download_failed", "message": "下载失败，请稍后重试"},
            }
            (root / (job_id + ".json")).write_text(json.dumps(record), encoding="utf-8")
        manager = self.manager(root, Factory(lambda *a, **k: None))
        listed = manager.list(2)
        self.assertEqual([item["job_id"] for item in listed], ["job-c", "job-b"])
        self.assertEqual(manager.list(2), listed)
        self.assertEqual(manager.list(50)[-1]["job_id"], "job-a")


if __name__ == "__main__":
    unittest.main(verbosity=2)
