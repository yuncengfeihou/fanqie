#!/usr/bin/env python3
"""Local bookshelf store for the Fanqie workbench (standard library only).

Each collected book is persisted under ``bookshelf/``:
  shelf.json                 index: entry metadata + offline status
  snapshots/<book_id>.json   full metadata snapshot (normalized book + raw detail)
  downloads/<title>__<id>.txt optional offline full text (created by DownloadManager)

Design notes:
- A local snapshot is kept even if the upstream detail endpoint later fails,
  so a previously collected book remains visible/exportable from the shelf.
- Removing a book deletes its index entry and metadata snapshot, but keeps an
  already-downloaded TXT file (personal backup) unless the caller deletes it.
- Atomic writes prevent a crash from corrupting the shelf index.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from fanqie_paths import public_diagnostic_text

BOOK_ID_RE = re.compile(r"^\d{6,}$")

SUMMARY_FIELDS = (
    "book_id", "title", "book_short_name", "author", "author_id", "cover",
    "category", "status", "creation_status", "score", "word_count",
    "word_count_text", "read_count", "read_count_text", "read_count_all",
    "all_bookshelf_count", "listen_count", "abstract", "tags", "chapter_count",
    "serial_count", "first_chapter_title", "last_chapter_title", "created_at",
    "updated_at", "updated_at_source", "last_chapter_update_at", "first_online_at",
    "finished_at", "score_count", "score_text", "comment_count", "comment_total",
    "publisher", "isbn",
)

METADATA_FALLBACK_FIELDS = (
    "book_id", "title", "book_short_name", "author", "cover", "category",
    "status", "creation_status", "score", "word_count_text", "read_count_text",
    "abstract", "tags", "score_count", "score_text", "comment_count",
)


def _clean_book(book):
    """Keep JSON-friendly normalized metadata; drop the bulky raw detail."""
    if not isinstance(book, dict):
        return {}
    out = {}
    for key, value in book.items():
        if key in ("raw",):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        elif isinstance(value, (list, dict)):
            try:
                out[key] = copy.deepcopy(value)
            except Exception:
                pass
    return out


def _summary(book, previous=None, source="live_detail", now=None):
    now = int(now or time.time())
    prev = previous if isinstance(previous, dict) else {}
    entry = {key: book.get(key) for key in SUMMARY_FIELDS if key in book}
    # Preserve existing helpful fields when a refresh response omits them.
    for key in SUMMARY_FIELDS:
        if entry.get(key) in (None, "", []) and prev.get(key) not in (None, "", []):
            entry[key] = copy.deepcopy(prev[key])
    entry["book_id"] = str(book.get("book_id") or prev.get("book_id") or "")
    entry["added_at"] = int(prev.get("added_at") or now)
    entry["snapshot_updated_at"] = now
    entry["source"] = source
    entry["has_snapshot"] = True
    if prev.get("offline"):
        entry["offline"] = copy.deepcopy(prev["offline"])
    else:
        entry["offline"] = {"status": "none"}
    return entry


OFFLINE_SUCCESS_FIELDS = ("file", "bytes", "chapters", "missing", "chars", "saved_at")


def _success_record(offline):
    """Return the last successful offline file metadata, or None.

    Private index records keep the absolute file location under
    ``last_success._path`` (or the legacy top-level ``_path``).  A failed
    attempt's copied ``file`` fields without a path are not a usable success
    record, which is important for records created by the old parent version.
    """
    if not isinstance(offline, dict):
        return None
    last = offline.get("last_success")
    if isinstance(last, dict):
        record = copy.deepcopy(last)
        if not record.get("_path") and offline.get("_path"):
            record["_path"] = offline["_path"]
        return record
    path = offline.get("_path")
    if path:
        record = {key: copy.deepcopy(offline[key]) for key in OFFLINE_SUCCESS_FIELDS
                  if key in offline}
        record["_path"] = path
        return record
    return None


def _public_success(record):
    """Copy success metadata for a public result, never its private path."""
    return {key: copy.deepcopy(value) for key, value in record.items()
            if not key.startswith("_")}


_DIAGNOSTIC_KEYS = {
    "error", "errors", "exception", "exceptions", "traceback", "stack_trace",
    "message", "messages", "diagnostic", "diagnostics", "history", "attempt",
    "warning", "warnings", "reason", "failure", "failure_reason",
}
_DIAGNOSTIC_SUFFIXES = (
    "_error", "_errors", "_exception", "_diagnostic", "_history",
    "_message", "_warning", "_reason",
)


def _is_diagnostic_field(key):
    """Return whether a public field may contain filesystem diagnostics.

    Business metadata (title, category, abstract, tags, chapter names, etc.)
    must remain byte-for-byte unchanged even when it contains slashes or text
    that resembles a path.
    """
    name = str(key).strip().lower().replace("-", "_")
    return name in _DIAGNOSTIC_KEYS or name.endswith(_DIAGNOSTIC_SUFFIXES)


def _compose_offline(success, attempt):
    """Build an offline record with separate last-success and attempt views.

    ``status`` and its error/timestamp remain top-level for compatibility with
    clients from earlier releases.  The success metadata is mirrored at
    top level as well (as before) and additionally stored under ``last_success``;
    its private ``_path`` stays only inside the private index and is removed by
    ``public_entry`` recursively.
    """
    out = {}
    safe_attempt = copy.deepcopy(attempt)
    if isinstance(safe_attempt.get("error"), str):
        safe_attempt["error"] = public_diagnostic_text(safe_attempt["error"], "离线保存失败")
    if success is not None:
        public = _public_success(success)
        out.update({key: copy.deepcopy(value) for key, value in public.items()
                    if key in OFFLINE_SUCCESS_FIELDS})
        out["last_success"] = public
    out.update(copy.deepcopy(safe_attempt))
    out["attempt"] = copy.deepcopy(safe_attempt)
    if success is not None and success.get("_path"):
        # The private path lives only inside last_success in the index (legacy
        # records may still carry it at the top level) and is stripped publicly.
        out["last_success"]["_path"] = success["_path"]
    return out


def _previous_attempt(offline):
    """Recover timing/job fields for the current attempt from old/new records."""
    if not isinstance(offline, dict):
        return {}
    raw = offline.get("attempt") if isinstance(offline.get("attempt"), dict) else {}
    out = copy.deepcopy(raw)
    for key in ("job_id", "queued_at", "started_at"):
        if key not in out and offline.get(key) is not None:
            out[key] = copy.deepcopy(offline[key])
    return out

class BookshelfStore:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.index_path = self.root / "shelf.json"
        self.snapshots_dir = self.root / "snapshots"
        self.lock = threading.RLock()
        self.root.mkdir(parents=True, exist_ok=True)
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

    # ---- persistence -------------------------------------------------
    def _read_index(self):
        if not self.index_path.exists():
            return {"version": 1, "books": {}}
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # Never lose the damaged file silently; start a clean index.
            try:
                backup = self.index_path.with_suffix(".json.corrupt-%d" % int(time.time()))
                os.replace(self.index_path, backup)
            except OSError:
                pass
            return {"version": 1, "books": {}}
        if not isinstance(data, dict) or not isinstance(data.get("books"), dict):
            return {"version": 1, "books": {}}
        return data

    def _write_index(self, data):
        data["version"] = 1
        data["updated_at"] = int(time.time())
        self._atomic_write(self.index_path, data)

    @staticmethod
    def _atomic_write(path, payload):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp",
                                        dir=str(path.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, path)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    @staticmethod
    def validate_book_id(book_id):
        text = str(book_id or "").strip()
        if not BOOK_ID_RE.fullmatch(text):
            raise ValueError("无效书号")
        return text

    def _snapshot_path(self, book_id):
        return self.snapshots_dir / ("%s.json" % self.validate_book_id(book_id))

    # ---- public views ------------------------------------------------
    def public_entry(self, entry):
        if not isinstance(entry, dict):
            return None
        out = copy.deepcopy(entry)

        def scrub(value, diagnostic=False):
            # Private keys are never public.  Path redaction is intentionally
            # limited to diagnostic subtrees so ordinary business metadata is
            # preserved exactly, including slashes in titles/categories.
            if isinstance(value, dict):
                for key in list(value):
                    if str(key).startswith("_"):
                        value.pop(key, None)
                    else:
                        value[key] = scrub(
                            value[key], diagnostic or _is_diagnostic_field(key))
            elif isinstance(value, list):
                for index, item in enumerate(value):
                    value[index] = scrub(item, diagnostic)
            elif diagnostic and isinstance(value, (str, BaseException)):
                return public_diagnostic_text(value)
            return value

        scrub(out)
        return out

    def list_books(self, query=""):
        with self.lock:
            data = self._read_index()
        entries = []
        needle = str(query or "").strip().lower()
        for entry in data["books"].values():
            if not isinstance(entry, dict):
                continue
            if needle:
                hay = " ".join(str(entry.get(k) or "") for k in
                               ("title", "book_short_name", "author", "category", "abstract")).lower()
                if needle not in hay:
                    continue
            entries.append(self.public_entry(entry))
        entries.sort(key=lambda e: (int(e.get("added_at") or 0),
                                    str(e.get("book_id") or "")), reverse=True)
        return entries

    def get_entry(self, book_id):
        book_id = self.validate_book_id(book_id)
        with self.lock:
            entry = self._read_index()["books"].get(book_id)
            return self.public_entry(entry) if entry else None

    def get_private_entry(self, book_id):
        book_id = self.validate_book_id(book_id)
        with self.lock:
            entry = self._read_index()["books"].get(book_id)
            return copy.deepcopy(entry) if entry else None

    def get_detail(self, book_id):
        book_id = self.validate_book_id(book_id)
        with self.lock:
            entry = self._read_index()["books"].get(book_id)
            if not entry:
                return None
            public = self.public_entry(entry)
        snapshot = {}
        snap_path = self._snapshot_path(book_id)
        if snap_path.is_file():
            try:
                snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                snapshot = {}
        book = snapshot.get("book") if isinstance(snapshot.get("book"), dict) else {}
        if not book:
            book = {k: public.get(k) for k in SUMMARY_FIELDS if public.get(k) not in (None, "", [])}
        book = dict(book)
        book["book_id"] = book_id
        if snapshot.get("raw") is not None:
            book["raw"] = snapshot["raw"]
        return {
            "source": "local_bookshelf_snapshot",
            "entry": public,
            "book": book,
            "snapshot_saved_at": snapshot.get("saved_at") or entry.get("snapshot_updated_at"),
            "snapshot_source": snapshot.get("source") or entry.get("source") or "",
        }

    # ---- mutations ---------------------------------------------------
    def snapshot_book(self, book, raw=None, source="live_detail"):
        if not isinstance(book, dict):
            raise ValueError("书籍数据无效")
        book_id = self.validate_book_id(book.get("book_id"))
        clean = _clean_book(book)
        clean["book_id"] = book_id
        if raw is None:
            raw = book.get("raw")
        now = int(time.time())
        with self.lock:
            data = self._read_index()
            previous = data["books"].get(book_id)
            entry = _summary(clean, previous=previous, source=source, now=now)
            # Keep the last success separate from the latest attempt.  A retry
            # failure must not discard a previously verified TXT; only an
            # actually missing file turns the file status into stale.
            offline = copy.deepcopy(entry.get("offline") or {"status": "none"})
            success = _success_record(offline)
            if success is not None:
                path_text = success.get("_path")
                available = bool(path_text) and Path(path_text).is_file()
                if not available:
                    offline = _compose_offline(success, {
                        "status": "stale",
                        "error": "离线 TXT 文件已不存在",
                        "stale_at": now,
                    })
                elif (offline.get("status") == "stale" or
                      ("last_success" not in offline and offline.get("status") == "ready")):
                    # Normalize legacy success records, or recover a file that
                    # reappeared after having been marked stale.
                    offline = _compose_offline(success, {
                        "status": "ready",
                        "completed_at": success.get("saved_at") or now,
                    })
                elif "last_success" not in offline and offline.get("status") in ("queued", "saving"):
                    old_attempt = _previous_attempt(offline)
                    old_attempt["status"] = offline.get("status")
                    offline = _compose_offline(success, old_attempt)
                entry["offline"] = offline
            snapshot = {"version": 1, "saved_at": now, "source": source,
                        "book": clean, "raw": raw}
            self._atomic_write(self._snapshot_path(book_id), snapshot)
            data["books"][book_id] = entry
            self._write_index(data)
            return self.public_entry(entry)

    def add_metadata_fallback(self, book, source="client_metadata"):
        """Add a book when live detail is unavailable but the page already has metadata."""
        if not isinstance(book, dict):
            raise ValueError("缺少书籍元数据")
        book_id = self.validate_book_id(book.get("book_id"))
        clean = {k: book.get(k) for k in METADATA_FALLBACK_FIELDS
                 if book.get(k) not in (None, "", [])}
        clean["book_id"] = book_id
        if not clean.get("title"):
            raise ValueError("书籍元数据至少需要 title")
        now = int(time.time())
        with self.lock:
            data = self._read_index()
            previous = data["books"].get(book_id)
            if previous and previous.get("has_snapshot") and self._snapshot_path(book_id).is_file():
                return self.public_entry(previous)
            entry = _summary(clean, previous=previous, source=source, now=now)
            snapshot = {"version": 1, "saved_at": now, "source": source,
                        "book": clean, "raw": None}
            self._atomic_write(self._snapshot_path(book_id), snapshot)
            data["books"][book_id] = entry
            self._write_index(data)
            return self.public_entry(entry)

    def set_offline(self, book_id, offline):
        book_id = self.validate_book_id(book_id)
        with self.lock:
            data = self._read_index()
            entry = data["books"].get(book_id)
            if not entry:
                return None
            entry["offline"] = copy.deepcopy(offline)
            self._write_index(data)
            return self.public_entry(entry)

    def mark_offline_queued(self, book_id, job_id=None):
        book_id = self.validate_book_id(book_id)
        now = int(time.time())
        with self.lock:
            data = self._read_index()
            entry = data["books"].get(book_id)
            if not entry:
                return None
            old = entry.get("offline") or {}
            success = _success_record(old)
            attempt = {"status": "queued", "queued_at": now}
            if job_id:
                attempt["job_id"] = str(job_id)
            entry["offline"] = _compose_offline(success, attempt)
            self._write_index(data)
            return self.public_entry(entry)

    def attach_offline_job(self, book_id, job_id):
        book_id = self.validate_book_id(book_id)
        with self.lock:
            data = self._read_index()
            entry = data["books"].get(book_id)
            if not entry:
                return None
            offline = entry.get("offline") or {}
            success = _success_record(offline)
            attempt = _previous_attempt(offline)
            if not attempt.get("status"):
                attempt["status"] = "queued"
            attempt["job_id"] = str(job_id)
            entry["offline"] = _compose_offline(success, attempt)
            self._write_index(data)
            return self.public_entry(entry)

    def mark_offline_running(self, book_id):
        book_id = self.validate_book_id(book_id)
        now = int(time.time())
        with self.lock:
            data = self._read_index()
            entry = data["books"].get(book_id)
            if not entry:
                return None
            offline = entry.get("offline") or {}
            success = _success_record(offline)
            attempt = _previous_attempt(offline)
            attempt["status"] = "saving"
            attempt["started_at"] = now
            entry["offline"] = _compose_offline(success, attempt)
            self._write_index(data)
            return self.public_entry(entry)

    def mark_offline_done(self, book_id, path, result):
        book_id = self.validate_book_id(book_id)
        path_obj = Path(path)
        now = int(time.time())
        success = {
            "file": path_obj.name,
            "bytes": path_obj.stat().st_size if path_obj.is_file() else None,
            "chapters": result.get("chapters") if isinstance(result, dict) else None,
            "missing": result.get("missing") if isinstance(result, dict) else None,
            "chars": result.get("chars") if isinstance(result, dict) else None,
            "saved_at": now,
            "_path": str(path_obj.resolve()),
        }
        with self.lock:
            data = self._read_index()
            entry = data["books"].get(book_id)
            if not entry:
                return None
            old = entry.get("offline") or {}
            old_attempt = _previous_attempt(old)
            attempt = {"status": "ready", "completed_at": now}
            if old_attempt.get("job_id"):
                attempt["job_id"] = str(old_attempt["job_id"])
            entry["offline"] = _compose_offline(success, attempt)
            self._write_index(data)
            return self.public_entry(entry)

    def mark_offline_failed(self, book_id, error):
        book_id = self.validate_book_id(book_id)
        now = int(time.time())
        # Keep newly persisted public error text readable and path-free; the
        # private successful-file path is stored separately under last_success.
        message = public_diagnostic_text(error, "离线保存失败")
        with self.lock:
            data = self._read_index()
            entry = data["books"].get(book_id)
            if not entry:
                return None
            old = entry.get("offline") or {}
            success = _success_record(old)
            attempt = _previous_attempt(old)
            attempt["status"] = "failed"
            attempt["error"] = message
            attempt["failed_at"] = now
            entry["offline"] = _compose_offline(success, attempt)
            self._write_index(data)
            return self.public_entry(entry)

    def remove(self, book_id):
        book_id = self.validate_book_id(book_id)
        with self.lock:
            data = self._read_index()
            entry = data["books"].pop(book_id, None)
            if entry is None:
                return None
            self._write_index(data)
        snap = self._snapshot_path(book_id)
        try:
            if snap.is_file():
                snap.unlink()
        except OSError:
            pass
        return self.public_entry(entry)

    def offline_path(self, book_id, allowed_dirs=()):
        book_id = self.validate_book_id(book_id)
        entry = self.get_private_entry(book_id)
        if not entry:
            return None, None
        offline = entry.get("offline") or {}
        # The last verified success stays downloadable while a newer retry is
        # queued/saving/failed.  A missing file still returns None below.
        success = _success_record(offline)
        if not success or not success.get("_path"):
            return None, entry
        try:
            path = Path(success["_path"]).resolve()
        except OSError:
            return None, entry
        allowed = [Path(x).expanduser().resolve() for x in allowed_dirs if x]
        if not any(self._is_relative_to(path, root) for root in allowed):
            return None, entry
        if not path.is_file():
            return None, entry
        return path, entry

    @staticmethod
    def _is_relative_to(path, root):
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False
